"""Đóng vai đối tác: dựng request đúng định dạng và chữ ký của họ từ dữ liệu đang có. Không gọi ra mạng.

Hai cách dùng:
- `via_partner_apis(src)`: cho cả bộ dữ liệu đi vòng qua API đối tác (DATA_SOURCE=partner-sim), để chứng minh phần nhận
  không làm sai một đồng nào.
- `PartnerSimulator`: gửi từng sự kiện vào webhook đang chạy để trình diễn.
"""
from __future__ import annotations

import csv
import json
import secrets
import time
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from . import ghn, sepay, shopee, vnpay


def _secret() -> str:
    return secrets.token_hex(24)


@dataclass(frozen=True)
class Keys:
    """Khóa dùng chung giữa hai bên. Bản mô phỏng tự sinh mỗi lần chạy; kết nối thật thì đọc từ biến môi trường."""
    sepay: str = field(default_factory=_secret, repr=False)
    vnpay: str = field(default_factory=_secret, repr=False)
    ghn: str = field(default_factory=_secret, repr=False)
    shopee: str = field(default_factory=_secret, repr=False)


def shop_number(merchant_id: str) -> int:
    return int(merchant_id.rsplit("-", 1)[1])


def terminal_of(merchant_id: str) -> str:
    return f"FMS{shop_number(merchant_id):05d}"


def _utc(iso: str) -> str:
    return datetime.fromisoformat(iso).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


class PartnerSimulator:
    def __init__(self, keys: Keys, accounts: dict[str, tuple[str, str]] | None = None, clock=time.time):
        """accounts: merchant → (tên ngân hàng, số tài khoản). Ngân hàng giữ số thật; kho của mình chỉ có token."""
        self.keys, self.accounts, self.clock = keys, accounts or {}, clock
        self._escrow: dict[tuple[int, str], dict] = {}

    # ------------------------------------------------------------ SePay
    def sepay(self, *, id: int, bank: str, account: str, at: str, amount: int, content: str, ref: str,
              balance: int = 0, counterparty: str = "") -> tuple[dict, bytes]:
        body = dict(id=id, gateway=bank, transactionDate=at, accountNumber=account, subAccount="", code=None,
                    content=content, transferType="in" if amount > 0 else "out",
                    description=f"{counterparty} {content}".strip(), transferAmount=abs(amount), accumulated=balance,
                    referenceCode=ref)
        raw = json.dumps(body, ensure_ascii=False).encode()
        ts = int(self.clock())
        return {"content-type": "application/json", "x-sepay-timestamp": str(ts),
                "x-sepay-signature": sepay.sign(raw, ts, self.keys.sepay)}, raw

    # ------------------------------------------------------------ VNPAY
    def vnpay(self, *, merchant_id: str, payment_id: str, txn_no: int, amount: int, status: str, info: str,
              paid_at: str = "", bank: str = "NCB") -> dict[str, str]:
        response, transaction = {"success": ("00", "00"), "held": ("07", "07")}.get(status, ("11", "02"))
        p = dict(vnp_TmnCode=terminal_of(merchant_id), vnp_Amount=str(amount * 100), vnp_BankCode=bank,
                 vnp_CardType="QRCODE", vnp_OrderInfo=info, vnp_TransactionNo=str(txn_no), vnp_ResponseCode=response,
                 vnp_TransactionStatus=transaction, vnp_TxnRef=payment_id.replace("-", ""))
        if paid_at:
            p["vnp_PayDate"] = datetime.fromisoformat(paid_at).strftime("%Y%m%d%H%M%S")
        return p | dict(vnp_SecureHash=vnpay.sign(p, self.keys.vnpay))

    # ------------------------------------------------------------ GHN
    def ghn(self, *, merchant_id: str, tracking_no: str, order_id: str, type: str, status: str, at: str, cod: int,
            fee: int, transferred_at: str = "") -> tuple[dict, bytes]:
        body = dict(ShopID=shop_number(merchant_id), Time=_utc(at), OrderCode=tracking_no, ClientOrderCode=order_id,
                    Type=type, Description="", Status=status, Reason="", ReasonCode="", CODAmount=cod,
                    CODTransferDate=_utc(transferred_at) if transferred_at else None, PaymentType=1,
                    IsPartialReturn=False, PartialReturnCode="", Fee=dict(MainService=fee, CODFee=0, Total=0),
                    TotalFee=fee, Warehouse="", ShipperName="", ShipperPhone="", PodURL="")
        return {"content-type": "application/json", ghn.TOKEN_HEADER.lower(): self.keys.ghn}, json.dumps(body).encode()

    # ------------------------------------------------------------ Shopee (mình hỏi, Shopee trả lời)
    PARTNER_ID = 1000001

    def shop_token(self, shop_id: int) -> str:
        return f"sim-{shop_id}"

    def add_escrow(self, shop_id: int, order_sn: str, lines: dict[str, int]) -> None:
        tax = -lines.get("withholding", 0)
        self._escrow[shop_id, order_sn] = dict(
            escrow_amount=sum(lines.values()), voucher_from_shopee=lines.get("platform_subsidy", 0),
            commission_fee=-lines.get("commission", 0), service_fee=0,
            seller_transaction_fee=-lines.get("payment_fee", 0), withholding_vat_tax=tax * 2 // 3,
            withholding_pit_tax=tax - tax * 2 // 3, actual_shipping_fee=-lines.get("shipping_fee", 0),
            buyer_paid_shipping_fee=0, shopee_shipping_rebate=0)

    def shopee_server(self, path: str, q: dict) -> dict:
        want = shopee.sign(q["partner_id"], path, q["timestamp"], q["access_token"], q["shop_id"], self.keys.shopee)
        if q["sign"] != want or q["access_token"] != self.shop_token(q["shop_id"]):
            return dict(error="error_sign", message="Wrong sign.")
        income = self._escrow.get((q["shop_id"], q["order_sn"]))
        if path != shopee.ESCROW_PATH or income is None:
            return dict(error="error_not_found", message="")
        return dict(error="", message="", response=dict(order_sn=q["order_sn"], order_income=income))

    def shopee_client(self) -> shopee.ShopeeClient:
        return shopee.ShopeeClient(self.PARTNER_ID, self.keys.shopee, self.shopee_server, self.clock)


