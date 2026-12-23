"""Đọc file CSV hoặc Excel (.xlsx) thành bảng chữ, và chuẩn hóa ngày, tiền. Chỉ dùng thư viện có sẵn của Python."""
from __future__ import annotations

import csv
import io
import re
import unicodedata
import zipfile
import zlib
from datetime import date, timedelta
from xml.etree import ElementTree

from ..approvals.fsm import DomainError

MAX_ROWS = 5000
MAX_COLS = 60
MAX_CELL = 500  # chữ dài hơn bị cắt: không cột nào cần, mà quét thông tin cá nhân sẽ rất chậm
MAX_UNZIPPED = 40_000_000
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


def _bad(message: str) -> DomainError:
    return DomainError("file_unreadable", message, 422)


def read_table(raw: bytes) -> tuple[list[str], list[tuple[int, list[str]]]]:
    """Trả (tên cột, [(số dòng trong file, các ô)]). Dòng trống bị bỏ, số dòng vẫn đúng như khi mở file."""
    if not raw:
        raise _bad("File trống.")
    table = _xlsx(raw) if raw[:2] == b"PK" else _csv(raw)
    rows = [(n, [c.strip()[:MAX_CELL] for c in r]) for n, r in table if any(c.strip() for c in r)]
    if len(rows) < 2:
        raise _bad("File cần một dòng tên cột và ít nhất một dòng dữ liệu.")
    if len(rows) - 1 > MAX_ROWS:
        raise _bad(f"File có {len(rows) - 1} dòng. Mỗi lần nhập tối đa {MAX_ROWS} dòng.")
    head: list[str] = []
    for name in rows[0][1][:MAX_COLS]:  # hai cột trùng tên thì thêm số thứ tự để vẫn chọn được từng cột
        n, unique = 1, name
        while unique and unique in head:
            n += 1
            unique = f"{name} ({n})"
        head.append(unique)
    return head, [(n, (r + [""] * len(head))[:len(head)]) for n, r in rows[1:]]


