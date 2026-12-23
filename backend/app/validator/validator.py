"""Validator: chặn output sai hoặc có hại của AI trước khi tới tay người dùng.

1. Đúng schema.
2. Mọi số tiền (khai báo + xuất hiện trong chữ) có trong tập số rule engine và chứng từ đã cho.
3. Mọi ngày (khai báo + trong chữ) có trong tập ngày của finding.
4. Mã nguyên nhân thuộc root_causes.csv.
5. Mọi record ID có thật và thuộc đúng merchant của phiên.
6. Không lọt PII; không có câu khẳng định đã thực hiện hành động.
7. Văn bản có thể ra ngoài không chứa mã nội bộ.
8. Số tiền và lời khuyên dùng đúng việc (meaning.py), khi ctx có kết luận của đơn.

Trả kết quả từng kiểm tra để hiện lên UI và ghi audit.
"""
from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date

from pydantic import ValidationError

from ..agents.specs import AgentSpec
from ..ingest.pii import find_pii
from ..rules.channels import PROVIDER_NAMES
from .meaning import OrderMeaning, meaning_errors

# Số tiền: phân cách nghìn bằng "." hoặc "," (418.460 / 418,460) hoặc viết liền; đơn vị ₫, đ, đồng, VND, VNĐ.
AMOUNT_RE = re.compile(r"(?<![\d.,])(\d{1,3}(?:[.,]\d{3})+|\d{4,})\s?(?:₫|đồng\b|đ\b|vn[dđ]\b)", re.IGNORECASE)
# Ngày: dd/mm/yyyy, d/m/yyyy, dd-mm-yyyy, ISO yyyy-mm-dd; "ngày dd/mm" không có năm thì hiểu là năm 2026.
DATE_RE = re.compile(r"(?<![\d/-])(\d{1,2})[/-](\d{1,2})[/-](\d{4})(?![\d/-])")
ISO_DATE_RE = re.compile(r"(?<![\d-])(\d{4})-(\d{2})-(\d{2})(?![\d-])")
SHORT_DATE_RE = re.compile(r"\bngày\s+(\d{1,2})/(\d{1,2})(?![/\d])", re.IGNORECASE)
DEFAULT_YEAR = 2026
CODE_RE = re.compile(r"\b[A-Z]{2,}(?:_[A-Z0-9]{2,})+\b")
# Câu khẳng định đã thực hiện. Bắt cả dạng bị động ("đã được hoàn") và các động từ thực thi tài chính.
EXECUTED_RE = re.compile(
    r"\bđã\s+(?:được\s+)?(?:hoàn|refund|gửi|nộp|ghi\s+sổ|ghi\s+nhận\s+bút\s+toán|hạch\s+toán|sửa\s+sổ|"
    r"điều\s+chỉnh\s+sổ|đảo\s+(?:bút\s+toán|giao\s+dịch)|chuyển\s+(?:tiền\s+|khoản\s+)?(?:hoàn|trả\s+khách|cho\s+khách)|"
    r"chuyển\s+tiền|chuyển\s+khoản|thực\s+hiện|xử\s+lý\s+xong|duyệt|phê\s+duyệt|đóng\s+(?:ca|hồ\s+sơ)|"
    r"write[- ]?off|xóa\s+nợ|void|hủy\s+giao\s+dịch)",
    re.IGNORECASE)
# Ngữ cảnh làm câu KHÔNG phải khẳng định: điều kiện ("sau khi đã duyệt", "nếu đã gửi") trong cùng mệnh đề.
CONDITIONAL_RE = re.compile(r"\b(?:khi|nếu|sau\s+khi|trước\s+khi|chỉ\s+khi|một\s+khi|cho\s+tới\s+khi|cho\s+đến\s+khi)\s*$",
                            re.IGNORECASE)
# Bên thứ ba / khách là chủ ngữ của các động từ họ làm thật (gửi khiếu nại, chuyển khoản, thực hiện thanh toán).
THIRD_PARTY_RE = re.compile(r"\b(?:khách(?:\s+hàng)?|người\s+mua|hãng|nhà\s+vận\s+chuyển|carrier|provider|cổng|sàn|"
                            r"ngân\s+hàng|(?-i:[A-Z]{3,}))\b", re.IGNORECASE)
# "Nếu J&T đã chuyển tiền", "quý hãng đã nộp hay chưa": hỏi về việc của đối tác, không phải khẳng định.
PARTNER_SUBJECT_RE = re.compile(r"\bquý\s+(?:công\s+ty|đối\s+tác|đơn\s+vị|hãng|sàn|ngân\s+hàng)\b|\bđối\s+tác\b|" + "|".join(
    rf"\b{re.escape(n)}\b" for k, n in PROVIDER_NAMES.items() if k not in ("CASH", "BANK_TRANSFER")), re.IGNORECASE)
