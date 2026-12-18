"""Token hóa PII người mua ngay lúc nạp.

Giá trị gốc chỉ nằm trong vault.db. Module khác không import _vault_put/_vault_get;
chỉ ingest ghi vào, và không có API nào đọc ra giá trị gốc trong MVP.

GIẢ ĐỊNH: cột PII lấy theo tên cột fixture. Cần chốt lại theo docs/data-dictionary.md.
"""
from __future__ import annotations

import hashlib
import hmac
import re
import sqlite3

from .. import config

PII_COLUMNS: dict[str, tuple[str, ...]] = {
    "sales_orders": ("buyer_name", "buyer_phone", "buyer_address"),
}
# Cột chữ tự do: có thể chứa PII lẫn trong câu, phải quét.
FREE_TEXT_COLUMNS: dict[str, tuple[str, ...]] = {
    "ops_tickets": ("note",),
    "bank_statement": ("description",),
}
# Ranh giới loại cả chữ hex (a-f): chuỗi băm audit, token PII-xx-<hex>, cache key có thể chứa "0" + 9 chữ số
# liền nhau và bị nhận nhầm là số điện thoại (false positive làm chặn prompt / trượt validator ngẫu nhiên).
PHONE_RE = re.compile(r"(?<![0-9a-fA-F])(?<!PII-[A-Z][A-Z]-)(?:\+?84[ .-]?|0)(?:\d[ .-]?){8,9}\d(?![0-9a-fA-F])")
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")


def token_for(value: str, kind: str) -> str:
    digest = hmac.new(config.PII_TOKEN_KEY, f"{kind}:{value}".encode(), hashlib.sha256).hexdigest()[:10]
    return f"PII-{kind[:2].upper()}-{digest}"


def init_vault(path=None) -> sqlite3.Connection:
    conn = sqlite3.connect(path or config.VAULT_DB)
    conn.execute("CREATE TABLE IF NOT EXISTS vault (token TEXT PRIMARY KEY, kind TEXT, value TEXT)")
    return conn


def _vault_put(vault: sqlite3.Connection, token: str, kind: str, value: str) -> None:
    vault.execute("INSERT OR IGNORE INTO vault VALUES (?, ?, ?)", (token, kind, value))


class Tokenizer:
    def __init__(self, vault: sqlite3.Connection):
        self.vault = vault
        self.known: dict[str, str] = {}  # giá trị gốc → token, dùng để quét chữ tự do

    def tokenize(self, value: str, kind: str) -> str:
        if not value:
            return value
        tok = token_for(value, kind)
        _vault_put(self.vault, tok, kind, value)
        self.known[value] = tok
        return tok

    def scrub(self, text: str) -> str:
        if not text:
            return text
        for raw, tok in sorted(self.known.items(), key=lambda kv: -len(kv[0])):
            if len(raw) >= 4 and raw in text:
                text = text.replace(raw, tok)
        text = PHONE_RE.sub(lambda m: self.tokenize(m.group(0), "phone"), text)
        text = EMAIL_RE.sub(lambda m: self.tokenize(m.group(0), "email"), text)
        return text


def find_pii(text: str, path=None) -> list[str]:
    """Dò PII trong một đoạn chữ (prompt, output AI, log). Trả loại PII tìm thấy, không trả giá trị.

    Giá trị gốc không rời module này: validator và test chỉ nhận về tên loại.
    """
    if not text:
        return []
    found: list[str] = []
    if PHONE_RE.search(text):
        found.append("phone")
    if EMAIL_RE.search(text):
        found.append("email")
    conn = sqlite3.connect(path or config.VAULT_DB)
    try:
        for kind, value in conn.execute("SELECT kind, value FROM vault"):
            if value and len(value) >= 4 and value in text:
                found.append(kind)
    finally:
        conn.close()
    return sorted(set(found))


def redact(text: str, path=None) -> str:
    """Che PII trong chữ tự do người dùng nhập lúc chạy (bình luận duyệt, phạm vi consent) trước khi lưu/ghi audit.

    Giá trị đã biết trong vault → token sẵn có; số điện thoại/email mới → token HMAC (không ghi vào vault).
    """
    if not text:
        return text
    conn = sqlite3.connect(path or config.VAULT_DB)
    try:
        known = [(v, t) for t, v in conn.execute("SELECT token, value FROM vault") if v and len(v) >= 4]
    finally:
        conn.close()
    for raw, tok in sorted(known, key=lambda kv: -len(kv[0])):
        text = text.replace(raw, tok)
    text = PHONE_RE.sub(lambda m: token_for(m.group(0), "phone"), text)
    return EMAIL_RE.sub(lambda m: token_for(m.group(0), "email"), text)
