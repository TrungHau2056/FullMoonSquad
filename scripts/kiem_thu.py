"""Chạy kiểm thử và in kết quả dễ đọc.

    python scripts/kiem_thu.py            # chỉ chạy kịch bản dữ liệu (vài giây)
    python scripts/kiem_thu.py --tat-ca   # thêm toàn bộ test backend và test giao diện e2e (~3 phút)

Kết quả in ra màn hình, đồng thời ghi báo cáo HTML ở reports/bao-cao-kiem-thu.html.
Đáp án tính tay nằm ở data/scenarios/kich_ban_kiem_thu.csv (mở bằng Excel được).
"""
from __future__ import annotations

import argparse
import html
import os
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("VAR_DIR", tempfile.mkdtemp(prefix="fms-kiemthu-"))
os.environ["DATABASE_URL"] = ""  # không ghi dữ liệu thử vào Supabase
os.environ["LLM_PROVIDER"] = "mock"  # kịch bản kiểm thử dùng AI giả lập để kết quả lặp lại được
sys.path.insert(0, str(ROOT / "backend"))
for stream in (sys.stdout, sys.stderr):
    try:
        stream.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass

from app import container, scenarios as sc  # noqa: E402

REPORT = ROOT / "reports" / "bao-cao-kiem-thu.html"

# Nhãn tiếng Việt, giống trên web (frontend/src/lib/format.ts), để báo cáo không lộ mã kỹ thuật.
STATE = {"MATCHED": "Đã khớp", "IN_TRANSIT": "Đang về, trong hạn", "SHORTAGE": "Thiếu tiền",
         "CUSTOMER_MONEY": "Tiền của khách", "BOOKKEEPING": "Chỉ sai sổ", "NEEDS_INVESTIGATION": "Cần điều tra",
         "NOT_COLLECTED": "Chưa thu COD", "NO_CAPTURE": "Chưa thanh toán"}
CODE = {"COD_NOT_REMITTED": "Hãng chưa chuyển tiền COD", "PROVIDER_HOLD": "Provider đang giữ tiền",
        "SETTLEMENT_LATE": "Settlement về trễ", "DUPLICATE_CAPTURE": "Thu tiền khách hai lần",
        "CANCEL_NOT_REFUNDED": "Đơn hủy chưa hoàn tiền", "FALSE_PAYMENT_SUCCESS": "POS báo thành công, không có tiền",
        "FEE_OVERCHARGE": "Phí cao hơn hợp đồng", "ORDER_MAPPING_ERROR": "Giao dịch gắn nhầm đơn",
        "FEE_NOT_ACCRUED": "Phí chưa ghi sổ", "TRANSFER_UNMATCHED": "Chuyển khoản chưa gắn đơn",
        "IN_TRANSIT": "Còn trong hạn quyết toán", "NONE": "Không lệch", "INTEREST": "Lãi tiền gửi",
        "OWNER_FUNDS": "Chủ shop tự nạp", "UNLINKED_TRANSFER": "Báo có chờ gắn đơn", "UNKNOWN_CREDIT": "Khoản có chưa rõ"}


def nice(field: str, v: str) -> str:
    if v == "trống":
        return "Không có"
    if field == "ma_nguyen_nhan":
        return CODE.get(v, v)
    if field == "tinh_trang":
        return STATE.get(v, v)
    if field == "uu_tien":
        return {"WAIT": "Chờ"}.get(v, v)
    if field == "qua_han_ngay":
        return "Không trễ" if v == "0" else f"{v} ngày"
    return v

PY = sys.executable


def run_cmd(title: str, cmd: list[str], cwd: Path) -> dict:
    print(f"\n{title}: đang chạy ...", flush=True)
    t0 = datetime.now()
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    env.pop("VAR_DIR", None)
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    tail = [ln for ln in (p.stdout + p.stderr).strip().splitlines() if ln.strip()][-1:] or ["(không có output)"]
    ok = p.returncode == 0
    secs = (datetime.now() - t0).seconds
    print(f"{title}: {'Đạt' if ok else 'Trượt'} ({tail[0].strip('= ')}, {secs} giây)")
    if not ok:
        print("\n".join((p.stdout + p.stderr).splitlines()[-30:]))
    return dict(title=title, ok=ok, line=tail[0].strip("= "), secs=secs)


def print_scenarios(results: list[dict]) -> None:
    group = None
    for r in results:
        if r["group"] != group:
            group = r["group"]
            print(f"\n{group}")
        mark = "✓" if r["ok"] else "✗"
        print(f"  {mark} {r['id']}  {r['title']}  ({r['target']})")
        if not r["found"]:
            print(f"      không tìm thấy {r['target']} trong dữ liệu")
        for c in r["checks"]:
            if not c["ok"]:
                print(f"      {c['label']}: mong đợi {nice(c['field'], c['expected'])}, thực tế {nice(c['field'], c['actual'])}")


