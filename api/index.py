"""Điểm vào Vercel (Python runtime): dùng lại FastAPI app trong backend/, không sửa gì logic.

Hệ thống file trên Vercel chỉ ghi được /tmp, nên SQLite và vault nằm ở /tmp/fms (mất khi instance khởi động lại).
Dữ liệu: data/fixture tự dựng theo đề, có đủ bốn ca. Dataset của BTC không được đưa lên.
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
os.environ.setdefault("VAR_DIR", "/tmp/fms")
os.environ.setdefault("DATA_SOURCE", "csv")

from app.api.main import app  # noqa: E402,F401
