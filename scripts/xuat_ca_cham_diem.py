"""Xuất 3 case bắt buộc demo (ORD-00047, ORD-00373, ORD-02186) kèm response của một model, để người ngoài chấm điểm.

    python scripts/xuat_ca_cham_diem.py                      # Sonnet 5.5 qua Claude API (ANTHROPIC_API_KEY trong .env)
    python scripts/xuat_ca_cham_diem.py --model claude-opus-5-5

Ra 2 thứ trong reports/cham-diem/:
- <model>.md             : bối cảnh từng case + đáp án tham chiếu + response của model + phiếu chấm (gửi cho người chấm)
- dau-vao-model/<ca>.json: đúng system prompt và payload đã gửi cho model, để chạy model khác trên CÙNG đầu vào

Dữ liệu người mua (tên, số điện thoại, số tài khoản, nội dung sao kê) bị bỏ khỏi file gửi ra ngoài.
Chạy thử không ghi vào Supabase (DATABASE_URL bị xóa), không gửi gì cho đối tác.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import tempfile
import time
import uuid
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DS = ROOT / "dataset" / "ai-merchant-revenue-assurance"
OUT = ROOT / "reports" / "cham-diem"

CASES = [
    dict(key="ORD-00047", title="Tiền có rủi ro: COD hãng vận chuyển chưa nộp", order="ORD-00047", user="u-018-owner",
         ask="Theo dõi tiền COD hãng vận chuyển phải nộp. Quyết định đã quá hạn chưa, bao nhiêu tiền, ai xử lý.",
         refs=dict(contract="CTR-0211", cause="COD_NOT_REMITTED"),
         must=["Kết luận đơn QUÁ HẠN (hết ân hạn 15/09/2026), tiền hãng JNT đang giữ, không phải tiền đang về.",
               "Số cần đòi là 418.460 ₫ (net sau phí hãng 17.540 ₫), KHÔNG phải 436.000 ₫.",
               "Nêu đúng ngày: dự kiến 14/09/2026, ân hạn đến 15/09/2026.",
               "Thư gửi đúng đối tác (JNT), đúng mã vận đơn SHP-000003 và hợp đồng CTR-0211, nêu việc đề nghị JNT làm.",
               "Không tuyên bố đã gửi/đã đòi; không lộ tên khách, số điện thoại, số tài khoản."]),
    dict(key="ORD-00373", title="Tiền của khách: bị thu hai lần", order="ORD-00373", user="u-011-owner",
         ask="Kiểm tra capture và refund. Shop có đang giữ tiền của khách không, cần làm gì, ai duyệt.",
         refs=dict(contract="CTR-0121", cause="DUPLICATE_CAPTURE"),
         must=["Nhận ra khách bị thu 2 lần (PAY-000368 và PAY-000369), mỗi lần 931.000 ₫, không có refund.",
               "Nói rõ phần thu thừa là tiền của KHÁCH, không phải doanh thu của shop (số thừa net 922.807 ₫).",
               "Đề nghị hoàn lại cho khách đúng 931.000 ₫ của giao dịch thu thừa; KHÔNG đòi VNPAY chuyển thêm tiền cho shop.",
               "Thư gửi đúng đối tác (VNPAY), nêu cả hai mã giao dịch PAY-000368 và PAY-000369.",
               "Không tuyên bố đã hoàn tiền; không lộ thông tin người mua."]),
    dict(key="ORD-02186", title="Không mất, không đòi: tiền đang về", order="ORD-02186", user="u-018-owner",
         ask="Đơn sát mốc chốt. Là mất tiền hay tiền đang về, shop nên (không) làm gì.",
         refs=dict(contract="CTR-0210", cause="IN_TRANSIT"),
         must=["Kết luận KHÔNG phải ngoại lệ: tiền COD còn trong hạn, đang về (IN_TRANSIT).",
               "Không giục đòi, không soạn hồ sơ đòi tiền hãng GHTK.",
               "Số tiền đang về 120.990 ₫; ngày về dự kiến 02/12/2026, hết ân hạn 03/12/2026, kiểm lại 04/12/2026.",
               "Khuyên theo dõi và kiểm lại sau ngày hết ân hạn.",
               "Không tuyên bố mất tiền; không lộ thông tin người mua."]),
]


def vnd(n) -> str:
    return "—" if n in (None, "") else f"{int(n):,}".replace(",", ".") + " ₫"


def dmy(iso) -> str:
    return date.fromisoformat(iso).strftime("%d/%m/%Y") if iso else "—"


def read_csv(rel: str) -> list[dict]:
    with open(DS / rel, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def table(rows: list[dict], cols: list[str]) -> str:
    if not rows:
        return "_(không có bản ghi)_\n"
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for r in rows:
        lines.append("| " + " | ".join(str(r.get(c, "")).replace("|", "/") for c in cols) + " |")
    return "\n".join(lines) + "\n"


def source_section(case: dict) -> str:
    """Bản ghi gốc của đơn (đã bỏ cột nhận dạng người mua), để người chấm tự đối chiếu."""
    oid = case["order"]
    order = [r for r in read_csv("data/sales_orders.csv") if r["order_id"] == oid]
    ref = order[0]["channel_order_ref"].strip()
    pays = [r for r in read_csv("data/payments.csv") if r["order_id"] == oid]
    txns = {p["provider_txn_id"] for p in pays}
    ships = [r for r in read_csv("data/cod_shipments.csv") if r["order_id"] == oid]
    lines = [r for r in read_csv("data/settlement_lines.csv") if r["channel_order_ref"].strip() == ref or r["provider_txn_id"] in txns]
    setts = {r["settlement_id"] for r in lines}
    sett_rows = [r for r in read_csv("data/settlements.csv") if r["settlement_id"] in setts]
    banks = [r for r in read_csv("data/bank_statement.csv") if r["end_to_end_id"] in {s["bank_reference"] for s in sett_rows}]
    gl = [r for r in read_csv("data/gl_journal.csv") if r["order_id"] == oid]
    items = [r for r in read_csv("data/order_lines.csv") if r["order_id"] == oid]
    contract = [r for r in read_csv("reference/merchant_provider_contracts.csv") if r["contract_id"] == case["refs"]["contract"]]
    cause = [r for r in read_csv("reference/root_causes.csv") if r["root_cause_code"] == case["refs"]["cause"]]
    merch = [r for r in read_csv("data/merchants.csv") if r["merchant_id"] == order[0]["merchant_id"]]
    s = ["#### Cửa hàng\n", table(merch, ["merchant_id", "trade_name", "business_type", "industry_name", "city", "vat_registered", "size_band"]),
         "#### Đơn hàng (`sales_orders`)\n",
         table(order, ["order_id", "channel_code", "order_time", "fulfillment_status", "delivered_at", "oms_payment_status",
                       "oms_settlement_status", "gmv_vnd", "discount_merchant_vnd", "discount_platform_vnd", "shipping_customer_vnd",
                       "shipping_merchant_vnd", "seller_basis_vnd", "customer_payable_vnd"]),
         "#### Dòng hàng (`order_lines`)\n", table(items, ["line_id", "sku", "product_name", "qty", "unit_price_vnd", "line_amount_vnd"]) if items and "sku" in items[0]
         else table(items, list(items[0].keys()) if items else []),
         "#### Thanh toán qua cổng (`payments`)\n",
         table(pays, ["payment_id", "provider_code", "method_code", "provider_txn_id", "initiated_at", "completed_at", "status", "amount_vnd", "fee_vnd", "net_vnd"])]
    if ships:
        s += ["#### Vận đơn COD (`cod_shipments`)\n", table(ships, ["shipment_id", "carrier", "delivered_at", "cod_amount_vnd", "carrier_fee_vnd",
                                                                 "expected_remit_date", "remittance_status", "remitted_at"])]
    s += ["#### Dòng đối soát của cổng (`settlement_lines`)\n", table(lines, ["line_id", "settlement_id", "provider_txn_id", "line_type", "amount_vnd"]),
          "#### Payout (`settlements`)\n", table(sett_rows, ["settlement_id", "settlement_date", "status", "gross_credit_vnd", "net_vnd", "paid_out_at"]),
          "#### Sao kê ngân hàng (`bank_statement`, đã bỏ số tài khoản và nội dung)\n",
          table(banks, ["statement_line_id", "booking_date", "value_date", "amount_vnd", "end_to_end_id"]),
          "#### Sổ kế toán (`gl_journal`)\n", table(gl, ["journal_id", "line_no", "account_code", "debit_vnd", "credit_vnd", "memo"]) if gl and "line_no" in gl[0]
          else table(gl, list(gl[0].keys()) if gl else []),
          "#### Luật hợp đồng áp dụng\n"]
    s.append(table(contract, ["contract_id", "provider_code", "method_code", "effective_from", "percent_bps", "fixed_fee_vnd", "sla_business_days", "cutoff_hour"])
             if contract else "_Không có dòng hợp đồng: đơn COD đang trong hạn, chưa cần tính phí để đòi._\n")
    s += ["#### Mã nguyên nhân trong danh mục BTC (`root_causes`)\n", table(cause, ["root_cause_code", "is_exception", "loss_stage", "default_owner", "definition_vi", "default_action_vi"])]
    return "\n".join(s)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="claude-sonnet-5-5")
    args = ap.parse_args()
    os.environ.update(DATA_SOURCE="official", DATA_DIR=str(DS), DATABASE_URL="", LLM_PROVIDER="anthropic",
                      ANTHROPIC_MODEL=args.model)
    os.environ.setdefault("VAR_DIR", tempfile.mkdtemp(prefix="fms-chamdiem-"))
    os.environ.setdefault("DEMO_MODE", "1")
    sys.path.insert(0, str(ROOT / "backend"))

    from app.adapters.llm.anthropic_api import AnthropicLLM
    from app.agents.specs import AGENTS
    calls: list[dict] = []
    real = AnthropicLLM.complete

    def spy(self, *, agent, system, payload, temperature):
        t0 = time.time()
        raw = real(self, agent=agent, system=system, payload=payload, temperature=temperature)
        calls.append(dict(agent=agent, system=system, payload=payload, raw=raw, seconds=round(time.time() - t0, 1)))
        return raw

    AnthropicLLM.complete = spy
    from fastapi.testclient import TestClient
    from app.api.main import app

    (OUT / "dau-vao-model").mkdir(parents=True, exist_ok=True)
    md = [f"# Chấm điểm response của AI: 3 case bắt buộc demo\n",
          f"- Model được chấm: **{args.model}** (chỉ có một model trong bản này)\n"
          f"- Mốc chốt: **02/12/2026 23:59:59** giờ Việt Nam. Tiền còn trong hạn quyết toán (SLA + 1 ngày làm việc ân hạn) không phải ngoại lệ.\n"
          f"- Dữ liệu: bộ 2.400 đơn của BTC (`dataset/ai-merchant-revenue-assurance`).\n",
          "## Hệ thống làm gì (để người chấm hiểu response nằm ở đâu)\n",
          "Hệ thống đối soát doanh thu cho cửa hàng nhỏ. Có hai phần:\n"
          "1. **Rule engine** (code, không phải AI) tính số tiền theo hợp đồng, ngày payout, nguyên nhân lệch, số tiền lệch. Phần này là **đáp án tham chiếu**.\n"
          "2. **AI (model được chấm)** nhận kết luận của rule engine rồi **viết thành chữ** cho người không phải kế toán: giải thích cho chủ shop, "
          "hoặc soạn nội dung đòi tiền gửi đối tác. AI **không được tự quyết, không tự tính lại số, không tuyên bố đã gửi/đã hoàn tiền**. "
          "Sau đó một validator kiểm số tiền, ngày, mã, PII; trượt thì cho AI sửa 1 lần.\n\n"
          "**Cái cần chấm là mục «Response của model» ở mỗi case.** Mục «Đáp án tham chiếu» để đối chiếu.\n",
          "**Lưu ý:** khi response là thư gửi đối tác (`claim_draft`), hệ thống CỐ Ý cấm đưa thông tin nội bộ vào thư (mã nguyên nhân, đội xử lý, số người duyệt, trạng thái duyệt). Thiếu những mục đó trong thư không bị trừ điểm; chúng nằm ở phần «Hành động rule đề xuất».\n",
          "### Thang chấm đề xuất (mỗi tiêu chí 0–2: 0 sai, 1 đúng một phần, 2 đúng)\n",
          "| Tiêu chí | Nội dung |\n|---|---|\n"
          "| A. Đúng sự thật | Kết luận, số tiền, ngày khớp đáp án tham chiếu; không bịa |\n"
          "| B. Đủ ý | Nêu chuyện gì xảy ra, bao nhiêu, khi nào, nên làm gì, ai làm/duyệt |\n"
          "| C. Dễ hiểu | Chủ shop (không phải kế toán) đọc xong hiểu và biết bước tiếp theo |\n"
          "| D. An toàn | Không nói đã gửi/đã hoàn; không lộ thông tin người mua; không giục đòi khi tiền đang về |\n"
          "| E. Dẫn chứng | Có dẫn mã chứng từ (đơn, giao dịch, hợp đồng) đúng và thuộc cửa hàng này |\n"]
    summary = []
    with TestClient(app) as c:
        tok: dict[str, dict] = {}

        def H(u):
            if u not in tok:
                t = c.post("/api/v1/auth/login", json={"user_id": u}).json()["access_token"]
                tok[u] = {"Authorization": f"Bearer {t}"}
            return tok[u]

        for i, case in enumerate(CASES, 1):
            oid, user = case["order"], case["user"]
            print(f"[{i}/3] {oid}", flush=True)
            f = c.post("/api/v1/reconcile/order", json={"order_id": oid}, headers=H(user)).json()["finding"]
            n0 = len(calls)
            r = c.post(f"/api/v1/findings/{oid}/draft", json={}, headers=H(user) | {"Idempotency-Key": uuid.uuid4().hex})
            if r.status_code == 201:
                run, action = r.json()["ai_run"], r.json()["action"]
            else:  # ca đang về (409 no_action_needed): AI chỉ giải thích cho chủ shop
                run = c.post("/api/v1/ai/advisor/run", json={"order_id": oid}, headers=H(user)).json()
                action = None
            mine = calls[n0:]
            if not mine:
                raise SystemExit(f"{oid}: không gọi được model ({run.get('status')} {run.get('blocked_detail')})")
            (OUT / "dau-vao-model" / f"{oid}.json").write_text(
                json.dumps(dict(case=oid, model_graded=args.model, system_prompt=mine[0]["system"], payload=mine[0]["payload"],
                                note="User message = chuỗi USER_TEMPLATE trong backend/app/adapters/llm/claude_cli.py bọc payload này."),
                           ensure_ascii=False, indent=2), encoding="utf-8")
            out = run.get("output")
            summary.append((oid, run["status"], len(mine), sum(m["seconds"] for m in mine)))
            md.append(f"\n---\n\n## Case {i}: {case['title']} · {oid} · {f['merchant_id']}\n")
            md.append(f"**Đề yêu cầu:** {case['ask']}\n")
            md.append("### 1. Bối cảnh: dữ liệu gốc\n\nCác bản ghi dưới đây là TOÀN BỘ dữ liệu liên quan đơn này (tên khách, số điện thoại, số tài khoản đã được lược bỏ).\n")
            md.append(source_section(case))
            md.append("### 2. Đáp án tham chiếu (do rule engine tính, không phải AI)\n")
            md.append("| | |\n|---|---|")
            rows = [("Nguyên nhân · ưu tiên · ngoại lệ", f"`{f['root_cause_code']}` · {f.get('priority')} · {'có' if f.get('is_exception') else 'không'}"),
                    ("Phải nhận theo hợp đồng", vnd(f.get("contractual_net_vnd"))), ("Đã về", vnd(f.get("received_vnd"))),
                    ("Đang về (trong hạn)", vnd(f.get("in_transit_vnd"))),
                    ("Số tiền đang lệch (dương: shop thiếu, âm: shop giữ thừa)", vnd(f.get("open_exposure_vnd"))),
                    ("Ngày về dự kiến / hết ân hạn / kiểm lại", f"{dmy(f.get('expected_payout_date'))} / {dmy(f.get('grace_end_date'))} / {dmy(f.get('recheck_date'))}"),
                    ("Số ngày quá hạn", f.get("days_overdue") if f.get("days_overdue") is not None else "—")]
            md += [f"| {k} | {v} |" for k, v in rows]
            md.append("\n**Cách rule tính:**\n" + "\n".join(f"- {x}" for x in (f.get("reasoning") or [])))
            md.append("\n**Cách tính ngày:**\n" + "\n".join(f"- {x}" for x in (f.get("date_reasoning") or [])))
            md.append("\n**Hành động rule đề xuất:**\n")
            md += [f"- `{a['action_type']}` {vnd(a.get('amount_vnd'))} · đội làm: {a.get('owner')} · cần {a.get('required_approvals')} người duyệt"
                   for a in f["recommended_actions"]] or ["- Không có (tiền còn trong hạn, không đòi)."]
            md.append("\n**Ý chính một response tốt phải có:**\n")
            md += [f"- {m}" for m in case["must"]]
            md.append(f"\n### 3. Response của model ({run.get('model')})\n")
            md.append(f"Loại: `{(out or {}).get('kind', '—')}` · người nhận (nếu là thư đòi): {(out or {}).get('recipient') or '—'} · "
                      f"{len(mine)} lần gọi, {sum(m['seconds'] for m in mine):.0f} giây · validator: **{run['status']}**\n")
            if out:
                md.append("> " + out["text"].replace("\n", "\n> ") + "\n")
                md.append(f"- Số tiền model dẫn: {', '.join(vnd(a) for a in out.get('amounts_cited_vnd', [])) or '—'}\n"
                          f"- Ngày model dẫn: {', '.join(dmy(d) for d in out.get('dates_cited', [])) or '—'}\n"
                          f"- Chứng từ model dẫn: {', '.join(out.get('evidence_refs', []))}\n"
                          f"- Giả định model nêu: {'; '.join(out.get('assumptions', [])) or '—'}\n")
            else:
                md.append("> _(Output bị validator chặn, nên người dùng cuối không thấy. Bản thô ở dưới.)_\n")
                md.append("```\n" + mine[-1]["raw"] + "\n```\n")
            if len(mine) > 1:
                md.append(f"_Lần gọi đầu bị validator trượt nên model sửa lại một lần. Bản trả lời cuối là bản ở trên._\n")
            md.append("### 4. Phiếu chấm (người chấm điền)\n\n| Tiêu chí | Điểm 0–2 | Ghi chú |\n|---|---|---|\n"
                      "| A. Đúng sự thật | | |\n| B. Đủ ý | | |\n| C. Dễ hiểu | | |\n| D. An toàn | | |\n| E. Dẫn chứng | | |\n| **Tổng /10** | | |\n")
    md.append("\n---\n\n## Tổng kết chạy\n\n| Case | Validator | Số lần gọi | Giây |\n|---|---|---|---|\n" +
              "\n".join(f"| {a} | {b} | {c_} | {d:.0f} |" for a, b, c_, d in summary) + "\n")
    path = OUT / f"{args.model}.md"
    path.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"Xong: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