def write_report(results: list[dict], summ: dict, analysis: dict, extra: list[dict]) -> None:
    e = html.escape
    rows = []
    group = None
    for r in results:
        if r["group"] != group:
            group = r["group"]
            g = next(x for x in summ["groups"] if x["group"] == group)
            rows.append(f'<h2>{e(group)} <span class="muted">{g["passed"]}/{g["total"]}</span></h2>')
        checks = "".join(
            f'<tr class="{"" if c["ok"] else "bad"}"><td>{e(c["label"])}</td><td>{e(nice(c["field"], c["expected"]))}</td>'
            f'<td>{e(nice(c["field"], c["actual"]))}</td><td>{"Khớp" if c["ok"] else "Lệch"}</td></tr>' for c in r["checks"])
        rows.append(f'''
<details class="case {'ok' if r['ok'] else 'fail'}" {'' if r['ok'] else 'open'}>
  <summary><span class="dot"></span><b>{e(r['id'])}</b> {e(r['title'])}
    <span class="muted">{e(r['merchant_id'])}, {e(r['target'])}</span></summary>
  <p><b>Dữ liệu:</b> {e(r['data'])}</p>
  {'<p class="badtext">Không tìm thấy đối tượng này trong dữ liệu.</p>' if not r['found'] else ''}
  <table><tr><th>Kiểm</th><th>Đáp án tính tay</th><th>Hệ thống ra</th><th></th></tr>{checks}</table>
  <p class="muted"><b>Vì sao:</b> {e(r['explanation'])}</p>
</details>''')
    extra_html = "".join(
        f'<li class="{"ok" if x["ok"] else "fail"}"><span class="dot"></span>{e(x["title"])}: '
        f'{"Đạt" if x["ok"] else "Trượt"} <span class="muted">({e(x["line"])})</span></li>' for x in extra)
    if analysis["status"] == "skipped":
        ana = f'<p class="muted">Bỏ qua: {e(analysis["reason"])}</p>'
    else:
        ana = "<table><tr><th>Mã</th><th>Đội phân tích</th><th>Hệ thống</th></tr>" + "".join(
            f'<tr class="{"" if a["ok"] else "bad"}"><td>{e(a["code"])}</td><td>{a["team"]}</td><td>{a["ours"]}</td></tr>'
            for a in analysis["rows"]) + "</table>"
    ok_all = summ["passed"] == summ["total"] and all(x["ok"] for x in extra)
    page = f'''<!doctype html><html lang="vi"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Báo cáo kiểm thử</title>
<style>
body{{font-family:"Be Vietnam Pro",system-ui,sans-serif;background:#F3F5F4;color:#16201C;max-width:960px;margin:0 auto;padding:32px 16px;line-height:1.5}}
h1{{font-size:30px;margin:0 0 4px}} h2{{font-size:18px;margin:28px 0 8px}} .muted{{color:#5A6A63;font-weight:400}}
.big{{font-size:44px;font-weight:700;font-variant-numeric:tabular-nums;color:{'#1E5B47' if ok_all else '#B3261E'}}}
.case{{background:#fff;border:1px solid #DDE3E0;border-radius:8px;margin:6px 0;padding:8px 14px}}
.case summary{{cursor:pointer;list-style:none}} .case summary::-webkit-details-marker{{display:none}}
.dot{{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:8px;background:#1E5B47}}
.fail .dot{{background:#B3261E}} .fail{{border-color:#B3261E}}
table{{border-collapse:collapse;width:100%;font-size:14px;font-variant-numeric:tabular-nums;margin:8px 0}}
th,td{{text-align:left;padding:4px 8px;border-bottom:1px solid #EEF1EF}} th{{color:#5A6A63;font-weight:500}}
tr.bad td{{color:#B3261E;font-weight:600}} .badtext{{color:#B3261E}} ul{{padding:0;list-style:none}} li{{margin:4px 0}}
</style>
<h1>Báo cáo kiểm thử</h1>
<p class="muted">Chạy lúc {datetime.now():%H:%M %d/%m/%Y}. Dữ liệu: {'fixture của prototype' if sc.is_fixture() else 'dataset của đề'}.
Ngày chốt 02/12/2026.</p>
<p><span class="big">{summ['passed']}/{summ['total']}</span> <span class="muted">kịch bản khớp đáp án tính tay</span></p>
{f'<h2>Các bộ test khác</h2><ul>{extra_html}</ul>' if extra else ''}
<h2>Đối chiếu với phân tích của đội</h2>{ana}
{''.join(rows)}
</html>'''
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(page, encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description="Chạy kiểm thử và in kết quả dễ đọc.")
    ap.add_argument("--tat-ca", action="store_true", help="chạy thêm toàn bộ test backend và test giao diện e2e")
    args = ap.parse_args()

    print("Kịch bản dữ liệu: nạp fixture và chạy rule engine ...")
    c = container.build(reset=True)
    results = sc.run_all(c.conn)
    summ = sc.summary(results)
    print_scenarios(results)
    analysis = sc.analysis_check(c.conn)
    print(f"\nĐối chiếu với phân tích của đội: "
          f"{'bỏ qua. ' + analysis['reason'] if analysis['status'] == 'skipped' else analysis['status']}")

    extra = []
    if args.tat_ca:
        extra.append(run_cmd("Test backend (pytest)", [PY, "-m", "pytest", "-q"], ROOT / "backend"))
        if (ROOT / "frontend" / "e2e" / "test_e2e.py").exists():
            extra.append(run_cmd("Test giao diện e2e (Playwright)", [PY, "-m", "pytest", "-q", "frontend/e2e/test_e2e.py"], ROOT))

    write_report(results, summ, analysis, extra)
    ok = summ["passed"] == summ["total"] and all(x["ok"] for x in extra)
    print(f"\nKết quả: {summ['passed']}/{summ['total']} kịch bản khớp"
          + "".join(f"; {x['title']} {'đạt' if x['ok'] else 'trượt'}" for x in extra))
    print(f"Báo cáo: {REPORT}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