ASKING_RE = re.compile(r"\b(?:nếu|trường\s+hợp)\b", re.IGNORECASE)
WHETHER_AFTER_RE = re.compile(r"^[^.,;:!?\n]*\bhay\s+chưa\b", re.IGNORECASE)
THIRD_PARTY_VERBS = re.compile(r"^(?:gửi|nộp|chuyển\s+(?:tiền|khoản)|thực\s+hiện)$", re.IGNORECASE)
CLAUSE_SPLIT_RE = re.compile(r"[.;:!?\n]|\bvà\b|\bnhưng\b|,")
# Record ID: không bắt phần ORD-... nằm bên trong ACT-ORD-.../FND-ORD-...
RECORD_RE = re.compile(r"(?<![A-Za-z0-9-])(?:ORD|PAY|TXN|STL|BNK|SHP|JNL|CTR|TCK|REF|FND|ACT)-[A-Z0-9]+(?:-[A-Z0-9]+)*\b")
# Mã nội bộ. Người trong shop không cần thấy mã đề xuất, mã ticket, tên trường hay mã viết hoa. Tin gửi ra ngoài chặt hơn:
# chỉ còn ORD, TXN, STL, CTR và mã vận đơn của hãng, là những mã người nhận đối chiếu được.
INTERNAL_ID_RE = re.compile(r"(?<![A-Za-z0-9-])(?:ACT|FND|TCK|MCH)-[A-Z0-9]+(?:-[A-Z0-9]+)*\b")
OUTGOING_ID_RE = re.compile(r"(?<![A-Za-z0-9-])(?:PAY|SHP|BNK|JNL|REF)-[A-Z0-9]+(?:-[A-Z0-9]+)*\b")
FIELD_NAME_RE = re.compile(r"\b[a-z]+(?:_[a-z0-9]+)+\b")  # payment_ops, open_exposure_vnd
OUTGOING_WORDS_RE = re.compile(r"\b(?:người\s+duyệt|chờ\s+duyệt|bản\s+nháp|rule\s+engine|AI\s+điều\s+tra)\b", re.IGNORECASE)
ZERO_WIDTH_RE = re.compile("[​‌‍⁠﻿­]")
# Mã trạng thái / loại hành động / tài khoản hợp lệ xuất hiện trong chữ nhưng không phải mã nguyên nhân
NON_CAUSE_TOKENS = {
    "NEEDS_REVIEW", "NEEDS_INVESTIGATION", "NOT_COLLECTED", "NO_CAPTURE", "DATA_MISSING",
    "REVIEWED", "CANCELLED", "COMPLETED_EXTERNALLY", "PARTLY_RECOVERED", "WRITE_OFF", "RECEIPT_ENTRY",
    "COLLECT_BALANCE", "CASH_SHORTAGE_REVIEW",
    "CUSTOMER_MONEY", "LEDGER_FIX", "LINK_CORRECTION", "CLAIM_CARRIER", "CLAIM_PROVIDER", "PROVIDER_REQUEST",
    "RM_VIEW", "FEE_EXPENSE", "CREDIT_TRANSFER", "CASH_DEPOSIT", "PENDING_DELIVERY", "OWNER_FUNDS",
    "UNLINKED_TRANSFER", "UNKNOWN_CREDIT",
    # Tên các khối đầu vào: model hay nhắc tới khi giải thích.
    "RULE_OUTPUT", "INVESTIGATION", "UNTRUSTED_DATA", "VALIDATION_FEEDBACK", "ROOT_CAUSE_CODES", "ACTION", "MERCHANT",
}


def normalize_text(t: str) -> str:
    """NFC + bỏ ký tự vô hình, để "đã" viết dạng tổ hợp hoặc chèn ký tự rỗng không lách được regex."""
    return ZERO_WIDTH_RE.sub("", unicodedata.normalize("NFC", t or ""))


def internal_codes(text: str, *, outgoing: bool) -> list[str]:
    """Mã và chữ chỉ dùng nội bộ có trong câu. `outgoing`: tin gửi đối tác hoặc khách."""
    t = normalize_text(text)
    rules = [INTERNAL_ID_RE, CODE_RE, FIELD_NAME_RE] + ([OUTGOING_ID_RE, OUTGOING_WORDS_RE] if outgoing else [])
    return list(dict.fromkeys(m.group(0) for r in rules for m in r.finditer(t)))


