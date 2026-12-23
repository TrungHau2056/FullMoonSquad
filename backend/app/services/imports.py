"""Nhập dữ liệu: đọc file, ghép cột, chuẩn hóa, báo dòng lỗi và dòng trùng, chờ xác nhận rồi mới lưu và đối soát lại.

- Một giao dịch chỉ ghi nhận một lần: so với dữ liệu đã có, với các lần nhập trước và trong chính file; khóa chính của import_rows chặn
  cả trường hợp hai người cùng nhập một lúc.
- Máy chủ không giữ file. Bước xem trước và bước xác nhận đều gửi lại file, nên chạy được trên nhiều máy chủ.
- Sao kê ngân hàng làm thay đổi kết quả đối soát (rules/imported.py). Các nguồn khác được kiểm, lưu và gắn với đơn để tra cứu.
"""
from __future__ import annotations

import hashlib
import re
import uuid
from collections import Counter

from .. import db
from .. import events as ev
from .. import repository as repo
from ..approvals.fsm import Actor, DomainError
from ..approvals.service import now
from ..ingest.pii import PHONE_RE, redact
from ..rules import calendar as cal
from .file_reader import plain, read_table, to_date, to_money
from .period import dmy, locked_until

SOURCES = {"oms": "Phần mềm bán hàng", "bank": "Tài khoản ngân hàng", "books": "Sổ kế toán", "gateway": "Cổng thanh toán, ví điện tử",
           "carrier": "Hãng giao hàng", "marketplace": "Sàn thương mại điện tử"}
# nguồn → [(mã trường, tên cột trong file mẫu, kiểu, bắt buộc, các tên khác hay gặp)]
TEMPLATES: dict[str, list[tuple]] = {
    "bank": [("date", "Ngày giao dịch", "date", True, ("ngày gd", "ngày hiệu lực", "transaction date", "date", "value date")),
             ("money_in", "Số tiền vào", "money", True, ("ghi có", "phát sinh có", "credit", "tiền vào", "số tiền", "số tiền gd")),
             ("money_out", "Số tiền ra", "money", False, ("ghi nợ", "phát sinh nợ", "debit", "tiền ra")),
             ("description", "Nội dung", "text", True, ("diễn giải", "nội dung giao dịch", "description", "mô tả")),
             ("code", "Mã giao dịch", "code", False, ("số tham chiếu", "reference", "ref", "số bút toán", "ft"))],
    "oms": [("code", "Mã đơn", "code", True, ("order id", "mã đơn hàng", "số đơn hàng")),
            ("date", "Ngày đặt", "date", True, ("ngày tạo đơn", "thời gian đặt")),
            ("channel", "Kênh", "text", False, ("nguồn đơn", "kênh bán")),
            ("amount", "Tổng tiền", "money", True, ("thành tiền", "tổng thanh toán")),
            ("method", "Phương thức thanh toán", "text", False, ("hình thức tt", "thanh toán")),
            ("status", "Trạng thái", "text", False, ("tình trạng",))],
    "books": [("code", "Số chứng từ", "code", True, ("số ct",)), ("date", "Ngày ghi sổ", "date", True, ("ngày hạch toán",)),
              ("account", "Tài khoản", "text", True, ("tk",)), ("amount", "Nợ", "money", False, ("ps nợ", "phát sinh nợ")),
              ("credit", "Có", "money", False, ("ps có", "phát sinh có")), ("order", "Mã đơn", "text", False, ("order id",))],
    "gateway": [("code", "Mã giao dịch", "code", True, ("số tham chiếu", "transaction id")), ("order", "Mã đơn", "text", False, ("order id",)),
                ("date", "Ngày thanh toán", "date", True, ("thời gian tt",)), ("amount", "Số tiền", "money", True, ("giá trị gd",)),
                ("fee", "Phí", "money", False, ("phí dịch vụ",)), ("net", "Thực nhận", "money", False, ("số tiền nhận",))],
    "carrier": [("code", "Mã vận đơn", "code", True, ("tracking", "mã vận chuyển")), ("order", "Mã đơn", "text", False, ("order id",)),
                ("date", "Ngày giao", "date", True, ("ngày giao thành công",)), ("amount", "Tiền thu hộ", "money", True, ("cod", "tiền cod")),
                ("fee", "Phí", "money", False, ("phí dịch vụ", "phí giao hàng")), ("paid_on", "Ngày trả tiền", "date", False, ("ngày đối soát",))],
    "marketplace": [("code", "Mã đơn sàn", "code", True, ("order sn", "mã đơn hàng")), ("date", "Ngày đặt", "date", True, ("ngày tạo đơn",)),
                    ("amount", "Doanh thu", "money", True, ("giá trị đơn",)), ("commission", "Hoa hồng", "money", False, ("phí cố định sàn", "phí hoa hồng")),
                    ("fee", "Phí thanh toán", "money", False, ("phí giao dịch",)), ("net", "Thực nhận", "money", False, ("số tiền nhận",))],
}
# Mã chứng từ nào của dữ liệu đã có được coi là cùng một bản ghi với cột mã của từng nguồn
KNOWN = {"oms": (("sales_orders", "order_id"), ("sales_orders", "channel_order_ref")), "books": (("gl_journal", "journal_id"),),
         "gateway": (("payments", "payment_id"), ("payments", "provider_txn_id")),
         "carrier": (("cod_shipments", "shipment_id"), ("cod_shipments", "tracking_no")), "marketplace": (("sales_orders", "channel_order_ref"),)}
