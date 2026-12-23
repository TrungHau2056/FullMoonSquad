"""Biểu phí của shop và đối soát lại.

Đổi phí gồm ba bước: kế toán hoặc chủ shop nhập mức mới → chủ shop xác nhận (chủ shop tự nhập thì coi như đã xác nhận)
→ bấm đối soát lại. Mỗi lần chạy ghi lại các mức phí nó dùng, nên đơn nào tính theo mức nào luôn dựng lại được.

Kết quả đối soát nằm ở kho cục bộ của từng máy chủ. refresh() so mã lần chạy mới nhất trong kho chung với bản đang giữ,
khác thì tính lại shop đó. Nhờ vậy máy chủ khác, máy chủ vừa bật và shop vừa đặt lại demo đều tự về đúng số.
"""
from __future__ import annotations

import json
import threading
import uuid
from contextlib import contextmanager
from datetime import date, timedelta

from .. import config, db
from .. import events as ev
from .. import repository as repo
from ..approvals.consent import SAMPLE_SHOPS
from ..approvals.fsm import Actor, DomainError
from ..approvals.service import now
from ..rules import calendar as cal
from ..rules.channels import PROVIDER_NAMES
from ..rules.fees import FEE_FIELDS, FeesOf, conflicting, fee_text, scope_of, with_versions
from .period import ensure_open
from .reconciliation import analyse, reconcile_merchant

def _dmy(iso: str) -> str:
    return f"{date.fromisoformat(iso):%d/%m/%Y}"


_DAYS = [(cal.FIRST_DATE + timedelta(days=i)).isoformat() for i in range((cal.CUTOFF_DATE - cal.FIRST_DATE).days + 1)]


def _latest(runs: list[dict], order: dict) -> list[str]:
    day = order["order_time"][:10]
    return next((r["fee_version_ids"] for r in runs if r["date_from"] <= day <= r["date_to"]), [])


def applied_versions(conn, merchant_id: str) -> tuple[list[dict], list[dict]]:
    """(các mức phí kết quả hiện tại đang dùng, các mức còn chờ xác nhận hoặc chờ đối soát lại).

    Mỗi ngày theo lần đối soát mới nhất phủ ngày đó. Mức đã hủy còn tính là đang dùng khi còn ngày nào chưa đối soát lại;
    mức đang hiệu lực chỉ tính là đã dùng khi mọi ngày trong thời hạn của nó đều đã đối soát lại."""
    runs = sorted(repo.shop_rows(conn, "reconciliation_runs", merchant_id), key=lambda r: -r["run_no"])
    by_day = {d: set(_latest(runs, dict(order_time=d))) for d in _DAYS}
    last = set(runs[0]["fee_version_ids"]) if runs else set()

    def used(v: dict) -> bool:
        i, mine = v["fee_version_id"], [d for d in _DAYS if v["effective_from"] <= d <= (v["effective_to"] or d)]
        return (any if v["voided_at"] else all)(i in by_day[d] for d in mine) if mine else i in last
    versions = repo.shop_rows(conn, "fee_versions", merchant_id)
    return [v for v in versions if used(v)], [v for v in versions if not used(v) and not v["voided_at"]]


def effective_contracts(conn, merchant_id: str, order: dict | None = None) -> tuple[list[dict], list[dict]]:
    """Biểu phí đang dùng để tính, và các mức chưa dùng (cùng dạng). `order`: đúng biểu phí đã dùng cho đơn đó."""
    base = db.MerchantScope(conn, merchant_id).table("merchant_provider_contracts")
    used, waiting = applied_versions(conn, merchant_id)
    if order:
        runs = sorted(repo.shop_rows(conn, "reconciliation_runs", merchant_id), key=lambda r: -r["run_no"])
        ids = set(_latest(runs, order))
        used = [v for v in repo.shop_rows(conn, "fee_versions", merchant_id) if v["fee_version_id"] in ids]
    return with_versions(base, used), [r for v in waiting for r in with_versions(base, [v]) if r.get("fee_version_id")]


MAX_RUN_DAYS = 100  # một lần đối soát lại: hơn một quý một chút


class FeePeriodOverlap(DomainError):
    def __init__(self, message: str, other: dict):
        super().__init__("fee_period_overlap", message)
        self.extensions = dict(conflicts_with={k: other[k] for k in ("fee_version_id", "effective_from", "effective_to")})


