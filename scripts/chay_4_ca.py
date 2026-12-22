"""Chạy 4 tình huống demo của đề (mục 7) từ đầu đến cuối, kèm AI thật, rồi xuất báo cáo Markdown.

    python scripts/chay_4_ca.py                 # AI qua Claude API (ANTHROPIC_API_KEY trong .env)
    python scripts/chay_4_ca.py --ai claude-cli # AI qua Claude Code CLI (subscription đang đăng nhập)
    python scripts/chay_4_ca.py --ai mock       # AI giả lập, không tốn lượt, chạy offline
    python scripts/chay_4_ca.py --ai claude-cli --model opus
    python scripts/chay_4_ca.py --data official # chạy trên dataset 2.400 đơn của BTC (dataset/ai-merchant-revenue-assurance)

Mỗi ca in ra: bản ghi đã dùng, cách tính của rule, kết luận, hành động đề xuất, đoạn AI viết
và kết quả kiểm tra của validator. Cuối cùng chạy thêm một lần AI bị cố tình làm sai số tiền
để chứng minh validator chặn và hệ thống rơi về kết quả rule.
Báo cáo: reports/bon-ca-demo.md
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
import time
import uuid
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "reports" / "bon-ca-demo.md"
DATASET = ROOT / "dataset" / "ai-merchant-revenue-assurance"
MERCHANT_VIEWS = [("MCH-018", "u-018-owner"), ("MCH-011", "u-011-owner")]

CASES = [
    dict(title="Tiền có rủi ro", order="ORD-00047", user="u-018-owner",
         ask="Theo dõi tiền COD hãng vận chuyển phải nộp, quyết định đã quá hạn chưa, bao nhiêu tiền, ai xử lý."),
    dict(title="Tiền của khách", order="ORD-00373", user="u-011-owner",
         ask="Kiểm tra capture và refund, shop có đang giữ tiền của khách không, cần làm gì, ai duyệt."),
    dict(title="Không mất, không đòi", order="ORD-02186", user="u-018-owner",
         ask="Đơn sát mốc chốt: là mất tiền hay tiền đang về, shop nên (không) làm gì."),
    dict(title="Ca đội chọn: mã đơn mâu thuẫn (hộ kinh doanh)", order="ORD-00220", user="u-015-acct",
         ask="Thanh toán gắn nhầm đơn: AI điều tra bằng chứng mâu thuẫn, đề xuất gắn lại, không tự sửa sổ.",
         investigate=True),
]


def vnd(n) -> str:
    return "—" if n is None else f"{n:,}".replace(",", ".") + " ₫"


def dmy(iso) -> str:
    return date.fromisoformat(iso).strftime("%d/%m/%Y") if iso else "—"


def main() -> int:
    for stream in (sys.stdout, sys.stderr):  # console Windows mặc định cp1252 không in được tiếng Việt
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:  # noqa: BLE001
            pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--ai", default="anthropic", choices=["anthropic", "claude-cli", "mock"])
    ap.add_argument("--model", default=None, help="model: với anthropic là ANTHROPIC_MODEL (vd. claude-opus-5-5), với claude-cli là sonnet/opus/haiku")
    ap.add_argument("--data", default="fixture", choices=["fixture", "official"],
                    help="fixture: data/fixture tự dựng; official: dataset của BTC")
    args = ap.parse_args()
    global REPORT
    if args.data == "official":
        if not DATASET.exists():
            print(f"Không thấy dataset ở {DATASET}")
            return 2
        os.environ["DATA_SOURCE"], os.environ["DATA_DIR"] = "official", str(DATASET)
        REPORT = ROOT / "reports" / "bon-ca-demo-dataset.md"
    data_label = ("dataset 2.400 đơn của BTC" if args.data == "official"
                  else "`data/fixture/` (tự dựng theo đề, chưa phải dataset chính thức)")
    os.environ["DATABASE_URL"] = ""  # chạy thử thì không ghi vào Supabase
    os.environ["LLM_PROVIDER"] = args.ai
    if args.model:
        os.environ["ANTHROPIC_MODEL" if args.ai == "anthropic" else "CLAUDE_CLI_MODEL"] = args.model
    os.environ.setdefault("VAR_DIR", tempfile.mkdtemp(prefix="fms-4ca-"))
    os.environ.setdefault("DEMO_MODE", "1")
    sys.path.insert(0, str(ROOT / "backend"))

    from fastapi.testclient import TestClient
    from app.api.main import app

    out: list[str] = [f"# Bốn tình huống demo\n\nAI: `{args.ai}`. Dữ liệu: {data_label}. "
                      f"Mốc chốt 02/12/2026 23:59:59.\n"]
    ok_all = True
    with TestClient(app) as c:
        tokens: dict[str, dict] = {}

        def H(user):
            if user not in tokens:
                t = c.post("/api/v1/auth/login", json={"user_id": user}).json()["access_token"]
                tokens[user] = {"Authorization": f"Bearer {t}"}
            return tokens[user]

        def run_ai(agent, oid, user, simulate=None):
            t0 = time.time()
            body = {"order_id": oid} | ({"simulate": simulate} if simulate else {})
            r = c.post(f"/api/v1/ai/{agent}/run", json=body, headers=H(user))
            r.raise_for_status()
            return r.json(), time.time() - t0

        def draft(oid, user):
            """Sơ đồ 3: AI viết bản nháp cho hành động rule đề xuất; qua kiểm tra thì lưu PROPOSED."""
            t0 = time.time()
            r = c.post(f"/api/v1/findings/{oid}/draft", json={},
                       headers=H(user) | {"Idempotency-Key": uuid.uuid4().hex})
            if r.status_code == 201:
                return r.json()["ai_run"], r.json()["action"], time.time() - t0
            if r.status_code == 409:  # ca WAIT / khớp: không có hành động, AI chỉ giải thích
                run, sec = run_ai("advisor", oid, user)
                return run, None, sec
            run_id = r.json().get("ai_run_id")
            runs = c.post("/api/v1/reconcile/order", json={"order_id": oid}, headers=H(user)).json()["ai_runs"]
            return next(x for x in runs if x["run_id"] == run_id), None, time.time() - t0

        for i, case in enumerate(CASES, 1):
            oid, user = case["order"], case["user"]
            print(f"\n[{i}/4] {case['title']} · {oid}")
            d = c.post("/api/v1/reconcile/order", json={"order_id": oid}, headers=H(user)).json()
            f = d["finding"]
            acts = f["recommended_actions"]
            out.append(f"\n## {i}. {case['title']} · {oid} · {f['merchant_id']}\n\n**Đề yêu cầu:** {case['ask']}\n")
            out.append("| | |\n|---|---|")
            rows = [
                ("Kênh / phương thức", f"{f.get('channel')} · {f.get('method')} · {f.get('provider')}"),
                ("Hợp đồng", f.get("contract_id") or "—"),
                ("Phải nhận theo hợp đồng", vnd(f.get("contractual_net_vnd"))),
                ("Đã về", vnd(f.get("received_vnd"))),
                ("Đang về (trong hạn)", vnd(f.get("in_transit_vnd"))),
                ("Rủi ro mở (exposure)", vnd(f.get("open_exposure_vnd"))),
                ("Ngày về dự kiến / hết ân hạn", f"{dmy(f.get('expected_payout_date'))} / {dmy(f.get('grace_end_date'))}"),
                ("Nguyên nhân · ưu tiên · ngoại lệ", f"`{f['root_cause_code']}` · {f.get('priority')} · {'có' if f.get('is_exception') else 'không'}"),
                ("Bản ghi đã dùng", ", ".join(f"`{x}`" for x in f["evidence_refs"])),
            ]
            out += [f"| {k} | {v} |" for k, v in rows]
            if f.get("reasoning"):
                out.append("\n**Cách rule tính:**\n" + "\n".join(f"- {x}" for x in f["reasoning"]))
            if f.get("date_reasoning"):
                out.append("\n**Cách tính ngày:**\n" + "\n".join(f"- {x}" for x in f["date_reasoning"]))
            print(f"  rule: {f['root_cause_code']} exposure={f.get('open_exposure_vnd')} net={f.get('contractual_net_vnd')}")

            if case.get("investigate"):
                inv, sec = run_ai("investigator", oid, user)
                print(f"  investigator: {inv['status']} ({sec:.0f}s)")
                if inv["status"] != "VALID":
                    print("    trượt:", [a["validation"]["errors"] for a in inv.get("attempts", [])], inv.get("blocked_detail") or "",
                          (inv.get("output") or {}).get("status", ""))
                ok_all &= inv["status"] == "VALID"
                out.append(f"\n**AI điều tra** ({inv.get('model')}, {sec:.0f}s): **{inv['status']}**")
                if inv.get("output"):
                    o = inv["output"]
                    out.append(f"\n> {o['summary']}\n\n- Nguyên nhân: `{o['root_cause_code']}`, độ tin cậy {o['confidence']}"
                               f"\n- Đề xuất gắn lại: {o.get('proposed_link')}\n- Cần xem tiếp: {o['next_record_to_check']}")
                    for h in o["hypotheses"]:
                        out.append(f"- Giả thuyết `{h['code']}`: ủng hộ {len(h['supporting'])}, phản bác {len(h['against'])}")

            out.append("\n**Hành động rule đề xuất:**\n")
            for a in acts:
                out.append(f"- `{a['action_type']}` {vnd(a.get('amount_vnd'))} · người làm: {a.get('owner')} · "
                           f"cần {a.get('required_approvals')} người duyệt")
            if not acts:
                out.append("- Không có: tiền còn trong hạn về hoặc đơn đã khớp.")

            adv, saved, sec = draft(oid, user)
            print(f"  advisor: {adv['status']} ({sec:.0f}s)")
            if adv["status"] != "VALID":
                print("    trượt:", [a["validation"]["errors"] for a in adv.get("attempts", [])], adv.get("blocked_detail") or "")
            ok_all &= adv["status"] == "VALID"
            checks = adv["attempts"][-1]["validation"]["checks"] if adv.get("attempts") else []
            out.append(f"\n**AI viết** ({adv.get('model')}, {sec:.0f}s, {len(adv.get('attempts', []))} lần gọi): **{adv['status']}**\n")
            if adv.get("output"):
                out.append("> " + adv["output"]["text"].replace("\n", "\n> "))
                if saved:
                    out.append(f"\nĐã lưu `{saved['action_id']}` trạng thái **{saved['status']}**, người lập `{saved['maker']}`, "
                               f"chờ {saved['required_approvals']} người duyệt. Chưa có gì được gửi đi hay ghi sổ.")
            else:
                out.append(f"> (AI bị chặn: {adv.get('blocked_detail') or adv.get('blocked_output')}. Màn hình chỉ hiện kết quả rule ở trên.)")
            out.append("\nValidator: " + ", ".join(f"{'✔' if ch['ok'] else '✘'} {ch['name']}" for ch in checks))

            if saved:  # đi tiếp sơ đồ 4: người duyệt có tên, không phải người lập
                mch = f["merchant_id"][-3:]
                approvers = [f"u-{mch}-acct", f"u-{mch}-owner"][:saved["required_approvals"]]
                for uid in approvers:
                    r = c.post(f"/api/v1/actions/{saved['action_id']}/approve",
                               json={"approver_id": uid, "decision": "approve", "comment": "Đã xem chứng từ"},
                               headers=H(uid) | {"Idempotency-Key": uuid.uuid4().hex})
                    saved = r.json()
                ok_all &= saved.get("status") == "APPROVED"
                print(f"  duyệt: {' → '.join(approvers)} → {saved.get('status')}")
                out.append(f"\nDuyệt: {' → '.join(f'`{u}`' for u in approvers)} → **{saved.get('status')}** "
                           f"(rule kiểm lại sau chữ ký cuối, ca vẫn mở). App không gửi gì; người làm ngoài app rồi ghi mã tham chiếu.")

        out.append("\n## Hai merchant view\n")
        for mid, uid in MERCHANT_VIEWS:
            m = c.post("/api/v1/reconcile/merchant", json={}, headers=H(uid)).json()
            ch = c.post("/api/v1/channels/recommend", json={}, headers=H(uid)).json()
            s_ = m["summary"]
            print(f"\n[merchant] {mid}: {m.get('status_counts')}")
            out.append(f"### {mid} · {m['merchant'].get('trade_name')}\n")
            out.append(f"Trạng thái đơn: {m.get('status_counts')}. Đang thiếu {vnd(s_.get('shortage_vnd'))}, "
                       f"đang giữ thừa {vnd(s_.get('excess_vnd'))}, đang về {vnd(s_.get('in_transit_vnd'))}.\n")
            out.append("| Kênh | Quyết định | Lý do |\n|---|---|---|")
            for x in ch.get("channels", []):
                out.append(f"| {x.get('channel')} · {x.get('provider')} · {x.get('method')} | {x.get('decision')} | {x.get('rationale')} |")
            for x in ch.get("additions", []):
                out.append(f"| {x.get('option')} | {x.get('decision')} | {x.get('rationale')} |")
            out.append("")

        print("\n[thêm] AI cố tình trích sai số tiền (ORD-00047)")
        bad, sec = run_ai("advisor", "ORD-00047", "u-018-owner", simulate="wrong_amount")
        print(f"  kết quả: {bad['status']}")
        ok_all &= bad["status"] != "VALID"
        failed = [e for a in bad.get("attempts", []) for e in a["validation"]["errors"]]
        out.append(f"\n## Thêm: AI trả sai số tiền thì sao\n\nGọi lại Advisor cho ORD-00047 nhưng cố tình sửa số tiền trong output. "
                   f"Kết quả: **{bad['status']}** sau {len(bad.get('attempts', []))} lần gọi. Kiểm tra trượt: {failed}. "
                   f"Output bị chặn, người dùng chỉ thấy kết quả rule.")

    REPORT.parent.mkdir(exist_ok=True)
    REPORT.write_text("\n".join(out) + "\n", encoding="utf-8")
    print(f"\n{'ĐẠT' if ok_all else 'CÓ CA CHƯA ĐẠT'}. Báo cáo: {REPORT}")
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
