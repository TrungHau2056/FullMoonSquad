from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _load_dotenv(path: Path) -> None:
    """Nạp file .env (KEY=VALUE mỗi dòng) vào biến môi trường, không ghi đè biến đã đặt sẵn."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_dotenv(ROOT / ".env")
DATA_DIR = Path(os.environ.get("DATA_DIR", ROOT / "data" / "fixture"))
ANALYSIS_DIR = ROOT / "data" / "analysis"
VAR_DIR = Path(os.environ.get("VAR_DIR", ROOT / "var"))
STORE_DB = VAR_DIR / "store.db"
VAULT_DB = VAR_DIR / "vault.db"

# Postgres (Supabase) giữ phần trạng thái: đề xuất, lượt duyệt, consent, hỏi đáp, nhật ký. Để trống thì nằm chung SQLite.
DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()

RULE_VERSION = "rules-2026.12.22"  # tách phí tranh chấp thẻ và ghi sổ khoản bị trừ
# DEMO_MODE bật các nút mô phỏng lỗi (AI trả số sai, sửa audit log) để quay video.
DEMO_MODE = os.environ.get("DEMO_MODE", "1") == "1"
# PARTNER_SIM bật webhook đối tác và phần đóng vai đối tác. Mặc định tắt; trên Vercel luôn tắt.
MULTI_SERVER = bool(os.environ.get("VERCEL"))  # Vercel chạy nhiều máy chủ, mỗi máy một ổ đĩa tạm riêng
PARTNER_SIM = os.environ.get("PARTNER_SIM") == "1" and not os.environ.get("VERCEL")
# Khóa token hóa PII. Production: lấy từ kho bí mật, không để trong code.
PII_TOKEN_KEY = os.environ.get("PII_TOKEN_KEY", "dev-only-not-a-secret").encode()

# Demo cả cửa hàng bán tại quầy và trực tuyến. Tôn trọng cấu hình phạm vi của từng bản triển khai.
ONLINE_ONLY = os.environ.get("ONLINE_ONLY", "0" if DEMO_MODE else "1") == "1"


# ORD-00219 là đơn tại quầy nhưng là một trong bốn tình huống của đề nên vẫn hiện.
CASE_ORDERS = frozenset({"ORD-00219"})


def in_scope(order: dict) -> bool:
    return not ONLINE_ONLY or order["order_id"] in CASE_ORDERS or (order["channel"] != "POS" and order["method"] != "CASH")


TWO_APPROVER_THRESHOLD_VND = 1_000_000

# Tổng thời gian cho AI trong một lần soạn tin, tính cả lần viết lại. Quá thì dừng: người dùng đã có sẵn tin mẫu.
AI_DRAFT_BUDGET_S = float(os.environ.get("AI_DRAFT_BUDGET_S", "30"))
# Riêng ca chứng từ mâu thuẫn: thời gian cho Investigator trước khi soạn. Hai số cộng lại phải dưới maxDuration (120 giây) của Vercel.
AI_INVESTIGATE_BUDGET_S = float(os.environ.get("AI_INVESTIGATE_BUDGET_S", "45"))