CODE_RE = re.compile(r"[A-Z0-9](?:[A-Z0-9-]{3,}[A-Z0-9])")
SEP = "\x1f"


def template(source: str) -> list[dict]:
    return [dict(field=f, label=label, type="text" if kind == "code" else kind, required=need) for f, label, kind, need, _ in TEMPLATES[source]]


def suggest(source: str, columns: list[str]) -> dict[str, str]:
    """Ghép tên cột trong file với từng trường: trùng tên mẫu trước, rồi tới các tên hay gặp."""
    by_name = {plain(c): c for c in reversed(columns) if c}
    out: dict[str, str] = {}
    for aliases_too in (False, True):
        for f, label, _, _, aliases in TEMPLATES[source]:
            names = [plain(a) for a in aliases] if aliases_too else [plain(label)]
            hit = next((by_name[n] for n in names if n in by_name and by_name[n] not in out.values()), None)
            if f not in out and hit:
                out[f] = hit
    return out


def _value(kind: str, text: str):
    return to_date(text) if kind == "date" else to_money(text) if kind == "money" else text


def _fingerprint(day: str | None, amount: int | None, text: str) -> str:
    return "H" + hashlib.sha256(f"{day}|{amount}|{plain(text)}".encode()).hexdigest()[:16].upper()


def _code(text: str) -> str:
    code = re.sub(r"\s+", "", text).upper()[:64]
    return "H" + hashlib.sha256(code.encode()).hexdigest()[:16].upper() if PHONE_RE.fullmatch(code) else code  # không lưu số điện thoại


