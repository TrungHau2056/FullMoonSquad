"""Ports (Hexagonal / Ports & Adapters).

Lõi nghiệp vụ (rules, approvals, validator) chỉ biết các interface này.
Adapter cụ thể được chọn ở container.py theo cấu hình, nên thay nguồn dữ liệu, nhà cung cấp LLM
hay đối tác bên ngoài không phải sửa lõi.

  Driving side (gọi vào lõi):  REST API (api/), CLI, job chạy theo lịch
  Driven side (lõi gọi ra):     DataSource, LLMProvider, PartnerGateway, AuditSink
"""
from __future__ import annotations

from pathlib import Path
from typing import Protocol, runtime_checkable


@runtime_checkable
class DataSource(Protocol):
    """Nguồn dữ liệu merchant. MVP: CSV của đề. Sau: API sàn, cổng, KiotViet/Sapo, feed settlement VPBank."""

    name: str

    def ingest(self) -> dict[str, int]:
        """Nạp, chuẩn hóa, token hóa PII vào kho. Trả số dòng mỗi bảng."""
        ...


@runtime_checkable
class LLMProvider(Protocol):
    """Nhà cung cấp mô hình. Chỉ AI gateway được giữ đối tượng này."""

    name: str
    model: str

    def complete(self, *, agent: str, system: str, payload: dict, temperature: float) -> str:
        """Nhận prompt đã lọc, trả text (JSON) thô. Không có tool, không gọi ra ngoài."""
        ...


@runtime_checkable
class PartnerGateway(Protocol):
    """Bên ngoài nhận hồ sơ đã duyệt: hãng vận chuyển, cổng thanh toán, sàn, hệ thống kế toán."""

    def submit(self, *, partner: str, kind: str, payload: dict) -> dict:
        ...


@runtime_checkable
class AuditSink(Protocol):
    def append(self, event_type: str, actor: str, merchant_id: str | None, subject_id: str | None,
               payload: dict) -> dict:
        ...


class SourceFactory(Protocol):
    def __call__(self, data_dir: Path) -> DataSource: ...
