"""Số học hợp đồng theo Phụ lục A. Mọi số tiền là VND nguyên."""
from __future__ import annotations

from dataclasses import dataclass, asdict


def bps(amount: int, rate_bps: int) -> int:
    """Phí làm tròn tới VND gần nhất: (amount × bps + 5000) // 10000."""
    return (amount * rate_bps + 5000) // 10000


@dataclass(frozen=True)
class NetBreakdown:
    seller_basis: int
    platform_subsidy: int
    shipping_customer: int
    customer_paid: int
    processing_fee: int
    commission: int
    withholding: int
    shipping_merchant: int
    contractual_net: int

    def as_dict(self) -> dict:
        return asdict(self)


def contractual_net(
    *,
    gmv: int,
    discount_merchant: int,
    platform_subsidy: int,
    shipping_customer: int,
    shipping_merchant: int,
    percent_bps: int,
    fixed_fee: int,
    commission_bps: int,
    withholding_bps: int,
    payment_fee_bps: int = 0,
) -> NetBreakdown:
    """payment_fee_bps: phí thanh toán của sàn, cộng vào percent_bps và cùng áp trên số tiền khách đã trả
    (Phụ lục A). Hai mức cộng lại rồi làm tròn một lần, vì Phụ lục A định nghĩa một khoản "phí xử lý"."""
    seller_basis = gmv - discount_merchant
    # Số tiền khách đã trả (customer payable) = seller basis − trợ giá sàn + ship khách trả
    customer_paid = seller_basis - platform_subsidy + shipping_customer
    processing_fee = bps(customer_paid, percent_bps + payment_fee_bps) + fixed_fee
    commission = bps(seller_basis, commission_bps)
    withholding = bps(seller_basis, withholding_bps)
    net = (
        seller_basis
        + platform_subsidy
        + shipping_customer
        - processing_fee
        - commission
        - withholding
        - shipping_merchant
    )
    return NetBreakdown(
        seller_basis=seller_basis,
        platform_subsidy=platform_subsidy,
        shipping_customer=shipping_customer,
        customer_paid=customer_paid,
        processing_fee=processing_fee,
        commission=commission,
        withholding=withholding,
        shipping_merchant=shipping_merchant,
        contractual_net=net,
    )
