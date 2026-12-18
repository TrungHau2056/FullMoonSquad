"""Adapter nguồn dữ liệu (port DataSource).

MVP: CsvDataSource đọc bộ CSV (fixture hoặc dataset của đề sau khi map tên cột).
Sau này: thêm ApiDataSource cho sàn/cổng/KiotViet/Sapo, chỉ nạp khi có thỏa thuận chia sẻ dữ liệu + consent.
"""
from __future__ import annotations

from pathlib import Path

from ..ingest.loader import ingest


class CsvDataSource:
    name = "csv"

    def __init__(self, data_dir: Path):
        self.data_dir = Path(data_dir)

    def ingest(self) -> dict[str, int]:
        return ingest(self.data_dir)


SOURCES = {"csv": CsvDataSource}
