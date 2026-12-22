"""Không lộ mã nội bộ ra tin gửi đối tác hoặc khách: AI viết, người viết và người sửa đều bị kiểm."""
import pytest

from app import db, repository as repo
from app.agents.runner import build_pack
from app.agents.specs import AGENTS
from app.api.main import C
from app.approvals.fsm import DomainError
from app.approvals.service import OUTGOING_TYPES, ApprovalService
from app.rules.routing import recommended_actions
from app.validator.validator import executed_claims, internal_codes

LETTER = ("Kính gửi J&T,\nĐơn ORD-00047, vận đơn JNT00000002, giao dịch TXN-000045, đợt trả STL-00203-001, "
          "hợp đồng CTR-0211, mã sàn POS00000174. Đề nghị chuyển 418.460 ₫.")


def test_codes_the_partner_can_look_up_are_allowed():
    assert internal_codes(LETTER, outgoing=True) == []


@pytest.mark.parametrize("bad", ["ACT-ORD-00047-1", "FND-ORD-00047", "TCK-0001", "MCH-018", "COD_NOT_REMITTED", "payment_ops",
                                 "open_exposure_vnd"])
def test_never_shown_to_anyone(bad):
    assert internal_codes(f"Xem {bad}.", outgoing=False) == [bad]


@pytest.mark.parametrize("bad", ["PAY-000045", "SHP-000003", "BNK-000715", "JNL-00047", "người duyệt", "bản nháp"])
def test_only_inside_the_shop(bad):
    assert internal_codes(f"Xem {bad}.", outgoing=True) == [bad]
    assert internal_codes(f"Xem {bad}.", outgoing=False) == []


def test_hidden_characters_do_not_help():
    assert internal_codes("ACT-ORD\u200b-00047-1", outgoing=True)


def test_ai_draft_with_internal_code_is_blocked(client, login):
    r = client.post("/api/v1/ai/advisor/run", json={"order_id": "ORD-00047", "simulate": "internal_code"},
                    headers=login("u-018-acct")).json()
    assert r["status"] == "NEEDS_REVIEW" and r["output"] is None
    assert "no_internal_codes" in r["attempts"][-1]["validation"]["errors"]


def test_message_typed_by_a_person_is_checked_too(client, login):
    r = client.post("/api/v1/findings/ORD-00047/draft", headers=login("u-018-acct"), json={
        "manual": {"action_type": "CLAIM_CARRIER", "amount_vnd": 1000, "text": "Xem SHP-000003"}})
    assert r.status_code == 422 and "SHP-000003" in r.text
    for t in OUTGOING_TYPES:
        with pytest.raises(DomainError):
            ApprovalService._check_outgoing(t, "Xem JNL-00047")
    ApprovalService._check_outgoing("LEDGER_FIX", "Xem JNL-00047")  # việc sổ sách không gửi đi đâu


def test_message_step_is_checked_too(client, login):
    """Bước soạn tin riêng sau khi việc đã tạo: chữ người gõ cũng bị kiểm, tin cũ giữ nguyên."""
    h = login("u-018-acct")
    a = client.post("/api/v1/findings/ORD-00047/draft", headers=h, json=dict(action_type="CLAIM_CARRIER", rule_text="")).json()["action"]
    url = f"/api/v1/actions/{a['action_id']}"
    ok = client.post(f"{url}/approve", headers=h | {"Idempotency-Key": "leak-step-0001"},
                     json=dict(approver_id="u-018-acct", decision="approve"))
    assert ok.json()["status"] == "APPROVED"
    bad = client.post(f"{url}/message", headers=h | {"Idempotency-Key": "leak-step-0002"}, json=dict(text="Xem SHP-000003"))
    assert bad.status_code == 422 and bad.json()["code"] == "internal_code_in_message"
    good = client.post(f"{url}/message", headers=h | {"Idempotency-Key": "leak-step-0003"}, json=dict(text="Nhờ J&T kiểm tra đơn ORD-00047."))
    assert good.status_code == 200 and "ORD-00047" in good.json()["draft"]["text"]
    assert client.post("/api/v1/demo/reset", headers=h | {"Idempotency-Key": "leak-step-0004"}, json={}).status_code < 300  # kho dùng chung: trả lại như cũ


def test_advisor_is_not_given_what_it_must_not_say(client):
    c = C()
    f = repo.finding(c.conn, "MCH-018", "ORD-00047")
    p, _ = c.gateway.build_payload(AGENTS["advisor"], "MCH-018",
                                   build_pack(db.MerchantScope(c.conn, "MCH-018"), f, recommended_actions(f)[0]))
    assert "action_id" not in p["ACTION"] and "shipment_id" not in p["cod_shipments"][0]
    assert p["ACTION"]["recipient"].startswith("J&T")


def test_asking_the_partner_whether_they_paid_is_not_a_claim():
    for ok in ("Nếu quý công ty đã nộp khoản này, xin gửi chứng từ.", "Trường hợp J&T đã chuyển tiền, xin gửi bảng kê.",
               "Đề nghị xác nhận quý hãng đã chuyển tiền hay chưa."):
        assert executed_claims(ok) == [], ok
    for bad in ("J&T đã chuyển tiền.", "Quý công ty đã nộp đủ.", "Nếu cần thì xem lại, cửa hàng đã gửi hồ sơ."):
        assert executed_claims(bad), bad
    assert executed_claims("Cửa hàng đã nộp hồ sơ.")
