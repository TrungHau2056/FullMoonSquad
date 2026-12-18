"""Recommend (cấp merchant): đề xuất kênh KEEP / CHANGE / ADD / DROP + phương án VPBank gần nhất (đề 6.3).

Quy tắc tất định. Phí và SLA của VPBank KHÔNG có trong gói dữ liệu: luôn ghi là giả định,
không bao giờ dùng lại phí sandbox cho VPBank. VPBank đứng đầu cũng cần bằng chứng như mọi lựa chọn khác.
"""
from __future__ import annotations

VPBANK_SOURCES = {
    "MerchantQR": "https://www.vpbank.com.vn/doanh-nghiep-vua-va-nho/giai-phap-thanh-toan/qrpayment",
    "EcomPay": "https://www.vpbank.com.vn/doanh-nghiep-vua-va-nho/giai-phap-thanh-toan/simplify",
    "SmartPOS": "https://www.vpbank.com.vn/tin-tuc/thong-cao-bao-chi/2025/vpbank-va-mobifone-ky-ket-hop-tac-chien-luoc-tich-hop-toan-dien",
}
VPBANK_CHECKED = "2026-12-12"
VPBANK_FEE_NOTE = "Phí và SLA VPBank: giả định, chưa có nguồn chính thức (RQ-03)"

# (channel, method) → sản phẩm VPBank gần nhất
NEAREST = {
    ("POS", "CARD"): "SmartPOS", ("POS", "VIETQR"): "MerchantQR", ("POS", "TRANSFER"): "MerchantQR",
    ("WEB", "CARD"): "EcomPay", ("WEB", "COD"): "MerchantQR",
}
EXPOSURE_CHANGE_RATIO = 0.25  # exposure quá hạn > 25% GMV kênh thì cân nhắc đổi (giả định [A])
# Chỉ đề xuất CHANGE khi kênh đủ mẫu (giả định [A]); ít đơn hơn thì KEEP + theo dõi, vì vài đơn quá hạn
# là việc đòi tiền (claim) chứ chưa đủ bằng chứng để đổi kênh.
MIN_ORDERS_FOR_CHANGE = 30


def recommend(merchant: dict, channels: list[dict]) -> dict:
    items = []
    adds = []
    codes = {c for ch in channels for c in ch["codes"]}
    for ch in channels:
        ratio = (ch["overdue_exposure_vnd"] / ch["gmv_vnd"]) if ch["gmv_vnd"] else 0
        if ratio > EXPOSURE_CHANGE_RATIO and ch["orders"] >= MIN_ORDERS_FOR_CHANGE:
            decision, why = "CHANGE", f"Exposure quá hạn {ratio:.0%} GMV kênh, vượt ngưỡng {EXPOSURE_CHANGE_RATIO:.0%} [A]"
        elif ratio > EXPOSURE_CHANGE_RATIO:
            decision, why = "KEEP", (f"Exposure quá hạn {ratio:.0%} GMV kênh nhưng chỉ có {ch['orders']} đơn "
                                     f"(< {MIN_ORDERS_FOR_CHANGE}, chưa đủ mẫu để đổi kênh [A]); xử lý bằng claim "
                                     f"và theo dõi ({', '.join(ch['codes'])})")
        elif ch["exceptions"]:
            decision, why = "KEEP", f"Giữ kênh, theo dõi {ch['exceptions']} ngoại lệ ({', '.join(ch['codes'])})"
        else:
            decision, why = "KEEP", "Đối soát khớp, có bằng chứng cấp đơn"
        nearest = NEAREST.get((ch["channel"], ch["method"]))
        items.append(dict(channel=ch["channel"], provider=ch["provider"], method=ch["method"], decision=decision,
                          rationale=why, metrics=ch, vpbank_nearest=nearest,
                          vpbank_conditions=_conditions(nearest) if nearest else None))
    if "COD_NOT_REMITTED" in codes or any(ch["method"] == "COD" for ch in channels):
        adds.append(dict(decision="ADD", option="QR động trả trước (opt-in) có mã đơn duy nhất cho đơn WEB",
                         rationale="Đo xem có giảm exposure COD không; tiền về kèm mã đơn nên tự đối soát",
                         vpbank_nearest="MerchantQR", vpbank_conditions=_conditions("MerchantQR")))
    if codes & {"DUPLICATE_CAPTURE", "CANCEL_NOT_REFUNDED"}:
        adds.append(dict(decision="ADD", option="Chặn thu trùng và theo dõi capture/refund trên cổng WEB",
                         rationale="Có tiền của khách đang nằm ở merchant (P0)",
                         vpbank_nearest="EcomPay", vpbank_conditions=_conditions("EcomPay")))
    if "TRANSFER_UNMATCHED" in codes:
        adds.append(dict(decision="ADD", option="VietQR động hoặc tài khoản ảo theo từng đơn",
                         rationale="Chuyển khoản không mang mã đơn phải ghép tay",
                         vpbank_nearest="MerchantQR", vpbank_conditions=_conditions("MerchantQR")))
    return dict(merchant_id=merchant["merchant_id"], trade_name=merchant["trade_name"], channels=items, additions=adds,
                vpbank_fee_note=VPBANK_FEE_NOTE, vpbank_sources=VPBANK_SOURCES, vpbank_checked=VPBANK_CHECKED,
                label="[A] đề xuất theo quy tắc của đội, cần pilot để kiểm chứng")


def _conditions(product: str) -> list[str]:
    return [
        f"{product} chỉ xếp trên lựa chọn hiện tại khi pilot chứng minh xuất được mã đơn duy nhất ở cấp giao dịch",
        "Công đối soát giảm đo được (giờ/tuần)",
        "Phí hiệu dụng và số ngày làm việc tới payout chấp nhận được so với kênh hiện tại",
        VPBANK_FEE_NOTE,
    ]
