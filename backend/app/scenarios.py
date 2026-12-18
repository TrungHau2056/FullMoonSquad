"""Kịch bản kiểm thử dữ liệu: so kết quả của rule engine với đáp án tính tay.

Đáp án nằm ở data/scenarios/kich_ban_kiem_thu.csv (mở được bằng Excel). Mỗi dòng là một kịch bản:
đối tượng (mã đơn, mã hành động hoặc mã dòng ngân hàng) và các giá trị mong đợi. Ô để trống
nghĩa là không kiểm trường đó.

Một module dùng chung cho ba nơi: pytest (tests/test_scenarios.py), script chạy tay
(scripts/kiem_thu.py) và API /api/scenarios cho trang "Kịch bản kiểm thử".
"""
from __future__ import annotations

import csv
from collections import Counter
from pathlib import Path

from . import config
from . import repository as repo
from .rules.routing import recommended_actions

SCENARIO_FILE = config.ROOT / "data" / "scenarios" / "kich_ban_kiem_thu.csv"

# cột trong file → (trường trong finding/hành động/khoản có, nhãn, kiểu)
CHECKS: list[tuple[str, str, str, str]] = [
    ("ma_nguyen_nhan", "root_cause_code", "Nguyên nhân", "code"),
    ("tinh_trang", "money_state", "Tình trạng", "code"),
    ("uu_tien", "priority", "Ưu tiên", "code"),
    ("hop_dong", "contract_id", "Hợp đồng áp dụng", "code"),
    ("net_hop_dong", "entitled_net_vnd", "Shop đáng lẽ nhận", "money"),
    ("ngay_payout", "expected_payout_date", "Ngày tiền phải về", "date"),
    ("lech", "open_exposure_vnd", "Lệch", "money"),
    ("dang_ve", "in_transit_vnd", "Đang về", "money"),
    ("qua_han_ngay", "days_overdue", "Số ngày trễ", "int"),
    ("so_tien_hanh_dong", "amount_vnd", "Số tiền đề xuất", "money"),
    ("so_nguoi_duyet", "required_approvals", "Số người duyệt", "int"),
]


def load(path: Path = SCENARIO_FILE) -> list[dict]:
    if not path.exists():
        return []
    with open(path, encoding="utf-8-sig", newline="") as fh:
        return [{k: (v or "").strip() for k, v in r.items()} for r in csv.DictReader(fh)]


def fmt(v, kind: str) -> str:
    if v is None or v == "":
        return "trống"
    if kind == "money":
        return f"{int(v):,} ₫".replace(",", ".")
    if kind == "date":
        y, m, d = str(v)[:10].split("-")
        return f"{d}/{m}/{y}"
    return str(v)


def _same(expected: str, actual, kind: str) -> bool:
    if kind in ("money", "int"):
        try:
            return actual is not None and int(expected) == int(actual)
        except (TypeError, ValueError):
            return False
    if kind == "date":
        return actual is not None and str(actual)[:10] == expected
    return expected == ("" if actual is None else str(actual))


def _target(conn, merchant_id: str, obj: str, non_revenue: dict[str, dict]) -> tuple[str, dict | None]:
    if obj.startswith("ACT-"):
        saved = repo.action(conn, merchant_id, obj)
        if saved:
            return "action", saved
        # Chưa ai lập: so với hành động rule đề xuất (ACT-<đơn>-<thứ tự>), là thứ sẽ được lưu khi xin bản nháp.
        order_id = obj[len("ACT-"):].rsplit("-", 1)[0]
        f = repo.finding(conn, merchant_id, order_id)
        recs = recommended_actions(f) if f else []
        return "action", next((r | dict(order_id=order_id) for r in recs if r["action_id"] == obj), None)
    if obj.startswith("BNK-"):
        x = non_revenue.get(obj)
        return "credit", (dict(x, root_cause_code=x["kind"]) if x else None)
    return "order", repo.finding(conn, merchant_id, obj)


