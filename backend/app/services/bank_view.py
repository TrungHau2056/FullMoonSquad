"""Màn của cán bộ VPBank: shop nào nên liên hệ, tiền của shop đang về đâu, dịch vụ nào có lý do để tư vấn, đã tư vấn tới đâu.

Chỉ dùng số tổng của shop đã đồng ý (consent RM_VIEW). Shop chưa đồng ý chỉ có tên, không có con số nào, kể cả trong số cộng chung.
Không chấm điểm tín dụng và không gợi ý cho vay. Gợi ý dịch vụ theo quy tắc cố định, AI không tham gia.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import timedelta

from .. import db
from .. import events as ev
from .. import repository as repo
from ..approvals import consent as consent_svc
from ..approvals.fsm import Actor, DomainError
from ..approvals.service import now
from ..rules import calendar as cal
from ..rules.channels import PILOT, PROVIDER_NAMES, nearest_vpbank
from ..rules.metrics import overview

BANK = "VPBank"
ACCOUNT = "ACCOUNT"  # đổi tài khoản nhận tiền, không phải dịch vụ thu tiền
STAGES = ("NEW", "CONTACTED", "INTERESTED", "PILOT", "ACTIVE", "DECLINED")
GROUPS = ("gateway", "qr", "market", "carrier")
GROUP_OF = {"ESCROW": "market", "COD": "carrier", "VIETQR": "qr", "TRANSFER": "qr"}  # còn lại là cổng, ví, thẻ
# Vấn đề đã thấy trong dữ liệu mà dịch vụ thu tiền có thể giúp. Mã khác (sai sổ, trợ giá sàn…) không phải lý do để chào dịch vụ.
# Mỗi mã: (vấn đề, câu mở lời cho cán bộ).
REASONS = {
    "COD_NOT_REMITTED": ("đơn COD chưa được hãng vận chuyển trả tiền", "Hỏi hãng vận chuyển đã trả tiền chưa, rồi gợi ý thử QR trả trước cho các đơn sau."),
    "DUPLICATE_CAPTURE": ("đơn khách bị trừ tiền hai lần", "Hỏi shop đã hoàn tiền cho khách chưa, rồi mới giới thiệu cách chặn thu trùng."),
    "TRANSFER_UNMATCHED": ("khoản chuyển khoản không ghi mã đơn", "Hỏi shop có muốn thử QR riêng cho từng đơn để tiền về tự khớp không."),
    "SETTLEMENT_LATE": ("đơn đối tác trả tiền trễ hạn", "Hỏi shop đang chờ tiền từ đối tác nào, có ảnh hưởng tới vốn nhập hàng không."),
    "PROVIDER_HOLD": ("đơn đối tác đang giữ tiền", "Hỏi shop đối tác giữ tiền vì lý do gì và đã nộp chứng từ chưa."),
    "FEE_OVERCHARGE": ("đơn bị thu phí cao hơn hợp đồng", "Hỏi mức phí shop đang trả, so cùng điều kiện rồi mới đề nghị đổi."),
}
# Đúng lúc để liên hệ (giả định [A], cần pilot): tiền đang vướng ở nhóm một dịch vụ thay được từ 1 triệu, hoặc từ 5% tiền shop đã nhận.
NOW_VND, NOW_RATIO = 1_000_000, 0.05
RECENT_DAYS = 30
DOWN_PCT = -30  # doanh thu giảm từ 30% so với 30 ngày liền trước thì báo cho cán bộ (giả định [A]; shop ít đơn nên số này dao động mạnh)
ROUND_VND = 100_000  # nhóm có khi chỉ một đơn: làm tròn xuống để cán bộ không đọc ra số tiền của đúng đơn đó, và số hiện ra không vượt ngưỡng khi số thật chưa tới
# Mô tả ngắn soạn sẵn cho đề xuất gửi shop, cán bộ sửa được.
DRAFT = {
    "MerchantQR": "MerchantQR nhận cả chuyển khoản và thẻ.",
    "EcomPay": "Cổng EcomPay dành cho website bán hàng.",
    "SmartPOS": "SmartPOS nhận cả thẻ và mã QR.",
    ACCOUNT: "Tiền từ sàn và hãng vận chuyển về một tài khoản.",
}
DOING = ("CONTACTED", "INTERESTED", "PILOT")


def _about(vnd: int) -> int:
    return vnd // ROUND_VND * ROUND_VND


def _inflow(scope: db.MerchantScope, method_of: dict[str, str]) -> dict[str, int]:
    """Tiền bán hàng đã vào tài khoản: chỉ dòng sao kê khớp mã với một đợt trả tiền của đối tác. Lãi, góp vốn, khoản lạ không tính.
    Đợt đối tác thu lại tiền thì trừ ra."""
    provider = {s["bank_reference"]: s["provider"] for s in scope.table("settlements") if s["bank_reference"]}
    out = dict.fromkeys(GROUPS, 0)
    for b in scope.table("bank_statement"):
        if p := provider.get(b["end_to_end_id"]):
            out[GROUP_OF.get(method_of.get(p, ""), "gateway")] += b["amount_vnd"]
    return out


def _revenue(findings: list[dict]) -> dict:
    """Doanh thu: tổng giá trị đơn theo ngày đặt, không gồm đơn hủy và đơn trả lại. So 30 ngày gần nhất với 30 ngày liền trước."""
    day = lambda n: (cal.CUTOFF_DATE - timedelta(days=n)).isoformat()
    sold = [(f["order_time"][:10], f["gmv_vnd"]) for f in findings if f["order_status"] not in ("CANCELLED", "RETURNED")]
    last = [v for d, v in sold if d >= day(RECENT_DAYS - 1)]
    prev = [v for d, v in sold if day(2 * RECENT_DAYS - 1) <= d < day(RECENT_DAYS - 1)]
    return dict(last_vnd=sum(last), prev_vnd=sum(prev), last_orders=len(last), prev_orders=len(prev),
                change_pct=round((sum(last) / sum(prev) - 1) * 100) if sum(prev) else None)


def _status(offers: list[dict], revenue: dict) -> list[str]:
    """Tình trạng shop, tách khỏi tiến độ tư vấn: đã gọi rồi thì shop vẫn có thể đang vướng tiền."""
    down = revenue["change_pct"] is not None and revenue["change_pct"] <= DOWN_PCT
    return (["stuck"] if any(o["now"] for o in offers) else []) + (["down"] if down else []) or ["ok"]


def _reason(code: str, fs: list[dict]) -> dict:
    exact = sum(abs(f["open_exposure_vnd"]) for f in fs)
    return dict(code=code, text=REASONS[code][0], opener=REASONS[code][1], orders=len(fs), amount_vnd=_about(exact),
                days_overdue=max((f["days_overdue"] or 0) for f in fs), _exact=exact)


def _moment(offers: list[dict]) -> str:
    """doing: đang tư vấn dở; now: đang vướng đủ lớn mà chưa ai liên hệ; watch: có vấn đề nhỏ hoặc chưa có vấn đề."""
    if any(o["stage"] in DOING for o in offers):
        return "doing"
    return "now" if any(o["now"] and o["stage"] == "NEW" for o in offers) else "watch"


def _offers(findings: list[dict], inflow: dict[str, int], bank_name: str) -> list[dict]:
    groups: dict[str, list[dict]] = defaultdict(list)
    for f in findings:
        if product := nearest_vpbank(f["channel"], f["method"]):
            groups[product].append(f)
    out = []
    for product, fs in groups.items():
        by_code: dict[str, list[dict]] = defaultdict(list)
        for f in fs:
            if f["is_exception"] and f["root_cause_code"] in REASONS:
                by_code[f["root_cause_code"]].append(f)
        reasons = sorted((_reason(c, x) for c, x in by_code.items()), key=lambda r: (-r["_exact"], r["code"]))
        stuck = sum(r.pop("_exact") for r in reasons)
        out.append(dict(product=product, reasons=reasons, stuck_vnd=_about(stuck),
                        now=stuck >= NOW_VND or 0 < sum(inflow.values()) * NOW_RATIO <= stuck,
                        received_vnd=sum(f["received_vnd"] for f in fs), orders=len(fs),
                        providers=sorted({PROVIDER_NAMES.get(f["provider"], f["provider"]) for f in fs}),
                        condition=PILOT[product]))
    if bank_name != BANK and (moved := inflow["market"] + inflow["carrier"]):
        out.append(dict(product=ACCOUNT, reasons=[], stuck_vnd=0, now=False, received_vnd=moved, orders=None, providers=[],
                        condition="Shop chỉ nên đổi nếu thấy lợi, ví dụ sao kê được lấy tự động thay vì tải file (bản này là mô phỏng)."))
    # Có vấn đề thật thì lên trước, rồi mới tới số tiền: không xếp dịch vụ lên đầu chỉ vì nó là của VPBank.
    return sorted(out, key=lambda o: (not o["now"], not o["reasons"], -o["stuck_vnd"], -o["received_vnd"]))


class BankView:
    def __init__(self, conn, bus: ev.EventBus, fees):
        self.conn, self.bus, self.fees = conn, bus, fees

    def _shop(self, m: dict, leads: list[dict], sent: list[dict]) -> dict:
        self.fees.refresh(m["merchant_id"])
        fs = repo.findings(self.conn, m["merchant_id"])
        inflow = _inflow(db.MerchantScope(self.conn, m["merchant_id"]), {f["provider"]: f["method"] for f in fs})
        o, total = overview(fs), sum(inflow.values())
        stage = {x["product"]: x for x in leads}
        last = {x["product"]: {k: x[k] for k in ("status", "sent_at", "answered_at")} for x in sent}  # cũ trước nên còn lại bản mới nhất
        offers = [x | dict(stage=stage.get(x["product"], {}).get("stage", "NEW"),
                           updated_at=stage.get(x["product"], {}).get("updated_at"),
                           sent=last.get(x["product"]), draft=DRAFT[x["product"]]) for x in _offers(fs, inflow, m["bank_name"])]
        revenue = _revenue(fs)
        return dict(revenue=revenue, status=_status(offers, revenue), bank_name=m["bank_name"], at_vpbank=m["bank_name"] == BANK, inflow=inflow, inflow_vnd=total,
                    elsewhere_vnd=0 if m["bank_name"] == BANK else total, orders=o["orders"], matched=o["matched"],
                    match_rate=o["match_rate"], in_transit_vnd=o["in_transit_vnd"], overdue_vnd=_about(o["overdue_vnd"]),
                    overdue_orders=o["overdue_orders"], moment=_moment(offers), offers=offers)

    def portfolio(self) -> dict:
        """Đọc consent và tiến độ một lần cho mọi shop: kho ở xa thì mỗi câu lệnh là một lượt đi về."""
        granted = consent_svc.active_shops(self.conn, "RM_VIEW")
        leads: dict[str, list[dict]] = defaultdict(list)
        for x in repo.bank_leads(self.conn):
            leads[x["merchant_id"]].append(x)
        sent: dict[str, list[dict]] = defaultdict(list)
        for x in repo.service_offers(self.conn):
            sent[x["merchant_id"]].append(x)
        rows, by_group = [], {g: dict(total_vnd=0, elsewhere_vnd=0) for g in GROUPS}
        for m in db.rows(self.conn, "SELECT merchant_id, trade_name, business_type, bank_name FROM merchants ORDER BY merchant_id"):
            mid = m["merchant_id"]
            row = dict(merchant_id=mid, trade_name=m["trade_name"], business_type=m["business_type"], shared=mid in granted)
            if row["shared"]:
                s = self._shop(m, leads[mid], sent[mid])
                for g, v in s["inflow"].items():
                    by_group[g]["total_vnd"] += v
                    by_group[g]["elsewhere_vnd"] += 0 if s["at_vpbank"] else v
                row |= {k: v for k, v in s.items() if k != "inflow"} | dict(sample=consent_svc.is_sample(granted[mid]))
            rows.append(row)
        on = [r for r in rows if r["shared"]]
        on.sort(key=lambda r: (("now", "doing", "watch").index(r["moment"]), -max((o["stuck_vnd"] for o in r["offers"]), default=0), -r["inflow_vnd"]))
        return dict(cutoff_date=cal.CUTOFF_DATE.isoformat(), currency="VND", merchants=len(rows), shared=len(on),
                    sample=sum(r["sample"] for r in on), rule=dict(now_vnd=NOW_VND, now_ratio=NOW_RATIO, down_pct=DOWN_PCT),
                    revenue={k: sum(r["revenue"][k] for r in on) for k in ("last_vnd", "prev_vnd", "last_orders", "prev_orders")},
                    statuses={k: sum(k in r["status"] for r in on) for k in ("stuck", "down", "ok")},
                    moments={k: sum(r["moment"] == k for r in on) for k in ("now", "doing", "watch")},
                    inflow_vnd=sum(r["inflow_vnd"] for r in on),
                    elsewhere_vnd=sum(r["elsewhere_vnd"] for r in on), by_group=by_group,
                    data=on + [r for r in rows if not r["shared"]])

    def detail(self, merchant_id: str) -> dict:
        """Người gọi đã qua Gate, tức là consent RM_VIEW còn hiệu lực."""
        m = db.rows(self.conn, "SELECT merchant_id, trade_name, business_type, bank_name FROM merchants WHERE merchant_id = ?", (merchant_id,))[0]
        s = self._shop(m, repo.bank_leads(self.conn, merchant_id),
                       sorted(repo.shop_rows(self.conn, "service_offers", merchant_id), key=lambda x: (x["sent_at"], x["offer_id"])))
        c, fin = (consent_svc.active(self.conn, merchant_id, p) for p in ("RM_VIEW", "FINANCING"))
        ok = sum(f["received_vnd"] for f in repo.findings(self.conn, merchant_id) if f["status"] == "MATCHED")
        return m | s | dict(cutoff_date=cal.CUTOFF_DATE.isoformat(), currency="VND", shared_until=c["expires_at"], sample=consent_svc.is_sample(c),
                            # Doanh thu để xét vốn cần một đồng ý riêng: đồng ý tư vấn dịch vụ không mở được số này.
                            financing=dict(consent=True, verified_received_vnd=ok, expires_at=fin["expires_at"]) if fin else dict(consent=False))

    def move(self, merchant_id: str, actor: Actor, product: str, stage: str) -> dict:
        offers = {o["product"]: o for o in self.detail(merchant_id)["offers"]}
        if product not in offers:
            raise DomainError("offer_unknown", "Dịch vụ này không có trong gợi ý cho shop.", 404)
        before = offers[product]["stage"]
        lead = dict(merchant_id=merchant_id, product=product, stage=stage, updated_by=actor.user_id, updated_at=now())
        if before != stage:
            with db.transaction(self.conn):
                repo.save_shop(self.conn, "bank_leads", lead)
                self.bus.publish(ev.BANK_LEAD_MOVED, actor=actor.user_id, merchant_id=merchant_id, subject_id=product,
                                 payload=dict(product=product, before=before, after=stage))
        return lead