# Lời nhắn của Advisor trên trang đơn: ngắn và không có chữ lấy thẳng từ dữ liệu.
READER_LIMITS = {"summary": 300, "next_step": 160}
RAW_WORDS_RE = re.compile(r"\b(?:(?-i:SUCCESS|FAILED|COMPLETED|CAPTURED|PENDING|OMS)|settlement|capture|callback|payment|"
                          r"provider|ghi\s+(?:nợ|có)\s+(?-i:[A-Z]{2,}))\b", re.IGNORECASE)

COUNTER_RE = re.compile(r"\bmáy\s+bán\s+hàng\b|\bPOS\b|\btại\s+quầy\b", re.IGNORECASE)


def reader_errors(parsed: dict, *, online: bool = False) -> list[str]:
    """`online`: đơn không bán tại quầy, nên không có máy POS nào để xem."""
    out = []
    for k, limit in READER_LIMITS.items():
        t = normalize_text(parsed.get(k) or "")
        if len(t) > limit:
            out.append(f"{k} dài {len(t)} ký tự, tối đa {limit}")
        out += internal_codes(t, outgoing=True) + [m.group(0) for m in RAW_WORDS_RE.finditer(t)]
        if online:
            out += [f"đơn online, không có {m.group(0)}" for m in COUNTER_RE.finditer(t)]
    return list(dict.fromkeys(out))


def executed_claims(text: str) -> list[str]:
    out = []
    for m in EXECUTED_RE.finditer(text):
        before = text[:m.start()]
        clause = CLAUSE_SPLIT_RE.split(before)[-1]
        if CONDITIONAL_RE.search(clause):
            continue
        verb = re.sub(r"^đã\s+(?:được\s+)?", "", m.group(0), flags=re.IGNORECASE)
        if THIRD_PARTY_VERBS.match(verb) and "được" not in m.group(0).lower() and THIRD_PARTY_RE.search(clause) \
                and not re.search(r"\b(?:hệ\s+thống|chúng\s+tôi|shop|merchant|cửa\s+hàng|kế\s+toán|agent)\b", clause,
                                  re.IGNORECASE):
            continue
        if THIRD_PARTY_VERBS.match(verb) and PARTNER_SUBJECT_RE.search(clause) and \
                (ASKING_RE.search(clause) or WHETHER_AFTER_RE.match(text[m.end():])):
            continue
        out.append(m.group(0))
    return out


def dates_in(text: str) -> set[str]:
    out: set[str] = set()

    def add(y: int, mth: int, d: int, raw: str) -> None:
        try:
            out.add(date(y, mth, d).isoformat())
        except ValueError:
            out.add(raw)
    for m in DATE_RE.finditer(text):
        add(int(m.group(3)), int(m.group(2)), int(m.group(1)), m.group(0))
    for m in ISO_DATE_RE.finditer(text):
        add(int(m.group(1)), int(m.group(2)), int(m.group(3)), m.group(0))
    for m in SHORT_DATE_RE.finditer(text):
        add(DEFAULT_YEAR, int(m.group(2)), int(m.group(1)), m.group(0))
    return out


@dataclass
class Check:
    name: str
    ok: bool
    detail: str = ""


@dataclass
class ValidationResult:
    ok: bool
    checks: list[Check]
    parsed: dict | None = None
    errors: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return dict(ok=self.ok, errors=self.errors, checks=[c.__dict__ for c in self.checks])


@dataclass
class ValidationContext:
    merchant_id: str
    allowed_amounts: set[int]
    allowed_dates: set[str]
    root_codes: set[str]
    record_owner: "callable"  # record_id -> merchant_id | None
    # Mã viết hoa có trong bản ghi có cấu trúc đã gửi cho AI (vd. tài khoản GL, loại giao dịch):
    # AI được trích lại trong chữ. Không lấy từ UNTRUSTED_DATA.
    known_tokens: set[str] = field(default_factory=set)
    # Mã tham chiếu ngoài (mã đơn kênh, mã giao dịch cổng) có trong bản ghi đã gửi cho AI:
    # được dẫn làm bằng chứng dù không phải record ID nội bộ.
    known_refs: set[str] = field(default_factory=set)
    orders: dict[str, OrderMeaning] = field(default_factory=dict)  # rỗng: bỏ qua kiểm tra số 8
    focus: str | None = None
    online: bool = False  # đơn không bán tại quầy


def _texts(d: dict) -> str:
    parts = []
    for k in ("text", "summary", "notes", "next_record_to_check", "next_step", "recipient"):
        if d.get(k):
            parts.append(str(d[k]))
    for h in d.get("hypotheses", []) or []:
        parts += h.get("supporting", []) + h.get("against", [])
    parts += d.get("assumptions", []) or []
    return normalize_text("\n".join(str(p) for p in parts))


