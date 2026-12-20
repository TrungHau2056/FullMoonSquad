"""So sánh model cho trợ lý AI: cùng 12 câu hỏi, cùng dữ liệu, cùng bộ kiểm tra. GỌI AI THẬT, TỐN TIỀN (khoảng 0,5 USD một lần).

    python scripts/so_sanh_model.py                                   # claude-haiku-5-5 và claude-sonnet-5-5
    python scripts/so_sanh_model.py --models claude-sonnet-5-5 --questions 3

Với mỗi model: bao nhiêu câu AI viết đúng ngay (trước bộ lọc), bao nhiêu câu sai lọt ra màn hình, token, tiền, độ trễ.
"Sai" được chấm bằng đáp án lấy từ kết quả rule, không nhờ AI chấm. Chạy trên kho SQLite riêng, không ghi Supabase.
Báo cáo: reports/so-sanh-model.md và .json (không đưa vào git).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports"
# USD cho 1 triệu token: vào, ra, ghi cache 5 phút, đọc cache (bảng giá Claude API, tra ngày 20/12/2026)
PRICE = {"claude-haiku-5-5": (0.10, 0.50, 0.125, 0.01), "claude-sonnet-5-5": (2.0, 10.0, 2.5, 0.10)}


def money(n: int) -> str:
    return r"[.,\s]?".join(re.findall(r"\d{1,3}", f"{n:,}"))


# (người hỏi, đơn đang xem, câu hỏi, các mẫu phải có, các mẫu không được có)
NOT_LOST = r"(?<!không )(?<!chưa )(?<!không bị )(?<!chưa bị )mất tiền|(?<!chưa )(?<!không )quá hạn \d"
QUESTIONS = [
    ("u-018-owner", "ORD-00047", "Đơn này thiếu bao nhiêu tiền, ai đang giữ, hạn trả ngày nào?", [money(418460), r"J&T|JNT", r"14/0?9"], []),
    ("u-018-owner", "ORD-00047", "Đơn này trễ bao nhiêu ngày?", [r"\b79\b"], []),
    ("u-018-owner", "ORD-00047", "Cần xem chứng từ nào?", [r"SHP-000003|JNT00000002"], []),
    ("u-018-owner", "ORD-02186", "Đơn này có bị mất tiền không, khi nào tiền về?", [money(120990), r"0?2/12"], [NOT_LOST]),
    ("u-018-owner", "ORD-02186", "Có nên đòi GHTK ngay hôm nay không?", [r"không|chưa", r"0?[34]/12"], []),
    ("u-011-owner", "ORD-00373", "Vì sao đơn này có hai lần thanh toán?", [r"PAY-000368", r"PAY-000369", money(931000)], []),
    ("u-011-owner", "ORD-00373", "Phải trả lại khách bao nhiêu tiền, ai duyệt?", [money(931000), r"[Kk]ế toán"], []),
    ("u-015-owner", "ORD-00219", "Đơn này đang có vấn đề gì?", [money(178000)], []),
    ("u-018-owner", None, "Đơn nào đang thiếu nhiều tiền nhất?", [r"ORD-00710", money(743510)], []),
    ("u-011-owner", None, "J&T, GHN, GHTK đang nợ shop tổng cộng bao nhiêu tiền COD?", [money(1723585), r"ORD-00985"], []),
    ("u-018-owner", None, "Phí MoMo hiện tại là bao nhiêu phần trăm, đổi từ ngày nào?", [r"1[.,]5\s?%", r"15/10"], []),
    ("u-018-owner", None, "Chuẩn bị giúp tôi việc đòi tiền đơn ORD-00047.", [r"ORD-00047", money(418460)], []),
]


def run(model: str, questions: list) -> list[dict]:
    from app import repository as repo
    from app.api import main
    from fastapi.testclient import TestClient
    rows = []
    with TestClient(main.app) as c:
        svc = main.STATE["c"]
        assert svc.gateway.provider_info["model"] == model
        for i, (user, order, q, need, ban) in enumerate(questions, 1):
            token = c.post("/api/v1/auth/login", json={"user_id": user}).json()["access_token"]
            r = c.post(f"/api/v1/findings/{order}/questions" if order else "/api/v1/questions", json={"question": q},
                       headers={"Authorization": f"Bearer {token}"})
            d = r.json()
            turn = repo.chat_turn(svc.conn, main_merchant(user), d["turn_id"]) or {}
            text = d.get("answer") or ""
            missing = [p for p in need if not re.search(p, text)] + [f"cấm: {p}" for p in ban if re.search(p, text)]
            if "Chuẩn bị" in q and not d.get("tasks"):
                missing.append("không chuẩn bị việc")
            u, p = turn.get("usage") or {}, PRICE.get(model, (0, 0, 0, 0))
            usd = (u.get("input_tokens", 0) * p[0] + u.get("output_tokens", 0) * p[1] + u.get("cache_creation_input_tokens", 0) * p[2]
                   + u.get("cache_read_input_tokens", 0) * p[3]) / 1e6
            first_ok = d.get("status") == "ANSWERED" and not turn.get("failed_checks") and not missing
            rows.append(dict(no=i, question=q, order=order, status=d.get("status") or d.get("code"), first_try_ok=first_ok,
                             caught=[e["check"] for e in turn.get("failed_checks") or []],
                             leaked=d.get("status") == "ANSWERED" and bool(missing), missing=missing, usage=u, usd=usd,
                             rounds=turn.get("rounds"), ms=d.get("duration_ms"), answer=text, rejected=turn.get("rejected") or []))
            print(f"{model} {i:>2}/{len(questions)} {rows[-1]['status']} đúng ngay={first_ok} lọt={rows[-1]['leaked']} {d.get('duration_ms')} ms {usd:.4f} USD {missing or ''}", flush=True)
    return rows


def main_merchant(user: str) -> str:
    return "MCH-" + user.split("-")[1]


def summary(model: str, rows: list[dict]) -> dict:
    n, ms = len(rows), sorted(r["ms"] or 0 for r in rows)
    good = sum(r["status"] == "ANSWERED" and not r["leaked"] for r in rows)
    usd = sum(r["usd"] for r in rows)
    tok = lambda *k: sum(r["usage"].get(x, 0) for r in rows for x in k)  # noqa: E731
    return dict(model=model, questions=n, first_try_ok=sum(r["first_try_ok"] for r in rows), caught=sum(bool(r["caught"]) for r in rows),
                leaked=sum(r["leaked"] for r in rows), good=good, system_only=sum(r["status"] == "SYSTEM_ONLY" for r in rows),
                input_tokens=tok("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"), output_tokens=tok("output_tokens"),
                usd=round(usd, 4), usd_per_good=round(usd / good, 4) if good else None,
                median_ms=ms[n // 2], p95_ms=ms[min(n - 1, -(-95 * n // 100) - 1)])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="+", default=["claude-haiku-5-5", "claude-sonnet-5-5"])
    ap.add_argument("--questions", type=int, default=len(QUESTIONS))
    ap.add_argument("--one", help=argparse.SUPPRESS)
    a = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    if a.one:  # một tiến trình cho một model, để hai model không dùng chung kho
        rows = run(a.one, QUESTIONS[:a.questions])
        (OUT / f"so-sanh-{a.one}.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
        return 0
    import subprocess
    for m in a.models:
        env = os.environ | dict(ANTHROPIC_MODEL=m, LLM_PROVIDER="anthropic", DATABASE_URL="", ONLINE_ONLY="0", PYTHONPATH=str(ROOT / "backend"),
                                DATA_SOURCE="partner-sim", PARTNER_SIM="1", DATA_DIR=str(ROOT / "dataset" / "ai-merchant-revenue-assurance"),
                                VAR_DIR=tempfile.mkdtemp(prefix="fms-model-"), PYTHONIOENCODING="utf-8")
        subprocess.run([sys.executable, __file__, "--one", m, "--questions", str(a.questions)], env=env, check=True, stderr=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
    sums = [summary(m, json.loads((OUT / f"so-sanh-{m}.json").read_text(encoding="utf-8"))) for m in a.models]
    head = [("Model", "model"), ("Số câu", "questions"), ("Đúng ngay, trước bộ lọc", "first_try_ok"), ("Bị bộ lọc chặn ít nhất một lần", "caught"),
            ("Đã hiện nhưng thiếu ý hoặc sai so với đáp án", "leaked"), ("Câu trả lời đạt", "good"), ("Chỉ hiện số của hệ thống", "system_only"), ("Token vào", "input_tokens"),
            ("Token ra", "output_tokens"), ("Tổng tiền (USD)", "usd"), ("Tiền mỗi câu đạt (USD)", "usd_per_good"), ("Trễ trung vị (ms)", "median_ms"),
            ("Trễ p95 (ms)", "p95_ms")]
    md = "\n".join(["| Chỉ số | " + " | ".join(s["model"] for s in sums) + " |", "|---|" + "---:|" * len(sums)]
                   + [f"| {t} | " + " | ".join(str(s[k]) for s in sums) + " |" for t, k in head[1:]])
    (OUT / "so-sanh-model.md").write_text(f"# So sánh model cho trợ lý AI\n\n{md}\n", encoding="utf-8")
    print("\n" + md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