def run_merchant(conn, merchant_id: str, scenarios: list[dict] | None = None) -> list[dict]:
    """Chạy các kịch bản của 1 merchant. Chỉ đọc dữ liệu của merchant đó."""
    allsc = scenarios if scenarios is not None else load()
    rank: dict[str, int] = {}
    for s in allsc:
        rank.setdefault(s["nhom"], len(rank))
    scenarios = sorted((s for s in allsc if s["merchant"] == merchant_id), key=lambda s: (rank[s["nhom"]], s["ma"]))
    a = repo.analysis(conn, merchant_id) or {}
    non_revenue = {x["bank_line_id"]: x for x in a.get("summary", {}).get("non_revenue", [])}
    out = []
    for s in scenarios:
        kind, rec = _target(conn, merchant_id, s["doi_tuong"], non_revenue)
        checks = []
        for col, field, label, typ in CHECKS:
            exp = s.get(col, "")
            if exp == "":
                continue
            act = rec.get(field) if rec else None
            checks.append(dict(field=col, label=label, expected=fmt(exp, typ), actual=fmt(act, typ),
                               ok=rec is not None and _same(exp, act, typ)))
        out.append(dict(
            id=s["ma"], group=s["nhom"], title=s["tieu_de"], merchant_id=merchant_id, target=s["doi_tuong"],
            target_kind=kind, order_id=(rec or {}).get("order_id") if kind != "credit" else None,
            data=s["du_lieu"], explanation=s["cach_tinh_tay"], found=rec is not None,
            checks=checks, ok=rec is not None and all(c["ok"] for c in checks)))
    return out


def run_all(conn) -> list[dict]:
    ids = [r[0] for r in conn.execute("SELECT merchant_id FROM merchants ORDER BY merchant_id")]
    scenarios = load()
    res = [r for m in ids for r in run_merchant(conn, m, scenarios)]
    known = set(ids)
    for s in scenarios:  # kịch bản trỏ tới merchant không có trong dữ liệu đang nạp
        if s["merchant"] not in known:
            res.append(dict(id=s["ma"], group=s["nhom"], title=s["tieu_de"], merchant_id=s["merchant"],
                            target=s["doi_tuong"], target_kind="order", order_id=None, data=s["du_lieu"],
                            explanation=s["cach_tinh_tay"], found=False, checks=[], ok=False))
    rank: dict[str, int] = {}
    for s in scenarios:
        rank.setdefault(s["nhom"], len(rank))
    return sorted(res, key=lambda r: (rank.get(r["group"], 99), r["id"]))


def is_fixture() -> bool:
    return config.DATA_DIR.name == "fixture"


def analysis_check(conn) -> dict:
    """Đối chiếu số đơn theo mã nguyên nhân với bảng phân tích của đội (A2_3_RootCause.csv).

    Chỉ có nghĩa khi đã nạp dataset thật của đề; với fixture thì bỏ qua và nói rõ lý do.
    """
    path = config.ANALYSIS_DIR / "A2_3_RootCause.csv"
    if not path.exists():
        return dict(status="skipped", reason="Chưa có file data/analysis/A2_3_RootCause.csv.", rows=[])
    if is_fixture():
        return dict(status="skipped", rows=[],
                    reason="Đang chạy trên fixture nhỏ, chưa phải dataset 2.400 đơn của đề. "
                           "Nạp dataset thật (đặt DATA_DIR) thì bước này sẽ so từng mã.")
    with open(path, encoding="utf-8") as fh:
        team = {r["code"]: int(r["orders"]) for r in csv.DictReader(fh)}
    ids = [r[0] for r in conn.execute("SELECT merchant_id FROM merchants")]
    ours = Counter(f["root_cause_code"] or "CHƯA_KẾT_LUẬN" for m in ids for f in repo.findings(conn, m))
    rows = [dict(code=c, team=team.get(c, 0), ours=ours.get(c, 0), ok=team.get(c, 0) == ours.get(c, 0))
            for c in sorted(set(team) | set(ours))]
    return dict(status="ok" if all(r["ok"] for r in rows) else "mismatch", reason="", rows=rows)


def summary(results: list[dict]) -> dict:
    groups: dict[str, dict] = {}
    for r in results:
        g = groups.setdefault(r["group"], dict(group=r["group"], total=0, passed=0))
        g["total"] += 1
        g["passed"] += int(r["ok"])
    return dict(total=len(results), passed=sum(r["ok"] for r in results), groups=list(groups.values()))
