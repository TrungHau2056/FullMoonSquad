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

# Tên đối tác hiển thị cho người dùng
PROVIDER_NAMES = {"JNT": "J&T", "GHN": "GHN", "GHTK": "GHTK", "MOMO": "MoMo", "ZALOPAY": "ZaloPay", "VNPAY": "VNPAY",
                  "ONEPAY": "OnePay", "VIETQR": "VietQR", "SHOPEE": "Shopee", "TIKTOK": "TikTok Shop", "CASH": "Tiền mặt",
                  "BANK_TRANSFER": "Chuyển khoản",
                  "LAZADA": "Lazada", "GRABFOOD": "GrabFood", "SHOPEEFOOD": "ShopeeFood"}



def nearest_vpbank(channel: str, method: str) -> str | None:
    """Sản phẩm VPBank gần nhất, theo bảng của BTC (docs/vpbank-merchant-services-snapshot.md).

    Đề 6.3: giữ một dịch vụ thu tiền không phải của VPBank thì cũng phải nêu phương án VPBank gần nhất.
    Ví và cổng QR tại quầy không có dòng riêng trong bảng: chọn MerchantQR vì cũng là quét mã [A].
    Sàn (ESCROW) và tiền mặt: không có dịch vụ thay thế được.
    """
    if method in ("ESCROW", "CASH"):
        return None
    if method in ("VIETQR", "TRANSFER", "COD"):
        return "MerchantQR"
    if channel == "POS":
        return "SmartPOS" if method == "CARD" else "MerchantQR"
    return "EcomPay"  # WEB: thẻ, ví, cổng QR


EXPOSURE_CHANGE_RATIO = 0.25  # exposure quá hạn > 25% GMV kênh thì cân nhắc đổi (giả định [A])
# Chỉ đề xuất CHANGE khi kênh đủ mẫu (giả định [A]); ít đơn hơn thì KEEP + theo dõi, vì vài đơn quá hạn
# là việc đòi tiền (claim) chứ chưa đủ bằng chứng để đổi kênh.
MIN_ORDERS_FOR_CHANGE = 30


def recommend(merchant: dict, channels: list[dict]) -> dict:
    items = []
    adds = []
    codes = {c for ch in channels for c in ch["codes"]}
    for ch in channels:
        ratio = _ratio(ch)
        if ratio > EXPOSURE_CHANGE_RATIO and ch["orders"] >= MIN_ORDERS_FOR_CHANGE:
            decision, why = "CHANGE", f"Tiền quá hạn bằng {ratio:.0%} doanh thu của kênh, vượt ngưỡng {EXPOSURE_CHANGE_RATIO:.0%}"
        elif ratio > EXPOSURE_CHANGE_RATIO:
            decision, why = "KEEP", (f"Tiền quá hạn bằng {ratio:.0%} doanh thu của kênh nhưng chỉ có {ch['orders']} đơn "
                                     f"(dưới {MIN_ORDERS_FOR_CHANGE}, chưa đủ cơ sở để đổi); liên hệ đối tác về khoản này trước "
                                     "và theo dõi thêm")
        elif ch["exceptions"]:
            decision, why = "KEEP", f"Giữ kênh, xử lý {ch['exceptions']} đơn có vấn đề"
        else:
            decision, why = "KEEP", "Không có đơn cần xử lý"
        nearest = nearest_vpbank(ch["channel"], ch["method"])
        items.append(dict(channel=ch["channel"], provider=ch["provider"], method=ch["method"], decision=decision,
                          rationale=why, metrics=ch, vpbank_nearest=nearest,
                          vpbank_conditions=_conditions(nearest) if nearest else None))
    if "COD_NOT_REMITTED" in codes or any(ch["method"] == "COD" for ch in channels):
        adds.append(dict(decision="ADD", option="QR động trả trước (opt-in) có mã đơn duy nhất cho đơn WEB",
                         rationale="Đo xem có giảm tiền COD bị treo không; tiền về kèm mã đơn nên tự đối soát",
                         vpbank_nearest="MerchantQR", vpbank_conditions=_conditions("MerchantQR")))
    if codes & {"DUPLICATE_CAPTURE", "CANCEL_NOT_REFUNDED"}:
        adds.append(dict(decision="ADD", option="Chặn thu trùng và theo dõi hoàn tiền trên cổng web",
                         rationale="Shop đang giữ tiền phải trả lại khách",
                         vpbank_nearest="EcomPay", vpbank_conditions=_conditions("EcomPay")))
    if "TRANSFER_UNMATCHED" in codes:
        adds.append(dict(decision="ADD", option="VietQR động hoặc tài khoản ảo theo từng đơn",
                         rationale="Chuyển khoản không mang mã đơn phải ghép tay",
                         vpbank_nearest="MerchantQR", vpbank_conditions=_conditions("MerchantQR")))
    return dict(merchant_id=merchant["merchant_id"], trade_name=merchant["trade_name"], channels=items, additions=adds,
                advice=[_advice(code, [i for i in items if i["channel"] == code]) for code in dict.fromkeys(i["channel"] for i in items)],
                vpbank_fee_note=VPBANK_FEE_NOTE, vpbank_sources=VPBANK_SOURCES, vpbank_checked=VPBANK_CHECKED,
                label="[A] đề xuất theo quy tắc của đội, cần pilot để kiểm chứng")


