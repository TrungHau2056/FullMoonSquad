"""Kiểm câu trả lời của chatbot trước khi hiện. Không đạt thì AI được viết lại một lần, vẫn không đạt thì ẩn.

Facts gom mọi số, ngày, mã mà hàm tra cứu đã trả về trong cuộc trò chuyện: câu trả lời chỉ được dẫn những thứ này.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..ingest.pii import find_pii
from ..validator.meaning import DONE, OrderMeaning, meaning_errors, sentences
from ..validator.validator import CLAUSE_SPLIT_RE, RECORD_RE, dates_in, executed_claims, normalize_text
from .tools import PARTNERS

GROUPED_RE = re.compile(r"(?<![\w/.,-])(\d{1,3}(?:[.,]\d{3})+|\d{5,})(?![\d%])")
MONEY_RE = re.compile(r"(?<![\w/.,])(\d[\d.,]*)\s?(?:₫|đ\b|đồng\b|vnd\b)", re.I)
WELL_FORMED_RE = re.compile(r"0|[1-9]\d{0,2}(?:\.\d{3})*|[1-9]\d{0,2}(?:,\d{3})*|[1-9]\d*")
SHORT_RE = re.compile(r"\d\s*(?:triệu|tr\b|nghìn|ngàn|tỷ|tỉ|k\b)", re.I)
PCT_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*%")
COUNT_RE = re.compile(r"(?<![\w/.,-])(\d{1,4})\s+(?:đơn|ngày)\b", re.I)
# "chưa ghi nhận J&T đã chuyển tiền" và "J&T đã chuyển tiền chưa" không phải lời khẳng định việc đã xong.
NOT_SEEN_RE = re.compile(r"\b(?:chưa|không)\s+(?:hề\s+)?(?:ghi\s+nhận|thấy|có|xác\s+nhận|biết|chắc)\b", re.I)
WHETHER_RE = re.compile(r"^[^.,;:]*\b(?:chưa|hay\s+chưa|hay\s+không)\s*(?:[.,;:?)]|$)", re.I)
PARTNER_RE = re.compile("|".join(re.escape(v) for v in PARTNERS.values()) + r"|đối\s+tác|sàn|cổng|hãng", re.I)


@dataclass
class Facts:
    amounts: set[int] = field(default_factory=set)
    totals: set[int] = field(default_factory=set)
    numbers: set[float] = field(default_factory=set)
    dates: set[str] = field(default_factory=set)
    records: set[str] = field(default_factory=set)

    def add(self, v, key: str = "") -> None:
        if isinstance(v, dict):
            for k, x in v.items():
                self.add(x, k)
        elif isinstance(v, list):
            self.numbers.add(len(v))
            for x in v:
                self.add(x, key)
        elif isinstance(v, bool) or v is None:
            return
        elif isinstance(v, (int, float)):
            self.numbers.add(v)
            if key.endswith("_vnd"):
                self.amounts.add(abs(int(v)))
                if key.startswith("total_"):
                    self.totals.add(abs(int(v)))
        else:
            self.dates |= dates_in(v)
            self.records |= set(RECORD_RE.findall(v))
            self.amounts |= {int(re.sub(r"[.,]", "", n)) for n in GROUPED_RE.findall(v)}
            self.numbers |= {int(n) for n in re.findall(r"(?<![\w/.,-])\d{1,4}(?![\w/.,])", v)}

    def dump(self) -> dict:
        return {k: sorted(v) for k, v in self.__dict__.items()}

    def merge(self, d: dict) -> None:
        for k, v in d.items():
            getattr(self, k).update(v)


CREATED_RE = re.compile(r"\bđã\s+(?:được\s+)?(?:tạo|lập)\s+(?:việc|đề\s+xuất|task|hồ\s+sơ)", re.IGNORECASE)


def _false_done(line: str, orders: dict[str, OrderMeaning], current: list[str], actions: list[dict]) -> list[str]:
    """Câu "đã gửi", "đã hoàn"… là sai, trừ khi trạng thái thật cho thấy việc đó đã xảy ra."""
    about = [orders[o] for o in current]
    mine = [a for a in actions if a["order_id"] in current]
    out, end = [], 0
    for phrase in executed_claims(line):
        at = line.find(phrase, end)
        end = at + len(phrase)
        clause = CLAUSE_SPLIT_RE.split(line[:at])[-1]
        if NOT_SEEN_RE.search(clause) or WHETHER_RE.match(line[end:]):
            continue
        if "duyệt" in phrase.lower():
            if any(a.get("approval_1") for a in mine):
                continue
        elif any(a["status"] in DONE for a in mine):
            continue
        if re.search(r"hoàn|refund", phrase, re.I) and any(o.refunded for o in about):
            continue
        # Đối tác chuyển tiền cho shop là chuyện có thật khi đơn đã nhận được tiền.
        if re.search(r"chuyển|nộp|thực", phrase, re.I) and PARTNER_RE.search(clause) and about \
                and all(o.received > 0 for o in about):
            continue
        out.append(phrase)
    if not mine and (m := CREATED_RE.search(line)) and not re.search(r"(?:chưa|khi|nếu)\s*$", line[:m.start()], re.I):
        out.append(m[0])  # chatbot chỉ chuẩn bị việc, người dùng bấm nút mới tạo
    return out


def check(text: str, facts: Facts, orders: dict[str, OrderMeaning], focus: str | None, actions: list[dict],
          visible: set[str], asked: set[str] = frozenset()) -> list[dict]:
    """Trả danh sách lỗi [{check, detail}]. `visible`: mọi đơn người hỏi được xem. `asked`: mã chính người hỏi gõ ra."""
    t = normalize_text(text)
    bad: list[dict] = []

    def fail(name: str, detail: str) -> None:
        bad.append(dict(check=name, detail=detail))

    money = {int(re.sub(r"[.,]", "", n)) for n in MONEY_RE.findall(t) if WELL_FORMED_RE.fullmatch(n)} - {0} - facts.numbers  # số dưới 10.000 trong chữ nằm ở numbers
    wrong = sorted(({int(re.sub(r"[.,]", "", n)) for n in GROUPED_RE.findall(t)} | money) - facts.amounts)
    if wrong:
        fail("amounts", "Số không có trong kết quả tra cứu: " + ", ".join(f"{x:,}".replace(",", ".") for x in wrong))
    broken = [n for n in MONEY_RE.findall(t) if not WELL_FORMED_RE.fullmatch(n)]
    if broken:
        fail("amounts", f"Số tiền viết sai dấu phân cách: {broken[0]}. Viết dạng 1.234.567 ₫")
    if SHORT_RE.search(t):
        fail("amounts", "Số tiền viết tắt; phải viết đủ số")
    pcts = {float(x.replace(",", ".")) for x in PCT_RE.findall(t)}
    wrong_p = sorted(p for p in pcts if not any(abs(p - n) < 0.051 for n in facts.numbers))
    if wrong_p:
        fail("percent", "Tỷ lệ không có trong kết quả tra cứu: " + ", ".join(map(str, wrong_p)))
    named = set(RECORD_RE.findall(t))
    wrong_c = sorted(c for c in {int(n) for n in COUNT_RE.findall(t)} if c not in facts.numbers and c != len(named)
                     and c + len(orders) not in facts.numbers)  # "5 đơn còn lại" sau khi đã nêu một trong 6 đơn
    if wrong_c:
        fail("counts", "Số đơn hoặc số ngày không có trong kết quả tra cứu: " + ", ".join(map(str, wrong_c)))
    wrong_d = sorted(dates_in(t) - facts.dates)
    if wrong_d:
        fail("dates", "Ngày không có trong kết quả tra cứu: " + ", ".join(wrong_d))
    # Đơn của shop khác và đơn không tồn tại báo như nhau.
    wrong_r = sorted(r for r in named - asked if r not in facts.records or (r.startswith("ORD-") and r not in visible))
    if wrong_r:
        fail("records", "Mã không có trong kết quả tra cứu: " + ", ".join(wrong_r))
    if find_pii(t):
        fail("pii", "Có thông tin cá nhân")
    for line, current in sentences(t, orders, focus):
        done = _false_done(line, orders, current, actions)
        if done:
            fail("executed", f'Nói việc đã làm trong khi hệ thống chưa ghi nhận: "{done[0]}"')
            break
    for e in meaning_errors(t, orders, focus, facts.totals):
        fail("meaning", e)
    return bad