def bank_accounts(data_dir: Path) -> dict[str, tuple[str, str]]:
    """Đọc số tài khoản gốc từ dữ liệu nguồn, vì đây là thứ ngân hàng biết. Chỉ simulator dùng."""
    root = Path(data_dir)
    path = next(p for p in (root / "data" / "merchants.csv", root / "merchants.csv") if p.exists())
    with open(path, encoding="utf-8-sig") as f:
        return {r["merchant_id"]: (r["bank_name"], r.get("bank_account_no") or r["owner_account"])
                for r in csv.DictReader(f)}


# ------------------------------------------------------------------ cho cả bộ dữ liệu đi vòng qua API đối tác
ESCROW_LINES = ("sale", "platform_subsidy", "commission", "payment_fee", "withholding", "shipping_fee")
# Cột đối tác KHÔNG gửi: vẫn lấy từ file nguồn (xem docs/data/partner-apis.md). Mọi cột khác chỉ lấy từ phần nhận.
FROM_FILE = {
    "bank_statement": ("counterparty",),
    "payments": ("merchant_id", "order_id", "channel_code", "provider_code", "method_code", "provider_order_ref",
                 "initiated_at", "fee_vnd", "net_vnd", "payer_name"),
    "cod_shipments": ("shipment_id", "merchant_id", "carrier", "expected_remit_date"),
    "settlement_lines": ("line_id", "settlement_id", "merchant_id", "provider_code", "channel_order_ref",
                         "provider_txn_id", "line_type", "description"),
}