def _csv(raw: bytes) -> list[tuple[int, list[str]]]:
    if raw[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        raise _bad("File .xls đời cũ chưa đọc được. Lưu lại thành .xlsx hoặc .csv.")
    for enc in ("utf-16",) if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else ("utf-8-sig", "cp1258"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise _bad("Không đọc được bảng mã của file. Lưu lại dạng CSV UTF-8.")
    if "\x00" in text:
        raise _bad("Đây không phải file CSV hoặc Excel.")
    first = text.split("\n", 1)[0]
    sep = max(",;\t", key=first.count)
    try:
        return list(enumerate(csv.reader(io.StringIO(text, newline=""), delimiter=sep), 1))
    except csv.Error:
        raise _bad("File CSV bị lỗi định dạng.")


def _xlsx(raw: bytes) -> list[tuple[int, list[str]]]:
    try:
        z = zipfile.ZipFile(io.BytesIO(raw))
        if sum(i.file_size for i in z.infolist()) > MAX_UNZIPPED:
            raise _bad("File Excel quá lớn.")

        def tree(name: str):
            xml = z.read(name)
            if b"<!DOCTYPE" in xml or b"<!ENTITY" in xml:
                raise _bad("File Excel có nội dung không được phép.")
            return ElementTree.fromstring(xml)

        names = z.namelist()
        shared = []
        if "xl/sharedStrings.xml" in names:
            shared = ["".join(t.text or "" for t in si.iter(NS + "t")) for si in tree("xl/sharedStrings.xml").iter(NS + "si")]
        sheet = _first_sheet(names, tree)
        out: list[tuple[int, list[str]]] = []
        for row in tree(sheet).iter(NS + "row"):
            cells: list[str] = []
            for c in row.iter(NS + "c"):
                at = _col(c.get("r")) if c.get("r") else len(cells)
                if at >= MAX_COLS:
                    break
                v, kind = c.find(NS + "v"), c.get("t")
                if kind == "inlineStr":
                    text = "".join(t.text or "" for t in c.iter(NS + "t"))
                else:
                    text = (v.text or "") if v is not None else ""
                    if kind == "s" and text:
                        text = shared[int(text)]
                    elif kind in (None, "n"):
                        text = _number(text)
                cells += [""] * (at + 1 - len(cells))
                cells[at] = text
            out.append((int(row.get("r") or len(out) + 1), cells))
        return out
    except (zipfile.BadZipFile, KeyError, ValueError, IndexError, RuntimeError, NotImplementedError, ElementTree.ParseError,
            zlib.error, LookupError, EOFError, OverflowError):
        raise _bad("Không đọc được file Excel này. Lưu lại thành .xlsx hoặc .csv.")


def _first_sheet(names: list[str], tree) -> str:
    """Trang tính đầu tiên đang hiện, theo thứ tự người dùng thấy. Số trong tên file bên trong không theo thứ tự đó."""
    rel = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
    if {"xl/workbook.xml", "xl/_rels/workbook.xml.rels"} <= set(names):
        target = {r.get("Id"): r.get("Target") or "" for r in tree("xl/_rels/workbook.xml.rels")}
        for s in tree("xl/workbook.xml").iter(NS + "sheet"):
            path = target.get(s.get(rel), "")
            path = path.lstrip("/") if path.startswith("/") else f"xl/{path}"
            if s.get("state") in (None, "visible") and path in names:
                return path
    return min((n for n in names if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)), key=lambda n: int(re.search(r"\d+", n)[0]))


def _number(text: str) -> str:
    """Ô số của Excel luôn dùng dấu chấm cho phần lẻ: 123.456 là số lẻ, không phải 123 nghìn."""
    if re.fullmatch(r"-?\d+(\.\d+)?[eE][+-]?\d+", text) and float(text).is_integer():
        return str(int(float(text)))
    return text + "0" if re.fullmatch(r"-?\d+\.\d{3}", text) else text


def _col(ref: str) -> int:
    letters = re.match(r"[A-Z]*", ref)[0]
    if len(letters) > 3:  # Excel dừng ở XFD; chuỗi dài bất thường làm phép nhân chạy rất lâu
        raise ValueError("cell reference")
    n = 0
    for ch in letters:
        n = n * 26 + ord(ch) - 64
    return n - 1


def plain(text: str) -> str:
    """Chữ thường không dấu, để so tên cột."""
    t = unicodedata.normalize("NFD", text.lower().replace("đ", "d"))
    return " ".join(re.sub(r"[^a-z0-9]+", " ", "".join(c for c in t if not unicodedata.combining(c))).split())


def to_date(text: str) -> str | None:
    """03/09/2026, 3-9-2026 15:04, 2026-09-03T15:04:00 hoặc số ngày của Excel → 2026-09-03. Không hiểu được thì trả None."""
    t = text.strip()
    if m := re.match(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?!\d)", t):
        y, mo, d = m.groups()
    elif m := re.match(r"(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})(?!\d)", t):
        d, mo, y = m.groups()
    elif re.fullmatch(r"[45]\d{4}(\.\d+)?", t):
        return (date(1899, 12, 30) + timedelta(days=int(float(t)))).isoformat()
    else:
        return None
    try:
        return date(int(y), int(mo), int(d)).isoformat()
    except ValueError:
        return None


def to_money(text: str) -> int | None:
    """1.845.614 ₫; 1,845,614.00; 1845614; (15.000) → số nguyên VND. Không hiểu được thì trả None, không đoán."""
    t = re.sub(r"(?i)vn[dđ]|[đ₫]|\s", "", text)
    neg = t.startswith("-") or t.endswith("-") or (t.startswith("(") and t.endswith(")"))
    t = t.strip("()-+")
    if sum(ch.isdigit() for ch in t) > 15:
        return None
    if m := re.fullmatch(r"([1-9]\d{0,2}(?:([.,])\d{3})(?:\2\d{3})*)(?:(?!\2)[.,]0{1,2})?", t):
        n = int(re.sub(r"[.,]", "", m[1]))
    elif m := re.fullmatch(r"(\d+)(?:[.,]0{1,2})?", t):
        n = int(m[1])
    else:
        return None
    return -n if neg else n
