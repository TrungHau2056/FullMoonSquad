"""Điểm vào Vercel (Python runtime): dùng lại FastAPI app trong backend/, không sửa gì logic.

Hệ thống file trên Vercel chỉ ghi được /tmp, nên SQLite và vault nằm ở /tmp/fms (mất khi instance khởi động lại).
Dữ liệu: dataset 2.400 đơn của BTC (đi kèm gói server, không tải được từ web).
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
os.environ.setdefault("VAR_DIR", "/tmp/fms")
# Dataset của BTC đi kèm gói server (không phục vụ dạng file); PII được token hóa khi nạp. Không có thì dùng fixture.
DATASET = ROOT / "dataset" / "ai-merchant-revenue-assurance"
if DATASET.exists():
    os.environ.setdefault("DATA_SOURCE", "official")
    os.environ.setdefault("DATA_DIR", str(DATASET))
elif os.environ.get("VERCEL"):
    raise RuntimeError("Gói deploy thiếu dataset của BTC")  # báo lỗi, không âm thầm chạy trên dữ liệu mẫu
else:
    os.environ.setdefault("DATA_SOURCE", "csv")

from app.api.main import app  # noqa: E402,F401
