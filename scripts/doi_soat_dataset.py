"""Đối soát trọn bộ dataset của BTC (2.400 đơn, 40 merchant) và in số kiểm.

Không gọi AI. Kho SQLite tạm nằm trong thư mục làm việc (mặc định thư mục tạm của máy), PII được token hóa
như đường nạp chính. Không ghi gì vào thư mục dataset.

Chạy từ thư mục gốc repo:
    .venv\\Scripts\\python.exe scripts\\doi_soat_dataset.py
    .venv\\Scripts\\python.exe scripts\\doi_soat_dataset.py --data D:\\duong\\dan\\ai-merchant-revenue-assurance
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
os.environ.setdefault("VAR_DIR", tempfile.mkdtemp(prefix="fms-dataset-"))

from app.services.dataset_run import practice_check, run_dataset  # noqa: E402

DEFAULT_DATA = ROOT / "dataset" / "ai-merchant-revenue-assurance"
DEMO = ("ORD-00047", "ORD-00373", "ORD-02186", "ORD-00219", "ORD-00220")


def vnd(n) -> str:
    return "—" if n is None else f"{n:,}".replace(",", ".")


def main() -> int:
    for stream in (sys.stdout, sys.stderr):  # console Windows mặc định cp1252 không in được tiếng Việt
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data", type=Path, default=Path(os.environ.get("DATA_DIR", DEFAULT_DATA)),
                    help="thư mục gói dữ liệu (chứa data/, reference/, practice_set/)")
    ap.add_argument("--work", type=Path, default=Path(os.environ["VAR_DIR"]), help="thư mục kho SQLite tạm")
    a = ap.parse_args()
    if not (a.data / "data" / "sales_orders.csv").exists():
        print(f"Không thấy dataset tại {a.data}. Dùng --data để chỉ đường dẫn.")
        return 2

    run = run_dataset(a.data, a.work)
    f = run.findings
    print(f"Dataset: {a.data}")
    print(f"Ngày chốt 02/12/2026 · {len(f)} đơn · {len(run.summaries)} merchant\n")

    sc = run.status_counts
    print("Trạng thái finding (Sequence Diagram)")
    for k in ("MATCHED", "WAIT", "OPEN", "NEEDS_REVIEW", "DATA_MISSING"):
        print(f"  {k:<13}{sc.get(k, 0):>6}")
    in_transit = sum(x["in_transit_vnd"] for x in f.values())
    print(f"  Tiền đang về (IN_TRANSIT): {vnd(in_transit)} ₫\n")

    pc = practice_check(a.data, f)
    ok = sum(r["ok"] for r in pc)
    print(f"Tập luyện tập: {ok}/{len(pc)} đơn khớp net hợp đồng và ngày payout")
    for r in pc:
        if not r["ok"]:
            print(f"  LỆCH {r['order_id']}: net {r['got_net']} (BTC {r['want_net']}), ngày {r['got_date']} (BTC {r['want_date']})")
    print()

    print(f"{'Mã nguyên nhân':<28}{'Số đơn':>8}{'Exposure (₫)':>16}")
    tot_n = tot_short = tot_excess = 0
    for code, n, e in run.by_code():
        print(f"{code:<28}{n:>8}{vnd(e):>16}")
        tot_n += n
    for x in f.values():
        if x["is_exception"]:
            tot_short += max(x["open_exposure_vnd"], 0)
            tot_excess += min(x["open_exposure_vnd"], 0)
    print(f"{'Tổng ngoại lệ':<28}{tot_n:>8}")
    print(f"  Cửa hàng đang thiếu: {vnd(tot_short)} ₫ · đang giữ thừa: {vnd(tot_excess)} ₫\n")

    print("Ca demo")
    for oid in DEMO:
        x = f[oid]
        print(f"  {oid} {x['merchant_id']} {x['root_cause_code']} [{x['status']}] net {vnd(x['contractual_net_vnd'])}"
              f" · nhận {vnd(x['received_vnd'])} · exposure {vnd(x['open_exposure_vnd'])}"
              f" · payout {x['expected_payout_date'] or '—'} / ân hạn {x['grace_end_date'] or '—'}"
              f" · {x['owner'] or '—'} {x['priority']}")
    return 0 if ok == len(pc) else 1


if __name__ == "__main__":
    raise SystemExit(main())
