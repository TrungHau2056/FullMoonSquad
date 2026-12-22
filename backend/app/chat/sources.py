"""Dữ liệu chatbot được đọc. ĐÂY LÀ CHỖ DUY NHẤT quyết định việc đó.

Bật/tắt bằng biến môi trường CHAT_DATA, các mã cách nhau bằng dấu phẩy:
  CHAT_DATA=all                      mọi nhóm bên dưới (mặc định)
  CHAT_DATA=orders,documents         chỉ đơn hàng và chứng từ
  CHAT_DATA=off                      tắt chatbot

Nhóm bị tắt thì hàm tra cứu của nó không được đưa cho AI, nên AI không có đường nào đọc tới.
Thêm nhóm mới: thêm một dòng ở SOURCES, rồi viết hàm có @tool(source="<mã>") trong tools.py.
Không nhóm nào có tên, số điện thoại, địa chỉ, số tài khoản hay ghi chú tự do của người mua.
"""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass

from .. import telemetry


@dataclass(frozen=True)
class Source:
    key: str
    label: str
    includes: str
    second_approver: bool = True  # người duyệt thứ hai có được hỏi không (họ chỉ xem các ca cần hai người duyệt)


SOURCES: dict[str, Source] = {s.key: s for s in (
    Source("orders", "Đơn hàng", "Trạng thái, số tiền phải về, đã về, còn thiếu, hạn trả, nguyên nhân"),
    Source("documents", "Chứng từ", "Mã, ngày và số tiền của thanh toán, vận đơn, tiền đối tác trả, sao kê, bút toán"),
    Source("actions", "Việc xử lý", "Đề xuất đã lập, đang chờ ai duyệt, kết quả"),
    Source("summary", "Tổng quan shop", "Số đơn, tỷ lệ khớp, tổng tiền đang về và còn thiếu", second_approver=False),
    Source("channels", "Kênh bán", "Doanh thu, phí, thời gian tiền về theo kênh và đối tác, đề xuất kênh và phương án VPBank", second_approver=False),
    Source("fees", "Biểu phí", "Phí và số ngày trả tiền theo hợp đồng từng đối tác", second_approver=False),
)}


def enabled(role: str | None = None) -> list[Source]:
    raw = os.environ.get("CHAT_DATA", "all").strip().lower()
    if raw in ("", "off", "none"):
        return []
    keys = list(SOURCES) if raw == "all" else [k.strip() for k in raw.split(",") if k.strip()]
    unknown = [k for k in keys if k not in SOURCES]
    if unknown:  # gõ sai thì đọc ít đi, không bao giờ đọc nhiều hơn ý người cấu hình
        telemetry.log("chat_config_unknown_source", logging.WARNING, keys=unknown)
    picked = [SOURCES[k] for k in SOURCES if k in keys]
    return [s for s in picked if s.second_approver] if role == "approver2" else picked
