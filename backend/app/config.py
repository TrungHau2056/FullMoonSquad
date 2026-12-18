from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.environ.get("DATA_DIR", ROOT / "data" / "fixture"))
ANALYSIS_DIR = ROOT / "data" / "analysis"
VAR_DIR = Path(os.environ.get("VAR_DIR", ROOT / "var"))
STORE_DB = VAR_DIR / "store.db"
VAULT_DB = VAR_DIR / "vault.db"

RULE_VERSION = "rules-2026.12.13"
# DEMO_MODE bật các nút mô phỏng lỗi (AI trả số sai, sửa audit log) để quay video.
DEMO_MODE = os.environ.get("DEMO_MODE", "1") == "1"
# Khóa token hóa PII. Production: lấy từ kho bí mật, không để trong code.
PII_TOKEN_KEY = os.environ.get("PII_TOKEN_KEY", "dev-only-not-a-secret").encode()

TWO_APPROVER_THRESHOLD_VND = 1_000_000
