"""Kiểm lại các con số chính trong docs/data/data-analysis.md bằng rule engine trên dataset BTC.

Không gọi AI, không ghi vào thư mục dataset. Trả mã lỗi 1 nếu có số lệch.
Chạy từ thư mục gốc repo:
    .venv\\Scripts\\python.exe scripts\\kiem_so_phan_tich.py
"""
from __future__ import annotations

import csv
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
os.environ.setdefault("VAR_DIR", tempfile.mkdtemp(prefix="fms-analysis-"))

from app.services.dataset_run import practice_check, run_dataset  # noqa: E402

DATA = ROOT / "dataset" / "ai-merchant-revenue-assurance"
THIRD_PARTY = ("COD_NOT_REMITTED", "PROVIDER_HOLD", "SETTLEMENT_LATE")


def rows(name: str) -> list[dict]:
    with open(DATA / "data" / f"{name}.csv", encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    run = run_dataset(DATA, Path(os.environ["VAR_DIR"]))
    fs = list(run.findings.values())
    channel = {o["order_id"]: o["channel_code"] for o in rows("sales_orders")}
    kind = {m["merchant_id"]: m["business_type"] for m in rows("merchants")}
    cod = {s["order_id"] for s in rows("cod_shipments")}
    tickets = [t["order_id"] for t in rows("ops_tickets")]

    exc = [f for f in fs if f["is_exception"]]
    money = [f for f in exc if f["open_exposure_vnd"]]
    exc_ids = {f["order_id"] for f in exc}
    short = lambda xs: sum(max(f["open_exposure_vnd"], 0) for f in xs)  # noqa: E731
    gap = lambda xs: sum(abs(f["open_exposure_vnd"]) for f in xs)  # noqa: E731
    gmv = lambda xs: sum(f["gmv_vnd"] for f in xs)  # noqa: E731
    pct = lambda a, b: round(a / b * 100, 1)  # noqa: E731
    code = lambda c: short([f for f in exc if f["root_cause_code"] == c])  # noqa: E731
    third = [f for f in exc if f["root_cause_code"] in THIRD_PARTY]
    online = [f for f in fs if channel[f["order_id"]] != "POS"]
    web = [f for f in fs if channel[f["order_id"]] == "WEB" and f["order_id"] not in cod]
    cods = [f for f in fs if f["order_id"] in cod]
    excess = [f for f in exc if f["open_exposure_vnd"] < 0]
    refunded = {r["order_id"] for r in rows("refunds")}
    top = sorted(exc, key=lambda f: -abs(f["open_exposure_vnd"]))[:20]
    oldest = sorted(exc, key=lambda f: f["order_time"])[:20]
    transit = sum(f["in_transit_vnd"] for f in fs)
    rate = lambda k: pct(sum(f["is_exception"] for f in fs if kind[f["merchant_id"]] == k),  # noqa: E731
                         sum(kind[f["merchant_id"]] == k for f in fs))

    checks = [
        ("Tập luyện tập khớp", sum(r["ok"] for r in practice_check(DATA, run.findings)), 50),
        ("Ngoại lệ", len(exc), 367),
        ("Đơn đang trong hạn", sum(f["root_cause_code"] == "IN_TRANSIT" for f in fs), 219),
        ("Tiền đang trong hạn", transit, 125_672_038),
        ("Tiền thiếu", short(fs), 55_150_719),
        ("Tiền trong hạn / (trong hạn + thiếu), %", pct(transit, transit + short(fs)), 69.5),
        ("COD chưa nộp", code("COD_NOT_REMITTED"), 19_657_460),
        ("Provider giữ", code("PROVIDER_HOLD"), 10_560_034),
        ("Settlement trễ", code("SETTLEMENT_LATE"), 9_743_097),
        ("Số đơn ở bên thứ ba", len(third), 65),
        ("Bên thứ ba / tiền thiếu, %", pct(short(third), short(fs)), 72.5),
        ("Đơn giữ tiền của khách", len(excess), 30),
        ("Tiền của khách (net)", -sum(f["open_exposure_vnd"] for f in excess), 17_436_254),
        ("  trong đó có bản ghi hoàn", sum(f["order_id"] in refunded for f in excess), 0),
        ("Tỷ lệ ngoại lệ hộ kinh doanh, %", rate("household"), 15.8),
        ("Tỷ lệ ngoại lệ doanh nghiệp, %", rate("company"), 15.0),
        ("COD thiếu / GMV, %", pct(short(cods), gmv(cods)), 17.1),
        ("Web không COD thiếu / GMV, %", pct(short(web), gmv(web)), 1.2),
        ("Đơn lệch tiền", len(money), 203),
        ("  trong đó có ticket", sum(f["order_id"] in set(tickets) for f in money), 16),
        ("Ticket ở đơn không có ngoại lệ", sum(t not in exc_ids for t in tickets), 193),
        ("20 đơn lệch lớn nhất, % tiền lệch", pct(gap(top), gap(exc)), 47.7),
        ("20 đơn cũ nhất, % tiền lệch", pct(gap(oldest), gap(exc)), 7.9),
        ("Đơn online", len(online), 1_229),
        ("Ngoại lệ online", sum(f["is_exception"] for f in online), 196),
        ("Tiền thiếu online", short(online), 38_267_413),
    ]
    bad = 0
    for name, got, want in checks:
        bad += got != want
        print(f"{'OK  ' if got == want else 'LỆCH'} {name}: {got}" + ("" if got == want else f" (báo cáo ghi {want})"))
    print(f"\n{len(checks) - bad}/{len(checks)} số khớp báo cáo")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