class FeeService:
    def __init__(self, conn, bus: ev.EventBus, approvals):
        self.conn, self.bus, self.approvals = conn, bus, approvals
        self._built: dict[str, str | None] = {}  # shop → lần chạy mà kết quả ở máy chủ này đang theo
        self.lock = threading.RLock()  # luôn lấy khóa này TRƯỚC khi mở giao dịch kho

    # ------------------------------------------------------------ đọc
    def _versions(self, merchant_id: str) -> list[dict]:
        return repo.shop_rows(self.conn, "fee_versions", merchant_id)

    def _runs(self, merchant_id: str) -> list[dict]:
        return sorted(repo.shop_rows(self.conn, "reconciliation_runs", merchant_id), key=lambda r: -r["run_no"])

    def fees_of(self, merchant_id: str, extra_run: dict | None = None, versions: list[dict] | None = None) -> FeesOf:
        """Mức phí dùng cho từng đơn. extra_run: giả sử có thêm một lần chạy nữa (xem trước)."""
        runs = ([extra_run] if extra_run else []) + self._runs(merchant_id)
        by_id = {v["fee_version_id"]: v for v in (self._versions(merchant_id) if versions is None else versions)}
        return lambda order: [by_id[i] for i in _latest(runs, order)]

    def refresh(self, merchant_id: str | None) -> None:
        """Gọi ở đầu mỗi request: kết quả ở máy chủ này phải theo lần đối soát mới nhất của shop."""
        if not merchant_id:
            return
        with self.lock:
            latest = repo.latest_run_id(self.conn, merchant_id)
            if self._built.get(merchant_id) != latest:
                self._rebuild(merchant_id)
                self._built[merchant_id] = latest

    @contextmanager
    def dirty_on_error(self, merchant_id: str):
        """Giao dịch hỏng ở bất cứ bước nào (kể cả lúc lưu kho chung) thì lượt sau phải tính lại kết quả từ đầu."""
        try:
            yield
        except BaseException:
            self._built[merchant_id] = "dirty"
            raise

    def _rebuild(self, merchant_id: str) -> None:
        fees, imported = self.fees_of(merchant_id), repo.imported_bank_rows(self.conn, merchant_id)
        with db.transaction(getattr(self.conn, "local", self.conn)):
            reconcile_merchant(self.conn, merchant_id, fees_of=fees, imported=imported)

    def remirror(self) -> None:
        """Vừa chép lại toàn bộ kết quả gốc lên kho chung: ghi đè bằng kết quả mới nhất của các shop đã đối soát lại."""
        for m in repo.merchants_with_runs(self.conn):
            self.refresh(m)
            self._mirror(m)

    def _mirror(self, merchant_id: str) -> None:
        if hasattr(self.conn, "mirror_results"):
            self.conn.mirror_results(merchant_id)

    def schedule(self, merchant_id: str) -> list[dict]:
        """Biểu phí: mỗi hợp đồng gốc kèm các mức shop nhập, mới nhất trước."""
        applied = {v["fee_version_id"] for v in applied_versions(self.conn, merchant_id)[0]}
        versions = sorted(self._versions(merchant_id), key=lambda v: v["created_at"], reverse=True)
        return [dict(contract_id=c["contract_id"], provider=c["provider"], provider_name=PROVIDER_NAMES.get(c["provider"], c["provider"]),
                     method=c["method"], rail=c.get("rail") or None, **{k: c[k] for k in FEE_FIELDS},
                     payment_fee_bps=c.get("payment_fee_bps") or 0, withholding_bps=c["withholding_bps"] or 0,
                     effective_from=c["effective_from"], effective_to=c["effective_to"] or None,
                     versions=[v | dict(applied=v["fee_version_id"] in applied) for v in versions
                               if v["base_contract_id"] == c["contract_id"]])
                for c in self._contracts(merchant_id)]

    def _contracts(self, merchant_id: str) -> list[dict]:
        return db.MerchantScope(self.conn, merchant_id).table("merchant_provider_contracts")

    # ------------------------------------------------------------ nhập, xác nhận, hủy mức phí
    def add(self, merchant_id: str, actor: Actor, body: dict, dry_run: bool = False) -> dict:
        base = next((c for c in self._contracts(merchant_id) if c["contract_id"] == body["base_contract_id"]), None)
        if not base:
            raise DomainError("not_found", f"Shop không có hợp đồng {body['base_contract_id']}.", 404)
        start, end = body["effective_from"], body.get("effective_to")
        if end and end >= "2100-01-01":  # 31/12/9999 là cách hay ghi cho "không có ngày kết thúc"
            end = None
        if start < "2000-01-01" or start >= "2100-01-01":
            raise DomainError("date_range_invalid", "Ngày áp dụng không hợp lệ.", 422)
        if end and end < start:
            raise DomainError("date_range_invalid", "Ngày kết thúc phải sau ngày áp dụng.", 422)
        ensure_open(self.conn, merchant_id, start, pick=True)
        at = now()
        v = dict(fee_version_id=f"FEE-{uuid.uuid4().hex[:8]}", merchant_id=merchant_id, base_contract_id=base["contract_id"],
                 **{k: int(base[k] or 0) if body.get(k) is None else body[k] for k in FEE_FIELDS},
                 effective_from=start, effective_to=end, source=body["source"], created_by=actor.user_id, created_at=at,
                 verified_by=None, verified_at=None, voided_by=None, voided_at=None)
        if actor.role == "owner":
            v |= dict(verified_by=actor.user_id, verified_at=at)
        with self.lock, db.transaction(self.conn):
            old = [x for x in self._versions(merchant_id) if not x["voided_at"]]
            scopes = {c["contract_id"]: scope_of(c) for c in self._contracts(merchant_id)}
            other = conflicting(v, [x for x in old if scopes[x["base_contract_id"]] == scope_of(base)])
            if other:
                until = f" đến {_dmy(other['effective_to'])}" if other["effective_to"] else ""
                raise FeePeriodOverlap(f"{PROVIDER_NAMES.get(base['provider'], base['provider'])} đã có mức {fee_text(other)} "
                                       f"từ {_dmy(other['effective_from'])}{until}. Hủy mức đó trước khi nhập lại.", other)
            v["affected_orders"] = self._affected(merchant_id, old, v)
            if dry_run:
                return v
            repo.save_shop(self.conn, "fee_versions", v)
            self.bus.publish(ev.FEE_VERSION_ADDED, actor=actor.user_id, merchant_id=merchant_id, subject_id=v["fee_version_id"],
                             payload=self._audit(base, v) | dict(before=fee_text(self._before(merchant_id, base, old, start)),
                                                                 after=fee_text(v), verified=bool(v["verified_at"])))
        return v

    @staticmethod
    def _before(merchant_id: str, base: dict, versions: list[dict], day: str) -> dict:
        rows = [c for c in with_versions([base], [v for v in versions if v["base_contract_id"] == base["contract_id"]])
                if c["effective_from"] <= day and (not c["effective_to"] or day <= c["effective_to"])]
        return rows[0] if rows else base

    @staticmethod
    def _audit(base: dict, v: dict) -> dict:
        return dict(contract_id=base["contract_id"], provider=base["provider"], rail=base.get("rail") or None, source=v["source"],
                    effective_from=v["effective_from"], effective_to=v["effective_to"], affected_orders=v["affected_orders"])

    def _affected(self, merchant_id: str, others: list[dict], v: dict) -> int:
        """Số đơn sẽ dùng mức phí này: tính thử cả shop rồi đếm, vì ngày chọn hợp đồng không phải lúc nào cũng là ngày đặt hàng."""
        _, findings = self._analyse(merchant_id, lambda order: others + [v])
        return sum(f.get("fee_version_id") == v["fee_version_id"] for f in findings)

    def _analyse(self, merchant_id: str, fees_of: FeesOf, cutoff: date = cal.CUTOFF_DATE, extra: list[dict] = ()) -> tuple[dict, list[dict]]:
        """Tính thử cả shop, gồm sao kê đã nhập và `extra` (dòng chưa lưu). Chỉ trả các đơn thuộc phạm vi sản phẩm."""
        a, findings = analyse(self.conn, merchant_id, cutoff, fees_of, repo.imported_bank_rows(self.conn, merchant_id) + list(extra))
        return a, [f for f in findings if config.in_scope(f)]

    def try_rows(self, merchant_id: str, rows: list[dict]) -> list[dict]:
        """Đơn nào đổi kết quả nếu nhập các dòng sao kê này. Không ghi gì."""
        before = {f["order_id"]: f for f in repo.findings(self.conn, merchant_id)}
        # Nhập xong là đối soát lại cả kỳ với mọi mức phí đã xác nhận, nên xem trước cũng phải tính như vậy.
        versions = self._versions(merchant_id)
        run = dict(date_from=cal.FIRST_DATE.isoformat(), date_to=cal.CUTOFF_DATE.isoformat(), fee_version_ids=self._active(versions))
        _, findings = self._analyse(merchant_id, self.fees_of(merchant_id, run, versions), extra=rows)
        return [dict(order_id=f["order_id"], status_before=b["status"], status_after=f["status"], received_before_vnd=b["received_vnd"],
                     received_after_vnd=f["received_vnd"], missing_after_vnd=max(0, f["open_exposure_vnd"]))
                for f in findings if any((b := before[f["order_id"]])[k] != f[k] for k in ("received_vnd", "status", "open_exposure_vnd"))]

    @staticmethod
    def _active(versions: list[dict]) -> list[str]:
        return [v["fee_version_id"] for v in versions if v["verified_at"] and not v["voided_at"]]

    def confirm(self, merchant_id: str, actor: Actor) -> dict:
        """Chủ shop xác nhận cả biểu phí: các mức đang chờ bắt đầu được dùng từ lần đối soát sau."""
        at = now()
        with self.lock, db.transaction(self.conn):
            waiting = [v for v in self._versions(merchant_id) if not v["verified_at"] and not v["voided_at"]]
            for v in waiting:
                repo.save_shop(self.conn, "fee_versions", v | dict(verified_by=actor.user_id, verified_at=at))
            repo.save_shop(self.conn, "shop_setup", dict(merchant_id=merchant_id, completed_by=None, completed_at=None)
                           | repo.shop_row(self.conn, "shop_setup", merchant_id)
                           | dict(fee_confirmed_by=actor.user_id, fee_confirmed_at=at))
            ids = [v["fee_version_id"] for v in waiting]
            self.bus.publish(ev.FEE_SCHEDULE_CONFIRMED, actor=actor.user_id, merchant_id=merchant_id, subject_id=merchant_id,
                             payload=dict(fee_version_ids=ids))
        return dict(confirmed_at=at, confirmed_by=actor.user_id, fee_version_ids=ids)

    def void(self, merchant_id: str, version_id: str, actor: Actor, reason: str) -> dict:
        with self.lock, db.transaction(self.conn):
            v = next((x for x in self._versions(merchant_id) if x["fee_version_id"] == version_id), None)
            if not v:
                raise DomainError("not_found", f"Shop không có mức phí {version_id}.", 404)
            if v["voided_at"]:
                raise DomainError("wrong_state", "Mức phí này đã hủy rồi.")
            ensure_open(self.conn, merchant_id, v["effective_from"])
            v |= dict(voided_by=actor.user_id, voided_at=now(), void_reason=reason)
            repo.save_shop(self.conn, "fee_versions", v)
            base = next(c for c in self._contracts(merchant_id) if c["contract_id"] == v["base_contract_id"])
            self.bus.publish(ev.FEE_VERSION_VOIDED, actor=actor.user_id, merchant_id=merchant_id, subject_id=version_id,
                             payload=self._audit(base, v) | dict(before=fee_text(v), reason=reason))
        return v

    # ------------------------------------------------------------ đối soát lại
    def run(self, merchant_id: str, actor: Actor, date_from: str, date_to: str, scope: str = "CHANGED",
            dry_run: bool = False, trigger: str | None = None) -> dict:
        """`trigger`: mã lần nhập dữ liệu làm phát sinh lần chạy này. Khi đó không có đơn nào cần tính lại vẫn ghi nhận lần chạy."""
        if date_to < date_from:
            raise DomainError("date_range_invalid", "Ngày kết thúc phải sau ngày bắt đầu.", 422)
        if (date.fromisoformat(date_to) - date.fromisoformat(date_from)).days >= MAX_RUN_DAYS:
            raise DomainError("date_range_too_long", f"Mỗi lần đối soát tối đa {MAX_RUN_DAYS} ngày.", 422)
        if not trigger:  # tiền mới về cho đơn cũ vẫn phải tính, nên lần chạy sau khi nhập dữ liệu không bị chặn
            ensure_open(self.conn, merchant_id, date_from, pick=True)
        started = now()
        with self.lock, self.dirty_on_error(merchant_id):
            self.refresh(merchant_id)
            with db.transaction(self.conn):
                self.refresh(merchant_id)  # máy chủ khác có thể vừa đối soát xong trong lúc chờ khóa kho
                versions = self._versions(merchant_id)
                active = self._active(versions)
                r = dict(run_id=f"RUN-{uuid.uuid4().hex[:8]}", merchant_id=merchant_id, date_from=date_from, date_to=date_to,
                         scope=scope, fee_version_ids=active)
                before = {f["order_id"]: f for f in repo.findings(self.conn, merchant_id) if date_from <= f["order_time"][:10] <= date_to}
                _, findings = self._analyse(merchant_id, self.fees_of(merchant_id, r, versions))
                after = {f["order_id"]: f for f in findings if f["order_id"] in before}
                # So sau khi qua JSON, vì bản đã lưu cũng qua JSON.
                changed = {i for i, f in after.items() if json.loads(json.dumps(f)) != before[i]}
                open_ = {i for i, f in before.items() if f["status"] != "MATCHED"}
                todo = set(before) if scope == "ALL" else open_ | changed
                r |= dict(orders_total=len(before), orders_processed=len(todo), orders_skipped=len(before) - len(todo), orders_changed=len(changed),
                          orders_unmatched=len(open_), orders_fee_changed=len(changed - open_),
                          need_action=sum(f["status"] not in ("MATCHED", "WAIT") for f in findings) - len(self.approvals.handled_orders(merchant_id, findings)))
                if dry_run:
                    return r
                if not todo and not trigger:
                    raise DomainError("nothing_to_run", "Không có đơn cần đối soát trong khoảng ngày này.", 409)
                last = self._runs(merchant_id)
                r |= dict(status="DONE", progress_pct=100, trigger=trigger, run_no=last[0]["run_no"] + 1 if last else 1,
                          rule_version=config.RULE_VERSION, requested_by=actor.user_id, started_at=started, finished_at=now())
                repo.save_shop(self.conn, "reconciliation_runs", r)
                for i in sorted(changed):
                    b, a = before[i], after[i]
                    repo.save_shop(self.conn, "reconciliation_run_items", dict(
                        run_id=r["run_id"], order_id=i, fee_version_id=a.get("fee_version_id"),
                        status_before=b["status"], status_after=a["status"], cause_before=b["root_cause_code"], cause_after=a["root_cause_code"],
                        exposure_before_vnd=b["open_exposure_vnd"], exposure_after_vnd=a["open_exposure_vnd"],
                        net_before_vnd=b["entitled_net_vnd"], net_after_vnd=a["entitled_net_vnd"]))
                self._rebuild(merchant_id)
                self._mirror(merchant_id)
                updated = self.approvals.recalculated(merchant_id, changed, actor)
                self.bus.publish(ev.RUN_FINISHED, actor=actor.user_id, merchant_id=merchant_id, subject_id=r["run_id"],
                                 payload={k: r[k] for k in ("date_from", "date_to", "scope", "orders_total", "orders_processed",
                                                            "orders_skipped", "orders_changed", "need_action", "fee_version_ids", "trigger")}
                                 | dict(updated_actions=updated))
            self._built[merchant_id] = r["run_id"]
        return r

    def run_all(self, merchant_id: str, actor: Actor, trigger: str) -> dict:
        """Tính lại cả kỳ dữ liệu sau khi có tiền mới."""
        return self.run(merchant_id, actor, cal.FIRST_DATE.isoformat(), cal.CUTOFF_DATE.isoformat(), trigger=trigger)

    def runs(self, merchant_id: str) -> list[dict]:
        return self._runs(merchant_id)

    def run_detail(self, merchant_id: str, run_id: str) -> dict:
        r = next((x for x in self._runs(merchant_id) if x["run_id"] == run_id), None)
        if not r:
            raise DomainError("not_found", f"Không có lần đối soát {run_id}.", 404)
        return r | dict(items=repo.run_items(self.conn, run_id))

    def analysis_at(self, merchant_id: str, cutoff: date) -> tuple[dict, list[dict]]:
        return self._analyse(merchant_id, self.fees_of(merchant_id), cutoff)

    def reset_demo(self, merchant_id: str, actor: Actor) -> int:
        """Làm lại demo: bỏ đề xuất và cài đặt của shop, kết quả về như lúc chỉ có hợp đồng gốc. Trả về số đề xuất đã xóa."""
        with self.lock, self.dirty_on_error(merchant_id), db.transaction(self.conn):
            removed = self.approvals.reset_demo(merchant_id, actor)
            had_runs = repo.latest_run_id(self.conn, merchant_id) is not None
            repo.clear_shop(self.conn, merchant_id)
            # shop mẫu không có tài khoản để tự đặt lại tiến độ tư vấn
            self.conn.execute(f"DELETE FROM bank_leads WHERE merchant_id IN ({', '.join('?' * len(SAMPLE_SHOPS))})", tuple(SAMPLE_SHOPS))
            if had_runs:
                self._rebuild(merchant_id)
                self._mirror(merchant_id)
            self._built[merchant_id] = None
        return removed