def _merge(table: str, source: dict, received: dict) -> dict:
    """Thiếu cột nào ở cả hai phía thì KeyError ngay, không lấy lén từ file."""
    keep = FROM_FILE[table]
    return {c: source[c] if c in keep else str(received[c]) for c in source}


def via_partner_apis(src: dict[str, list[dict]]) -> dict[str, list[dict]]:
    keys = Keys()
    sim = PartnerSimulator(keys)
    owner = {a["account_no"]: a["merchant_id"] for a in src["bank_accounts"]}

    def bank(r: dict) -> dict:
        headers, raw = sim.sepay(id=int(r["statement_line_id"].split("-")[1]), bank=r["bank_name"],
                                 account=r["account_no"], at=r["booking_date"] + " 00:00:00",
                                 amount=int(r["amount_vnd"]), content=r["description"], ref=r["bank_ref"],
                                 balance=int(r["balance_after_vnd"]), counterparty=r["counterparty"])
        sepay.verify(raw, headers, keys.sepay, sim.clock())
        got = sepay.parse(raw)
        return _merge("bank_statement", r, got | dict(merchant_id=owner[got["account_no"]]))

    def payment(r: dict) -> dict:
        if r["provider_code"] != "VNPAY":
            return r
        params = sim.vnpay(merchant_id=r["merchant_id"], payment_id=r["payment_id"],
                           txn_no=int(r["provider_txn_id"].split("-")[1]), amount=int(r["amount_vnd"]),
                           status=r["status"], info=r["description"], paid_at=r["completed_at"])
        vnpay.verify(params, keys.vnpay)
        return _merge("payments", r, vnpay.parse(params))

    def shipment(r: dict) -> dict:
        if r["carrier"] != "GHN":
            return r
        base = dict(merchant_id=r["merchant_id"], tracking_no=r["tracking_no"], order_id=r["order_id"],
                    cod=int(r["cod_amount_vnd"]), fee=int(r["carrier_fee_vnd"]))
        calls = [sim.ghn(**base, type="switch_status", status=s, at=r[f"{s}_at"])
                 for s in ("picked", "delivered") if r[f"{s}_at"]]
        if r["remitted_at"]:
            calls.append(sim.ghn(**base, type="cod", status="delivered", at=r["remitted_at"],
                                 transferred_at=r["remitted_at"]))
        events = []
        for headers, raw in calls:
            ghn.verify(headers, keys.ghn)
            events.append(ghn.parse(raw))
        return _merge("cod_shipments", r, ghn.fold(events))

    def in_escrow(r: dict) -> bool:
        return r["provider_code"] == "SHOPEE" and bool(r["channel_order_ref"]) and r["line_type"] in ESCROW_LINES

    def escrow_lines(rows: list[dict]) -> list[dict]:
        orders: dict[tuple[int, str], dict[str, int]] = defaultdict(dict)
        for r in filter(in_escrow, rows):
            orders[shop_number(r["merchant_id"]), r["channel_order_ref"]][r["line_type"]] = int(r["amount_vnd"])
        for (shop, sn), lines in orders.items():
            sim.add_escrow(shop, sn, lines)
        client = sim.shopee_client()
        got = {k: shopee.parse(client.escrow_detail(k[0], sim.shop_token(k[0]), k[1])) for k in orders}
        return [_merge("settlement_lines", r,
                       dict(amount_vnd=got[shop_number(r["merchant_id"]), r["channel_order_ref"]][r["line_type"]]))
                if in_escrow(r) else r for r in rows]

    return src | dict(bank_statement=[bank(r) for r in src["bank_statement"]],
                      payments=[payment(r) for r in src["payments"]],
                      cod_shipments=[shipment(r) for r in src["cod_shipments"]],
                      settlement_lines=escrow_lines(src["settlement_lines"]))
