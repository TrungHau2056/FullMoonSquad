"""Adapter nguồn dữ liệu (port DataSource).

- CsvDataSource (DATA_SOURCE=csv): bộ CSV theo mô hình nội bộ (fixture data/fixture/).
- OfficialDataSource (DATA_SOURCE=official): gói dữ liệu của BTC, chuyển sang mô hình nội bộ ở adapters/official.py.
Sau này: thêm ApiDataSource cho sàn/cổng/KiotViet/Sapo, chỉ nạp khi có thỏa thuận chia sẻ dữ liệu + consent.
"""
from __future__ import annotations

from pathlib import Path

from ..ingest.loader import ingest
from .official import OfficialDataSource


class CsvDataSource:
    name = "csv"

    def __init__(self, data_dir: Path):
        self.data_dir = Path(data_dir)

    def ingest(self) -> dict[str, int]:
        return ingest(self.data_dir)


SOURCES = {"csv": CsvDataSource, "official": OfficialDataSource}
