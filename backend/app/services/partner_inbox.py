"""Xử lý tin đối tác gửi tới: kiểm chữ ký, chống trùng, gán vào đơn, rồi theo dõi lại các đề xuất.

Nguyên tắc: chỉ tiền thật về tài khoản ngân hàng mới làm đổi trạng thái đề xuất. Hãng giao hoặc cổng báo "đã chuyển",
"đã thanh toán" thì ghi nhận, không tự đóng ca.

Khóa chống trùng được giữ chỗ trong CÙNG giao dịch với thay đổi: gửi lại bao nhiêu lần cũng chỉ có tác dụng một lần.
Không lưu nội dung gốc của webhook (có tên người chuyển, số tài khoản).
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass
from datetime import datetime

from .. import db, telemetry
from .. import events as ev
from .. import repository as repo
from ..approvals.fsm import Actor
from ..audit.log import VN_TZ
from ..ingest.pii import token_for
from ..partners import ghn, sepay, vnpay
from ..partners.common import BadPayload, BadSignature
from ..partners.simulator import Keys

MAX_BODY = 64 * 1024


@dataclass(frozen=True)
class Reply:
    """Trả lời theo đúng quy ước của từng đối tác, không theo định dạng lỗi của API mình."""
    status: int
    body: dict
    outcome: str  # chỉ dùng nội bộ: log và trang trình diễn


class PartnerInbox:
    def __init__(self, conn, bus: ev.EventBus, approvals, keys: Keys, clock=time.time):
        self.conn, self.bus, self.approvals, self.keys, self.clock = conn, bus, approvals, keys, clock

    # ------------------------------------------------------------ từng đối tác
    def sepay(self, headers, raw: bytes) -> Reply:
        def handle():
            sepay.verify(raw, headers, self.keys.sepay, self.clock())
            e = sepay.parse(raw)
            mid = self._merchant_of_account(e["account_no"])
            order = self._order_in_text(mid, e["description"]) if mid and e["amount_vnd"] > 0 else None
            outcome = "unknown_account" if not mid else "money_out" if e["amount_vnd"] < 0 else \
                "credited" if order else "unmatched"

            def credit():
                return self.approvals.add_receipt(mid, order, "bank_credit", e["amount_vnd"],
                                                  Actor("partner:sepay", "system", "SePay"))
            return self._once("sepay", e["event_key"], "bank_credit" if e["amount_vnd"] > 0 else "bank_debit", mid,
                              order, e["amount_vnd"], outcome, credit if order else None)
        # Tài khoản lạ, tiền chưa gán được đơn vẫn trả thành công: đã nhận đủ tin, gửi lại cũng không khác gì.
        return self._run("sepay", handle, ok=lambda o: (200, sepay.OK),
                         bad=lambda reason: (401 if reason == "bad_signature" else 400,
                                             dict(success=False, message=reason)), crash=(500, dict(success=False)))

    def vnpay(self, params: dict[str, str]) -> Reply:
        def handle():
            vnpay.verify(params, self.keys.vnpay)
            e = vnpay.parse(params)
            p = self._row("SELECT * FROM payments WHERE payment_id = ? AND provider = 'VNPAY'", e["payment_id"])
            if not p or self._terminal_owner(e["terminal"]) != p["merchant_id"]:
                return "order_not_found"
            if int(p["amount_vnd"]) != e["amount_vnd"]:
                return "invalid_amount"
            if p["status"] == "CAPTURED" or self._seen("vnpay", e["event_key"].split(":")[0] + ":00"):
                return "already_confirmed"
            return self._once("vnpay", e["event_key"], f"payment_{e['status']}", p["merchant_id"], p["order_id"],
                              e["amount_vnd"], "recorded")
        code = dict(order_not_found="01", invalid_amount="04", already_confirmed="02", duplicate="02")
        return self._run("vnpay", handle, ok=lambda o: (200, vnpay.reply(code.get(o, "00"))),
                         bad=lambda reason: (200, vnpay.reply("97" if reason == "bad_signature" else "99")),
                         crash=(200, vnpay.reply("99")))

    def ghn(self, headers, raw: bytes) -> Reply:
        def handle():
            ghn.verify(headers, self.keys.ghn)
            e = ghn.parse(raw)
            s = self._row("SELECT * FROM cod_shipments WHERE order_id = ? AND carrier = 'GHN'", e["order_id"])
            if not s or s.get("tracking_no") != e["tracking_no"] or \
                    int(s["merchant_id"].rsplit("-", 1)[1]) != e["shop_id"]:
                return "order_not_found"
            return self._once("ghn", e["event_key"], f"ghn_{e['type']}", s["merchant_id"], s["order_id"],
                              e["cod_amount_vnd"], "recorded")

        def ok(outcome):  # GHN không gửi lại khi nhận 4xx và gửi lại khi nhận 5xx
            return (404, dict(received=False)) if outcome == "order_not_found" else (200, dict(received=True))
        return self._run("ghn", handle, ok=ok,
                         bad=lambda reason: (401 if reason == "bad_signature" else 400, dict(received=False)),
                         crash=(500, dict(received=False)))

    # ------------------------------------------------------------ dùng chung
    def _run(self, partner: str, handle, *, ok, bad, crash) -> Reply:
        try:
            outcome = handle()
            reply = Reply(*ok(outcome), outcome)
        except (BadSignature, BadPayload) as e:
            outcome = "bad_signature" if isinstance(e, BadSignature) else "bad_payload"
            self.bus.publish(ev.REQUEST_REJECTED, actor=f"partner:{partner}", merchant_id=None, subject_id=partner,
                             payload=dict(reason=outcome))
            reply = Reply(*bad(outcome), outcome)
        except Exception as e:  # noqa: BLE001 - đối tác phải nhận đúng dạng trả lời của họ để còn gửi lại
            telemetry.log("partner_error", 40, partner=partner, error=type(e).__name__, where=telemetry.where(e))
            reply = Reply(*crash, "error")
        telemetry.log("partner_event", partner=partner, outcome=reply.outcome, status=reply.status)
        return reply

    def _once(self, partner: str, key: str, kind: str, mid: str | None, order: str | None, amount: int, outcome: str,
              effect=None) -> str:
        with db.transaction(self.conn):
            n = self.conn.execute("INSERT INTO partner_events (partner, event_key, kind, merchant_id, order_id, amount_vnd, "
                                  "outcome, received_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
                                  "ON CONFLICT (partner, event_key) DO NOTHING",
                                  (partner, key, kind, mid, order, amount, outcome, datetime.now(VN_TZ).isoformat(timespec="milliseconds"))).rowcount
            if not n:
                return "duplicate"
            self.bus.publish(ev.PARTNER_EVENT, actor=f"partner:{partner}", merchant_id=mid,
                             subject_id=f"FND-{order}" if order else None,
                             payload=dict(partner=partner, kind=kind, amount_vnd=amount, outcome=outcome))
            if effect:
                effect()
        return outcome

    def _seen(self, partner: str, key: str) -> bool:
        return self.conn.execute("SELECT 1 FROM partner_events WHERE partner = ? AND event_key = ?",
                                 (partner, key)).fetchone() is not None

    def _row(self, sql: str, *params) -> dict | None:
        r = self.conn.execute(sql, params).fetchone()
        return dict(r) if r else None

    def _merchant_of_account(self, account_no: str) -> str | None:
        """Kho chỉ có token của số tài khoản: token hóa số vừa nhận rồi so token."""
        r = self._row("SELECT merchant_id FROM merchants WHERE owner_account IN (?, ?)", account_no,
                      token_for(account_no, "account"))
        return r["merchant_id"] if r else None

    def _terminal_owner(self, terminal: str) -> str | None:
        m = re.fullmatch(r"FMS(\d{5})", terminal)
        return f"MCH-{int(m[1]):03d}" if m else None

    def _order_in_text(self, mid: str, content: str) -> str | None:
        """Tìm mã đơn, mã thanh toán hoặc mã vận đơn đứng riêng trong nội dung chuyển khoản. Ra hai đơn thì để người xem."""
        words = set(re.findall(r"[A-Z0-9-]{5,40}", content.upper()))
        words |= {f"ORD-{w[3:]}" for w in words if re.fullmatch(r"ORD[A-Z0-9]{4,6}", w)}  # ngân hàng hay bỏ dấu gạch
        scope = db.MerchantScope(self.conn, mid)
        keys = (("sales_orders", "order_id"), ("payments", "provider_order_ref"), ("cod_shipments", "tracking_no"))
        found = {r["order_id"] for t, col in keys for r in scope.table(t) if r.get(col) and r[col] in words}
        return found.pop() if len(found) == 1 else None


def events_of(conn, merchant_id: str, limit: int = 20) -> list[dict]:
    return db.rows(conn, "SELECT partner, kind, order_id, amount_vnd, outcome, received_at FROM partner_events "
                         "WHERE merchant_id = ? ORDER BY received_at DESC LIMIT ?", (merchant_id, limit))
