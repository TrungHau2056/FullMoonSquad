"""Adapter nguồn dữ liệu (port DataSource).

- CsvDataSource (DATA_SOURCE=csv): bộ CSV theo mô hình nội bộ (fixture data/fixture/).
- OfficialDataSource (DATA_SOURCE=official): gói dữ liệu của BTC, chuyển sang mô hình nội bộ ở adapters/official.py.
- PartnerSimDataSource (DATA_SOURCE=partner-sim): như trên nhưng đi qua API đối tác mô phỏng.
Kết nối thật chỉ bật khi có thỏa thuận chia sẻ dữ liệu + consent của merchant.
"""
from __future__ import annotations

from pathlib import Path

from ..ingest.loader import ingest
from ..partners.simulator import via_partner_apis
from .official import OfficialDataSource


class CsvDataSource:
    name = "csv"

    def __init__(self, data_dir: Path):
        self.data_dir = Path(data_dir)

    def ingest(self) -> dict[str, int]:
        return ingest(self.data_dir)


class PartnerSimDataSource(OfficialDataSource):
    """Cùng dữ liệu BTC, nhưng phần SePay, VNPAY, GHN và Shopee đi qua đúng định dạng API của đối tác (app/partners)."""

    name = "partner-sim"
    transform = staticmethod(via_partner_apis)


SOURCES = {"csv": CsvDataSource, "official": OfficialDataSource, "partner-sim": PartnerSimDataSource}