def _conditions(product: str) -> list[str]:
    return [
        f"{product} chỉ xếp trên lựa chọn hiện tại khi pilot chứng minh xuất được mã đơn duy nhất ở cấp giao dịch",
        "Công đối soát giảm đo được (giờ/tuần)",
        "Phí hiệu dụng và số ngày làm việc tới payout chấp nhận được so với kênh hiện tại",
        VPBANK_FEE_NOTE,
    ]


PILOT = {
    "MerchantQR": "Phù hợp nếu mỗi đơn có mã QR riêng và tổng phí không cao hơn cách đang dùng.",
    "EcomPay": "Cần chạy thử để so sánh phí, thời gian tiền về, tra soát và hoàn tiền trước khi đổi.",
    "SmartPOS": "Chỉ đổi nếu phí thấp hơn và báo cáo có đủ mã đơn.",
}


def _advice(channel: str, items: list[dict]) -> dict:
    """Lời khuyên cho người dùng của một kênh bán, gộp từ quyết định của từng đối tác trong kênh (items)."""
    name = lambda i: PROVIDER_NAMES.get(i["provider"], i["provider"])  # noqa: E731
    codes = {c for i in items for c in i["metrics"]["codes"]}
    change = [i for i in items if i["decision"] == "CHANGE"]
    high = sorted((i for i in items if _ratio(i["metrics"]) > EXPOSURE_CHANGE_RATIO), key=lambda i: -_ratio(i["metrics"]))
    market = all(i["method"] == "ESCROW" for i in items)
    overdue = sum(i["metrics"]["overdue_exposure_vnd"] for i in items)

    why, tips, product = [], [], None
    if "CANCEL_NOT_REFUNDED" in codes:  # tiền của khách nói trước
        why.append("Có đơn đã hủy nhưng chưa hoàn tiền khách, cần hoàn trước.")
    if high:
        why.append("Tiền quá hạn bằng " + _join([f"{_ratio(i['metrics']):.0%} doanh thu qua {name(i)} ({i['metrics']['orders']} đơn)"
                                                for i in high]) + ".")
        if not market and len(high) > len(change):
            few = [name(i) for i in high if i not in change]
            who = _join(few) if change else "Mỗi bên" if len(few) > 1 else "Đối tác này"
            why.append(f"{who} có dưới {MIN_ORDERS_FOR_CHANGE} đơn nên chưa đủ cơ sở để đổi, hãy liên hệ về khoản này trước.")
    elif overdue:
        why.append("Có tiền quá hạn nhưng còn ít so với doanh thu, nên liên hệ đối tác trước và chưa cần đổi.")
    if market:
        if not codes:
            why.append("Không có đơn cần xử lý.")
        elif not overdue and "CANCEL_NOT_REFUNDED" not in codes:
            why.append("Có đơn cần xử lý nhưng không có tiền quá hạn.")
        why.append("Sàn tự thanh toán theo lịch, không đổi được cổng.")
    else:
        if "DUPLICATE_CAPTURE" in codes:
            tips.append("chặn thanh toán trùng")
            why.append("Có khách bị trừ tiền hai lần, cần hoàn lại.")
            product = "EcomPay" if channel == "WEB" else "SmartPOS"
        if any(i["method"] == "COD" for i in items):
            tips.append("thử thêm QR trả trước")
            why.append("Nên thử QR trả trước với một nhóm khách để xem có giảm tiền COD bị treo không.")
            product = product or "MerchantQR"
        elif "TRANSFER_UNMATCHED" in codes:
            tips.append("dùng mã QR riêng cho từng đơn")
            why.append("Có tiền chuyển khoản không ghi mã đơn nên phải ghép tay.")
            product = product or "MerchantQR"
        if not why:
            why.append("Có đơn cần xử lý nhưng không có tiền quá hạn, nên không cần đổi." if codes else "Không có đơn cần xử lý.")
        product = product or next((p for p in ("EcomPay", "SmartPOS", "MerchantQR")
                                   if any(i["vpbank_nearest"] == p for i in items)), None)
    head = f"Xem xét thay {_join([name(i) for i in change])}" if change and not market else "Giữ cách thu tiền hiện tại" if tips else "Giữ nguyên"
    return dict(channel=channel, decision="CHANGE" if change and not market else "ADD" if tips else "KEEP",
                headline=", ".join([head, _join(tips)]) if tips else head, reason=" ".join(why),
                vpbank_product=product, vpbank_condition=PILOT[product] + _other_vpbank(product, items) if product else None)


def _other_vpbank(product: str, items: list[dict]) -> str:
    """Các đối tác còn lại trong kênh ứng với dịch vụ VPBank khác (đề 6.3: mỗi cách thu giữ lại đều có phương án)."""
    rest: dict[str, list[str]] = {}
    for i in items:
        if i["vpbank_nearest"] not in (None, product):
            rest.setdefault(i["vpbank_nearest"], []).append(PROVIDER_NAMES.get(i["provider"], i["provider"]))
    return "".join(f" Riêng phần thu qua {_join(list(dict.fromkeys(v)))}, dịch vụ gần nhất là {k}." for k, v in rest.items())


def _ratio(m: dict) -> float:
    return m["overdue_exposure_vnd"] / m["gmv_vnd"] if m["gmv_vnd"] else 0


def _join(xs: list[str]) -> str:
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " và " + xs[-1] if xs else ""