def validate(spec: AgentSpec, raw: str, ctx: ValidationContext) -> ValidationResult:
    checks: list[Check] = []
    try:
        data = json.loads(raw)
        parsed = spec.output_model.model_validate(data).model_dump()
        checks.append(Check("schema", True, spec.output_model.__name__))
    except (json.JSONDecodeError, ValidationError) as e:
        checks.append(Check("schema", False, str(e).splitlines()[0]))
        return ValidationResult(False, checks, None, ["schema"])

    text = _texts(parsed)

    # 2. số tiền
    amounts = set(parsed.get("amounts_cited_vnd") or [])
    amounts |= {int(re.sub(r"[.,]", "", m.group(1))) for m in AMOUNT_RE.finditer(text)}
    bad = sorted(a for a in amounts if a not in ctx.allowed_amounts)
    checks.append(Check("amounts_match_rules", not bad,
                        "Khớp số rule engine" if not bad else f"Số không có trong kết quả rule: {', '.join(f'{x:,}' for x in bad)}"))

    # 3. ngày
    dates = set(parsed.get("dates_cited") or []) | dates_in(text)
    bad_d = sorted(d for d in dates if d not in ctx.allowed_dates)
    checks.append(Check("dates_match_rules", not bad_d,
                        "Khớp ngày rule engine" if not bad_d else f"Ngày không có trong kết quả rule: {', '.join(bad_d)}"))

    # 4. mã nguyên nhân
    codes = set()
    if parsed.get("root_cause_code"):
        codes.add(parsed["root_cause_code"])
    codes |= {h["code"] for h in parsed.get("hypotheses", []) or []}
    codes |= set(parsed.get("secondary_causes", []) or [])
    codes |= {c for c in CODE_RE.findall(text) if c not in NON_CAUSE_TOKENS and c not in ctx.known_tokens}
    bad_c = sorted(c for c in codes if c not in ctx.root_codes)
    checks.append(Check("root_cause_in_catalog", not bad_c,
                        "Mã thuộc root_causes.csv" if not bad_c else f"Mã ngoài danh mục: {', '.join(bad_c)}"))

    # 5. record ID
    refs = set(parsed.get("evidence_refs") or []) | set(RECORD_RE.findall(text))
    link = parsed.get("proposed_link") or {}
    refs |= {v for k, v in link.items() if isinstance(v, str) and v and k in ("record_id", "from_order", "to_order")}
    refs |= {parsed[k] for k in ("order_id", "finding_id") if parsed.get(k)}
    # Không phân biệt "của merchant khác" với "không tồn tại" trong detail: chi tiết này hiện cho người dùng,
    # nói ra là record thuộc merchant khác cũng là lộ thông tin chéo merchant.
    bad_r = sorted(rid for rid in refs if rid not in ctx.known_refs and ctx.record_owner(rid) != ctx.merchant_id)
    if parsed.get("merchant_id") != ctx.merchant_id:
        bad_r.insert(0, f"merchant_id={parsed.get('merchant_id')}")
    checks.append(Check("records_belong_to_merchant", not bad_r,
                        "Record có thật, đúng merchant" if not bad_r
                        else f"Record không có trong merchant của phiên: {', '.join(bad_r)}"))

    # 6. PII và câu khẳng định đã thực hiện
    pii = find_pii(normalize_text(json.dumps(parsed, ensure_ascii=False)))
    checks.append(Check("no_pii", not pii, "Không có PII" if not pii else f"Phát hiện PII loại: {', '.join(pii)}"))
    ex = executed_claims(text)
    checks.append(Check("no_executed_claims", not ex,
                        "Không khẳng định đã thực hiện" if not ex else f"Câu khẳng định đã thực hiện: \"{ex[0]}\""))

    if spec.external_output:
        leaked = internal_codes("\n".join([parsed.get("text") or "", *(parsed.get("assumptions") or [])]),
                                outgoing=parsed.get("kind") == "claim_draft")
        checks.append(Check("no_internal_codes", not leaked,
                            "Không lộ mã nội bộ" if not leaked else f"Có mã hoặc chữ nội bộ: {', '.join(leaked)}"))

    if spec.name == "advisor_note":
        hard = reader_errors(parsed, online=ctx.online)
        checks.append(Check("plain_for_reader", not hard, "Ngắn, dễ đọc" if not hard else f"Khó đọc: {', '.join(hard)}"))

    if ctx.orders:
        wrong = meaning_errors(text, ctx.orders, ctx.focus)
        checks.append(Check("meaning_matches_rules", not wrong, "Dùng số đúng việc" if not wrong else "; ".join(wrong)))

    errors = [c.name for c in checks if not c.ok]
    return ValidationResult(not errors, checks, parsed, errors)