class ImportService:
    def __init__(self, conn, bus: ev.EventBus, fees, settings):
        self.conn, self.bus, self.fees, self.settings = conn, bus, fees, settings

    # ------------------------------------------------------------ đọc và kiểm file
    def preview(self, merchant_id: str, source: str, name: str, raw: bytes, mapping: dict[str, str] | None = None,
                fixes: dict[str, dict[str, str]] | None = None, effect: bool = True) -> dict:
        """Kết quả kiểm file, không lưu gì. `mapping`: trường → tên cột. `fixes`: số dòng → {trường: giá trị sửa tay}.
        `effect`: tính thử xem đơn nào đổi kết quả (chỉ với sao kê)."""
        columns, rows = read_table(raw)
        fields = TEMPLATES[source]
        given = {f: c for f, c in (suggest(source, columns) if mapping is None else mapping).items() if c}
        unknown = [c for c in given.values() if c not in columns]
        if unknown or set(given) - {f[0] for f in fields}:
            raise DomainError("mapping_invalid", f"File không có cột {unknown[0]}." if unknown else "Trường ghép cột không hợp lệ.", 422)
        if len(set(given.values())) < len(given):
            raise DomainError("mapping_invalid", "Mỗi cột chỉ ghép với một trường.", 422)
        at = {f: columns.index(c) for f, c in given.items()}
        out = dict(source_type=source, file_name=redact(name.strip())[:120], columns=columns, template=template(source), mapping=given,
                   missing_fields=[label for f, label, _, need, _ in fields if need and f not in given], rows_total=len(rows),
                   matches_template=[plain(c) for c in columns] == [plain(f[1]) for f in fields],
                   # ví dụ dòng đầu có dữ liệu: chữ trong file → giá trị sau khi chuẩn hóa
                   examples={f: next((dict(raw=redact(r[at[f]]), value=_value(kind, redact(r[at[f]]))) for _, r in rows if r[at[f]]), None)
                             for f, _, kind, _, _ in fields if f in at},
                   rows_new=0, rows_duplicate=0, rows_error=0, rows_matched=0, rows_outgoing=0, date_from=None, date_to=None, records=[], problems=[], changes=[])
        if out["missing_fields"]:
            return out
        records, problems, outgoing = self._check(merchant_id, source, rows, at, fixes or {})
        count = Counter(p["status"] for p in problems)
        days = [r["record_date"] for r in records]
        out |= dict(rows_new=len(records), rows_duplicate=count["duplicate"], rows_error=count["error"],
                    rows_matched=sum(bool(r["order_id"]) for r in records), date_from=min(days, default=None), date_to=max(days, default=None),
                    records=records, problems=problems, rows_outgoing=outgoing)
        if effect and source == "bank" and records:
            out["changes"] = self.fees.try_rows(merchant_id, records)
        return out

    def _check(self, merchant_id: str, source: str, rows: list[tuple[int, list[str]]], at: dict[str, int], fixes: dict) -> tuple[list[dict], list[dict], int]:
        scope, fields = db.MerchantScope(self.conn, merchant_id), [f for f in TEMPLATES[source] if f[0] in at]
        known, orders = self._known(scope, merchant_id, source), self._order_keys(scope)
        # Giá trị từng dòng sau khi áp phần sửa tay; phần chữ được che thông tin cá nhân một lượt cho cả file.
        cells = [{f: (fixes.get(str(n), {}).get(f) or r[at[f]]).replace(SEP, " ").strip() for f, *_ in fields} for n, r in rows]
        wordy = [f for f, _, kind, _, _ in fields if kind == "text"]
        safe = iter(redact(SEP.join(c[f] for c in cells for f in wordy)).split(SEP)) if wordy else iter(())
        records, problems, seen, outgoing, until = [], [], set(), 0, locked_until(self.conn, merchant_id)
        for (n, _), given in zip(rows, cells):
            keys = set(CODE_RE.findall(" ".join(v for f, v in given.items() if f in ("code", "order", "description")).upper()))
            given |= {f: next(safe) for f in wordy}
            values, bad = {}, None
            for f, label, kind, need, _ in fields:
                values[f] = _value(kind, given[f]) if given[f] else None
                if given[f] and values[f] is None:
                    bad = bad or (f, f"{label} không đọc được: {given[f][:40]}")
                elif need and not given[f] and not (f == "money_in" and given.get("money_out")):
                    bad = bad or (f, f"Thiếu {label.lower()}")
            day, text = values.get("date"), given.get("description") or given.get("order") or ""
            amount = values.get("amount")
            if source == "bank":
                amount = (values.get("money_in") or 0) - abs(values.get("money_out") or 0)
            if source == "books":
                amount = (values.get("amount") or 0) - (values.get("credit") or 0)
            if not bad and source in ("bank", "books") and not amount:
                bad = ("money_in" if source == "bank" else "amount", "Không có số tiền")
            if not bad and day > cal.CUTOFF_DATE.isoformat():
                bad = ("date", f"Ngày sau ngày chốt số liệu {cal.CUTOFF_DATE:%d/%m/%Y}")
            line = dict(line_no=n, record_date=day, amount_vnd=amount, text=text[:200])
            if bad:
                problems.append(line | dict(status="error", field=bad[0], reason=bad[1]))
                continue
            code, mark = _code(given.get("code") or ""), _fingerprint(day, amount, text)
            key = f"{code}:{mark}" if source == "books" else code or mark  # một chứng từ kế toán có nhiều dòng
            old = known.get(code) if code else None
            if code and old not in (None, "?", amount):
                problems.append(line | dict(status="error", field="code", reason=f"Mã {code} đã có nhưng khác số tiền. Kiểm tra lại dòng này"))
                continue
            # Không có mã thì nhận ra dòng trùng bằng ngày, số tiền và nội dung. Có mã thì hai giao dịch giống hệt nhau vẫn là hai.
            before = old is not None or known.get(key) is not None or known.get(("same" if code else "any", mark)) is not None
            if before or key in seen:
                problems.append(line | dict(status="duplicate", field=None, reason="Đã có trong hệ thống" if before else "Lặp lại trong file"))
                continue
            if until and day <= until:
                problems.append(line | dict(status="error", field=None, reason=f"Thuộc kỳ đã khóa đến {dmy(until)}"))
                continue
            seen.add(key)
            hits = {orders[k] for k in keys if k in orders}
            # Tiền ra có nhắc mã đơn: có thể là hoàn khách, trả nhà cung cấp hoặc đối tác thu lại. Không đoán, không trừ vào đơn.
            if source == "bank" and amount < 0 and hits:
                outgoing += 1
                hits = set()
            records.append(dict(merchant_id=merchant_id, source_type=source, row_key=key, line_no=n, order_id=hits.pop() if len(hits) == 1 else None,
                                record_date=day, amount_vnd=amount, description=text[:300], fingerprint=mark, has_code=bool(code),
                                values={k: v for k, v in values.items() if k not in ("description", "date", "code") and v not in (None, "")}))
        hidden = redact(SEP.join(p["reason"] for p in problems)).split(SEP) if problems else []  # che một lượt, không che từng dòng
        return records, [p | dict(reason=r) for p, r in zip(problems, hidden)], outgoing

    def _known(self, scope: db.MerchantScope, merchant_id: str, source: str) -> dict:
        """Bản ghi đã có. Mã → số tiền ("?" khi không so số tiền được). ("any", dấu): so cho dòng không có mã.
        ("same", dấu): bản ghi cũ không có mã, so cho cả dòng có mã."""
        out: dict = {}
        if source == "bank":
            for b in scope.table("bank_statement"):
                out["any", _fingerprint(b["value_date"], b["amount_vnd"], b["description"] or "")] = True
                out |= {b[k].upper(): b["amount_vnd"] for k in ("bank_ref", "end_to_end_id", "bank_line_id") if b.get(k)}
        for table, col in KNOWN.get(source, ()):
            out |= {r[col].upper(): "?" for r in scope.table(table) if r.get(col)}
        for r in repo.shop_rows(self.conn, "import_rows", merchant_id):
            if r["source_type"] == source:
                out[r["row_key"]] = r["amount_vnd"]
                out["any", r["fingerprint"]] = True
                if not r["has_code"]:
                    out["same", r["fingerprint"]] = True
        return out

    @staticmethod
    def _order_keys(scope: db.MerchantScope) -> dict[str, str]:
        """Mã đơn, mã đơn kênh, mã vận đơn, mã giao dịch → đơn hàng. Mã trỏ tới nhiều đơn thì bỏ, không đoán."""
        orders = scope.table("sales_orders")
        refs = {o["channel_order_ref"]: o["order_id"] for o in orders if o["channel_order_ref"]}
        pairs = [(o["order_id"], o["order_id"]) for o in orders] + list(refs.items())
        pairs += [(x.get(c), x["order_id"]) for x in scope.table("cod_shipments") for c in ("shipment_id", "tracking_no")]
        pairs += [(p.get(c), refs.get(p.get("provider_order_ref"), p["order_id"])) for p in scope.table("payments") for c in ("payment_id", "provider_txn_id")]
        out: dict[str, str | None] = {}
        for key, order in pairs:
            if key:
                out[key.upper()] = order if out.get(key.upper(), order) == order else None
        return {k: v for k, v in out.items() if v}

    # ------------------------------------------------------------ xác nhận nhập
    def confirm(self, merchant_id: str, source: str, actor: Actor, name: str, raw: bytes, mapping: dict | None, fixes: dict | None) -> dict:
        with self.fees.lock, self.fees.dirty_on_error(merchant_id), db.transaction(self.conn):
            p = self.preview(merchant_id, source, name, raw, mapping, fixes, effect=False)
            if p["missing_fields"]:
                raise DomainError("mapping_incomplete", f"Chưa ghép cột: {', '.join(p['missing_fields']).lower()}.", 422)
            if not p["records"]:
                raise DomainError("nothing_to_import", "File không có dòng mới: mọi dòng đã có trong hệ thống hoặc bị lỗi.")
            b = dict(import_id=f"IMP-{uuid.uuid4().hex[:8]}", merchant_id=merchant_id, source_type=source, created_by=actor.user_id, created_at=now(),
                     **{k: p[k] for k in ("file_name", "rows_total", "rows_new", "rows_duplicate", "rows_error", "rows_matched", "date_from", "date_to",
                                          "mapping")})
            repo.save_shop(self.conn, "import_batches", b)
            repo.add_import_rows(self.conn, [r | dict(import_id=b["import_id"]) for r in p["records"]])
            self.settings.touch_file(merchant_id, actor, source)
            self.bus.publish(ev.DATA_IMPORTED, actor=actor.user_id, merchant_id=merchant_id, subject_id=b["import_id"],
                             payload={k: b[k] for k in ("source_type", "file_name", "rows_total", "rows_new", "rows_duplicate", "rows_error", "rows_matched")})
            run = None
            if source == "bank":
                run = self.fees.run_all(merchant_id, actor, b["import_id"])
        return b | dict(run=run)

    # ------------------------------------------------------------ nguồn dữ liệu, đồng bộ
    def sources(self, merchant_id: str) -> list[dict]:
        saved = {s["source_type"]: s for s in repo.shop_rows(self.conn, "source_connections", merchant_id)}
        batches = sorted(repo.shop_rows(self.conn, "import_batches", merchant_id), key=lambda b: b["created_at"], reverse=True)
        out = []
        for k, label in SOURCES.items():
            s, mine = saved.get(k, {}), [b for b in batches if b["source_type"] == k]
            out.append(dict(source_type=k, label=label, mode=s.get("mode", "sample"), partner_names=s.get("partner_names", []),
                            status=s.get("status", "ACTIVE"), last_synced_at=s.get("last_synced_at"), data_until=cal.CUTOFF_DATE.isoformat(),
                            simulated=s.get("mode", "sample") != "file", rows_imported=sum(b["rows_new"] for b in mine),
                            imports=mine[:10], affects_result=k == "bank", template=template(k)))
        return out

    def sync(self, merchant_id: str, source: str, actor: Actor) -> dict:
        """Lấy thay đổi từ lần đồng bộ thành công gần nhất. Kết nối đang mô phỏng: dữ liệu mẫu dừng ở ngày chốt nên không có dòng mới."""
        with db.transaction(self.conn):
            s = next((x for x in repo.shop_rows(self.conn, "source_connections", merchant_id) if x["source_type"] == source), None)
            if not s or s["mode"] != "api" or s["status"] != "ACTIVE":
                raise DomainError("source_not_connected", "Nguồn này chưa kết nối API hoặc đang tạm dừng.")
            at = now()
            repo.save_shop(self.conn, "source_connections", s | dict(last_synced_at=at))
            self.bus.publish(ev.SOURCE_SYNCED, actor=actor.user_id, merchant_id=merchant_id, subject_id=source, payload=dict(
                source_type=source, partner_names=s["partner_names"], since=s.get("last_synced_at"), rows_new=0, simulated=True))
        return dict(source_type=source, partner_names=s["partner_names"], since=s.get("last_synced_at"), synced_at=at, rows_new=0,
                    rows_duplicate=0, simulated=True)
