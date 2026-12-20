"""Đo tải trên máy: một tiến trình uvicorn, kho Postgres cục bộ (hoặc SQLite). Không đo web thật, không gọi AI.

    python scripts/do_tai.py                                                        # SQLite
    python scripts/do_tai.py --db postgresql://postgres:x@127.0.0.1:55432/postgres  # Postgres trong Docker, SẼ XÓA schema fms ở đó

Mỗi loại request chạy ở 1, 10 và 50 người dùng cùng lúc. In số request mỗi giây, độ trễ, tỷ lệ lỗi. Ghi reports/do-tai.md.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
PORT = 8199
BASE = f"http://127.0.0.1:{PORT}/api/v1"
CSV = "Ngày giao dịch,Số tiền vào,Số tiền ra,Nội dung,Mã giao dịch\n01/12/2026,418.460,,JNT TRA COD ORD-00047,FT1\n"


def cases():
    import base64
    body = dict(filename="sk.csv", content_base64=base64.b64encode(CSV.encode()).decode())
    key = lambda: {"Idempotency-Key": uuid.uuid4().hex}  # noqa: E731
    return [("Tổng quan", lambda c, h: c.get("/overview", headers=h)),
            ("Danh sách đơn", lambda c, h: c.get("/findings?limit=50", headers=h)),
            ("Chi tiết một đơn", lambda c, h: c.get("/findings/ORD-00047", headers=h)),
            ("Xem trước file nhập", lambda c, h: c.post("/sources/bank/uploads", json=body, headers=h)),
            ("Đối soát lại (ghi)", lambda c, h: c.post("/runs", json=dict(date_from="2026-09-01", date_to="2026-12-02", scope="ALL"), headers=h | key()))]


def measure(call, users: int, seconds: float, headers: dict) -> dict:
    ms, bad, lock = [], [], threading.Lock()
    clients = [httpx.Client(base_url=BASE, timeout=60, verify=False) for _ in range(users)]  # tạo trước, không tính vào thời gian đo
    stop = time.perf_counter() + seconds

    def user(c):
        with c:
            while time.perf_counter() < stop:
                t = time.perf_counter()
                try:
                    code = call(c, headers).status_code
                except httpx.HTTPError as e:
                    code = type(e).__name__
                with lock:
                    ms.append((time.perf_counter() - t) * 1000)
                    if code not in (200, 201):
                        bad.append(code)
    start = time.perf_counter()
    ts = [threading.Thread(target=user, args=(c,)) for c in clients]
    [t.start() for t in ts]
    [t.join() for t in ts]
    took = time.perf_counter() - start
    ms.sort()
    return dict(n=len(ms), rps=len(ms) / took, p50=ms[len(ms) // 2], p95=ms[min(len(ms) - 1, int(len(ms) * .95))], bad=len(bad), codes=sorted(set(map(str, bad))))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="")
    ap.add_argument("--seconds", type=float, default=5)
    a = ap.parse_args()
    if a.db:
        import psycopg
        if psycopg.conninfo.conninfo_to_dict(a.db).get("host") not in ("127.0.0.1", "localhost"):
            raise SystemExit("Chỉ đo trên Postgres ở máy này")
        with psycopg.connect(a.db, autocommit=True) as c:
            c.execute("DROP SCHEMA IF EXISTS fms CASCADE")
    env = os.environ | dict(DATABASE_URL=a.db, LLM_PROVIDER="mock", VAR_DIR=tempfile.mkdtemp(prefix="fms-tai-"), PARTNER_SIM="1", DATA_SOURCE="partner-sim",
                            DATA_DIR=str(ROOT / "dataset" / "ai-merchant-revenue-assurance"))
    srv = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.api.main:app", "--port", str(PORT), "--no-access-log"], cwd=ROOT / "backend",
                           env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(240):
            try:
                if httpx.get(BASE + "/health", timeout=2).status_code == 200:
                    break
            except httpx.HTTPError:
                time.sleep(.5)
        token = httpx.post(BASE + "/auth/login", json=dict(user_id="u-018-acct")).json()["access_token"]
        h = {"Authorization": f"Bearer {token}"}
        store = httpx.get(BASE + "/system").json()["state_store"]
        rows = [f"Kho: {store}. Một tiến trình uvicorn, mỗi ô chạy {a.seconds:g} giây.", "", "| Request | Người dùng cùng lúc | Request/giây | Trễ giữa (ms) | Trễ p95 (ms) | Lỗi |", "|---|---:|---:|---:|---:|---:|"]
        for name, call in cases():
            for users in (1, 10, 50):
                r = measure(call, users, a.seconds, h)
                rows.append(f"| {name} | {users} | {r['rps']:.0f} | {r['p50']:.0f} | {r['p95']:.0f} | {r['bad']}/{r['n']}{' ' + ','.join(r['codes']) if r['bad'] else ''} |")
                print(rows[-1], flush=True)
    finally:
        srv.terminate()
        srv.wait()
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports" / "do-tai.md").write_text("\n".join(rows) + "\n", encoding="utf-8")
    print("\n" + rows[0])
    return 0


if __name__ == "__main__":
    sys.exit(main())
