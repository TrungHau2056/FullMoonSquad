"""Kiểm Ý NGHĨA câu AI viết, không chỉ kiểm con số có tồn tại.

validator.py hỏi "số này có trong chứng từ không". Module này hỏi "số này có dùng đúng việc không":
- đòi đối tác phải đúng số còn thiếu, hoàn khách phải đúng số cần hoàn;
- đơn chưa quá hạn thì không được nói mất tiền, quá hạn hay giục đòi;
- đơn gắn nhầm mã thì không được gọi là thất thoát hay bảo thu thêm của khách;
- đơn còn thiếu thì không được nói tiền đã về đủ, và số còn thiếu phải đúng của đơn đó;
- chưa ai làm thì không được nói "đang hoàn", "đang gửi khiếu nại", "khách nhận được tiền hoàn rồi".

Kiểm bằng luật câu chữ nên không bắt được mọi cách diễn đạt; gặp câu khó phân định thì ưu tiên chặn.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

AMOUNT = r"(?<![\w/.-])(\d{1,3}(?:[.,]\d{3})+|\d{4,})"
SENTENCE_RE = re.compile(r"(?<=[.!?;])\s+|\n+")
CLAUSE_RE = re.compile(r"[,;:()\n]|\bvà\b|\bnhưng\b|\bcòn\b|(?<!chưa )(?<!không )(?<!đừng )\bnên\b(?!\s+(?:đòi|hoàn|thu))", re.I)  # "chưa nên đòi" là một ý phủ định
ORDER_RE = re.compile(r"\bORD-[A-Z0-9]{4,6}\b")
NOT_RE = re.compile(r"\b(?:không|chưa|đừng|chẳng|tránh|khỏi)\b", re.I)
IF_RE = re.compile(r"\b(?:nếu|sau\s+ngày|sau\s+khi|từ\s+ngày|khi\s+nào|mới|chỉ\s+(?:tính|coi|khi))\b", re.I)

LOSS_RE = re.compile(r"\b(?:mất\s+(?:tiền|trắng|khoản|số\s+tiền|\d)|tiền\s+(?:bị\s+)?mất|bị\s+mất|thất\s+thoát|tổn\s+thất|thiệt\s+hại|"
                     r"(?:bị|chịu)\s+lỗ)\b", re.I)
LATE_RE = re.compile(r"\b(?:quá|trễ)\s+hạn\b|\btrả\s+(?:chậm|muộn)\b", re.I)
CLAIM_RE = re.compile(r"\b(?:đòi|truy\s+thu|truy\s+đòi|khiếu\s+nại|thu\s+hồi)\b", re.I)
ASK_RE = re.compile(r"\b(?:yêu\s+cầu|đề\s+nghị|liên\s+hệ|nhắc)\b[^.;\n]{0,60}?\b(?:trả|thanh\s+toán|chuyển|nộp)\b", re.I)
REFUND_RE = re.compile(r"\bhoàn(?!\s+(?:tất|thành|toàn|thiện|cảnh))\b", re.I)
COLLECT_RE = re.compile(r"(?:^|\b(?:cần|phải|nên|hãy|đề\s+nghị|đề\s+xuất)\s+)thu\s+(?:thêm|lại|nốt|tiền|\d)|\bthu\s+(?:thêm|lại)\b", re.I)
PAID_RE = re.compile(r"\b(?:đã|được)\s+(?:về|nhận|trả|thanh\s+toán|chuyển)\s+đủ\b|\bkhông\s+(?:còn\s+)?thiếu\b(?!\s+(?:chứng|giấy|bằng|hồ|dữ))", re.I)
ONGOING_RE = re.compile(r"\bđang\s+(?:được\s+)?(?:hoàn|refund|đòi|truy\s+thu|khiếu\s+nại|"
                        r"gửi\s+(?:khiếu|yêu\s+cầu|hồ\s+sơ)|(?:làm|tiến\s+hành|thực\s+hiện)\s+(?:thủ\s+tục\s+)?(?:hoàn|khiếu|đòi))\b(?!\s+(?:tất|thiện))", re.I)
GOT_REFUND_RE = re.compile(r"\b(?:nhận|lấy)\s+(?:được\s+|lại\s+)*(?:khoản\s+|số\s+)?(?:tiền\s+)?hoàn\b|\bkhách(?:\s+hàng)?\s+(?:đã\s+)?nhận\s+lại\s+(?:đủ\s+)?tiền\b", re.I)
MISSING_RE = re.compile(r"\b(?:thiếu|nợ)\b", re.I)
BOOK_RE = re.compile(r"\bsổ\b|bút\s+toán|hạch\s+toán|thu\s+hộ", re.I)
# Câu nói về nhóm đơn khác, không phải đơn vừa nhắc ở câu trước.
OTHERS_RE = re.compile(r"\b(?:các|những|mọi|tất\s+cả|\d+)\s+đơn\b|\bđơn\s+(?:khác|còn\s+lại|đang\s+về)\b|\bcả\s+shop\b|\btổng\b", re.I)
UNPAID_RE = re.compile(r"\bchưa\s+(?:thấy\s+)?(?:nộp|chuyển|trả|thanh\s+toán|về)\b", re.I)
UNLINKED = {"ORDER_MAPPING_ERROR", "TRANSFER_UNMATCHED"}


@dataclass
class OrderMeaning:
    """Những gì rule đã kết luận về một đơn, đủ để biết câu nào là sai."""
    status: str
    cause: str | None
    exposure: int
    days_overdue: int
    claims: set[int] = field(default_factory=set)
    refunds: set[int] = field(default_factory=set)
    received: int = 0
    under_way: bool = False  # có hành động đã được làm thật ở ngoài app
    settled: bool = False    # đã thu, hoàn hoặc ghi lỗ xong trong app, không còn tiền thiếu hay thừa
    refunded: bool = False   # chứng từ cho thấy khách đã được hoàn


DONE = ("COMPLETED_EXTERNALLY", "PARTLY_RECOVERED", "CLOSED")


def from_finding(f: dict, status: str, recommended: list[dict], saved: list[dict] = ()) -> OrderMeaning:
    """`recommended`: hành động rule đề xuất. `saved`: hành động đã lập. Số của cả hai đều được phép dẫn."""
    ex, acts = f.get("extra") or {}, [*recommended, *saved]
    refunds = {a["amount_vnd"] for a in acts if a["action_type"] == "REFUND"}
    claims = {a["amount_vnd"] for a in acts if a["action_type"] not in ("REFUND", "LEDGER_FIX", "RECEIPT_ENTRY", "LINK_CORRECTION")}
    if ex.get("refund_amount"):
        refunds.add(ex["refund_amount"])
    synced = f["root_cause_code"] == "REFUND_NOT_SYNCED"
    if synced and ex.get("ledger_amount"):
        refunds.add(ex["ledger_amount"])  # khoản cổng đã hoàn khách
    if f["open_exposure_vnd"] > 0:
        claims.add(f["open_exposure_vnd"])
    claims |= {ex[k] for k in ("disputed_vnd", "dispute_fee_vnd") if ex.get(k)}  # hai phần của khoản bị trừ tranh chấp
    done = [a for a in saved if a["status"] in DONE]
    return OrderMeaning(status, f["root_cause_code"], f["open_exposure_vnd"], f.get("days_overdue") or 0, claims, refunds,
                        received=f["received_vnd"], settled=bool(f.get("settled_vnd")) and not f["open_exposure_vnd"], under_way=bool(done), refunded=synced or any(a["action_type"] == "REFUND" for a in done))


def _num(s: str) -> int:
    return int(re.sub(r"[.,]", "", s))


def _clause_before(sentence: str, pos: int) -> str:
    return CLAUSE_RE.split(sentence[:pos])[-1]


def _said(rx: re.Pattern, sentence: str, *, conditional_ok: bool = False) -> re.Match | None:
    """Câu có KHẲNG ĐỊNH cụm này không (bỏ qua câu hỏi, câu phủ định, và câu điều kiện nếu được phép)."""
    if sentence.rstrip().endswith("?"):
        return None
    for m in rx.finditer(sentence):
        if NOT_RE.search(_clause_before(sentence, m.start())):
            continue
        if conditional_ok and IF_RE.search(sentence) and not re.match(r"\s+ngay\b", sentence[m.end():]):
            continue
        return m
    return None


def _amount_after(sentence: str, m: re.Match, reach: int = 80) -> tuple[int | None, str]:
    """Số tiền đầu tiên đứng sau cụm từ, trong cùng mệnh đề (dấu phẩy trong số không tính là ngắt)."""
    tail = sentence[m.end():m.end() + reach]
    a = re.search(AMOUNT, tail)
    if not a or CLAUSE_RE.search(tail[:a.start()]):
        return None, ""
    return _num(a.group(1)), tail[:a.start()]


def sentences(text: str, known, focus: str | None = None):
    """Tách câu kèm các đơn mà câu nói tới: mã nêu trong câu; không nêu thì theo câu trước, trừ khi đã sang ý khác."""
    start = [focus] if focus in known else []
    current, was_bullet = start, False
    for line in text.split("\n"):
        line = line.strip()
        if not line:
            continue
        bullet = line[0] in "-*•"
        if was_bullet and not bullet:  # hết danh sách, mở đoạn mới
            current = start
        was_bullet = bullet
        for s in filter(None, (x.strip() for x in SENTENCE_RE.split(line))):
            named = [o for o in dict.fromkeys(ORDER_RE.findall(s)) if o in known]
            if named:
                current = named
            elif OTHERS_RE.search(s) and not start:
                yield s, []
                continue
            yield s, current


def meaning_errors(text: str, orders: dict[str, OrderMeaning], focus: str | None = None,
                   totals: set[int] = frozenset()) -> list[str]:
    """`focus`: đơn đang nói tới khi câu không nhắc mã nào. `totals`: tổng nhiều đơn backend đã cộng sẵn."""
    out: list[str] = []
    for sentence, current in sentences(text, orders, focus):
        about = [orders[o] for o in current]
        if not about:
            continue
        who = ", ".join(current)
        every = lambda test: all(test(o) for o in about)  # noqa: E731
        wait = every(lambda o: o.status == "WAIT")

        if every(lambda o: o.exposure <= 0) and _said(LOSS_RE, sentence):
            out.append(f"{who}: hệ thống không kết luận shop mất tiền ở đơn này")
        if every(lambda o: o.days_overdue == 0) and _said(LATE_RE, sentence, conditional_ok=True):
            out.append(f"{who}: đơn này chưa quá hạn")
        if every(lambda o: o.settled) and UNPAID_RE.search(sentence):
            out.append(f"{who}: tiền của đơn này đã xử lý xong, không còn là khoản chưa trả")
        claim = _said(CLAIM_RE, sentence, conditional_ok=True) or _said(ASK_RE, sentence, conditional_ok=True)
        if wait and claim:
            out.append(f"{who}: tiền chưa tới hạn, chưa được giục đòi")
        if every(lambda o: o.cause in UNLINKED) and _said(COLLECT_RE, sentence):
            out.append(f"{who}: đơn gắn nhầm mã, không thu thêm của khách")
        paid = _said(PAID_RE, sentence) if every(lambda o: o.exposure > 0) else None
        # Khách trả đủ cho đối tác là chuyện khác với đối tác trả đủ cho shop.
        if paid and not ("khách" in _clause_before(sentence, paid.start()).lower()
                         and not any(o.cause == "PARTIAL_PAYMENT" for o in about)):
            out.append(f"{who}: đơn này vẫn còn thiếu tiền")
        if not any(o.under_way for o in about) and _said(ONGOING_RE, sentence):
            out.append(f"{who}: chưa có ai thực hiện việc này, chỉ là đề xuất")
        if not any(o.refunded for o in about) and _said(GOT_REFUND_RE, sentence, conditional_ok=True):
            out.append(f"{who}: chưa có chứng từ cho thấy khách đã nhận tiền hoàn")

        ok_claim = set(totals).union(*(o.claims for o in about))
        ok_refund = set().union(*(o.refunds for o in about))
        short = _said(MISSING_RE, sentence)
        if short and len(about) == 1:
            n, between = _amount_after(sentence, short, 40)
            if n is not None and n not in ok_claim and not BOOK_RE.search(between):
                out.append(f"{who}: số tiền còn thiếu không phải {n:,}".replace(",", "."))
        if claim and not wait:
            n, between = _amount_after(sentence, claim)
            soft = claim.re is ASK_RE and BOOK_RE.search(claim.group(0) + between)
            if n is not None and n not in ok_claim and not soft and not REFUND_RE.search(claim.group(0) + between):
                out.append(f"{who}: số tiền cần đòi không phải {n:,}".replace(",", "."))
        for m in REFUND_RE.finditer(sentence):
            n, between = _amount_after(sentence, m, 60)
            if n is None or BOOK_RE.search(between) or NOT_RE.search(_clause_before(sentence, m.start())):
                continue
            if n not in ok_refund and ("khách" in between.lower() or n not in ok_claim):
                out.append(f"{who}: số tiền hoàn không phải {n:,}".replace(",", "."))
    return list(dict.fromkeys(out))
