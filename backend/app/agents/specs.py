"""Đặc tả agent: prompt, phiên bản, danh sách trường được đọc, schema output.

Tách theo QUYỀN và RỦI RO, không theo số bước:
- Investigator: đọc bằng chứng cấp bản ghi, output chỉ dùng nội bộ.
- Advisor: viết text có thể đi ra ngoài, nên KHÔNG được đọc chữ tự do và không bao giờ có dữ liệu người mua.
  Advisor có hai prompt: `advisor` (bản nháp, tin gửi đối tác) và `advisor_note` (tóm tắt kết quả Investigator trên trang đơn).

Thêm agent mới: thêm AgentSpec vào AGENTS + file prompt; gateway và validator dùng lại nguyên.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

PROMPTS = Path(__file__).parent / "prompts"


class Hypothesis(BaseModel):
    code: str
    supporting: list[str] = []
    against: list[str] = []


class InvestigatorOutput(BaseModel):
    order_id: str
    merchant_id: str
    status: Literal["PROPOSED", "NEEDS_REVIEW"]
    root_cause_code: str
    confidence: Literal["high", "medium", "low"]
    evidence_refs: list[str] = Field(min_length=1)
    hypotheses: list[Hypothesis] = Field(min_length=1)
    secondary_causes: list[str] = []
    next_record_to_check: str
    proposed_link: dict | None = None
    amounts_cited_vnd: list[int] = []
    dates_cited: list[str] = []
    summary: str
    notes: str = ""


class AdvisorOutput(BaseModel):
    finding_id: str
    merchant_id: str
    kind: Literal["owner_explanation", "claim_draft"]
    text: str
    amounts_cited_vnd: list[int] = []
    dates_cited: list[str] = []
    evidence_refs: list[str] = Field(min_length=1)
    recipient: str | None = None
    assumptions: list[str] = []


class AdvisorNote(BaseModel):
    """Lời nhắn trên trang đơn: Advisor tóm tắt kết quả của Investigator cho chủ shop."""
    finding_id: str
    merchant_id: str
    summary: str
    next_step: str
    evidence_refs: list[str] = Field(min_length=1)
    amounts_cited_vnd: list[int] = []
    dates_cited: list[str] = []


@dataclass(frozen=True)
class AgentSpec:
    name: str
    prompt_file: str
    prompt_version: str
    output_model: type[BaseModel]
    # section → các trường được phép gửi. Trường không có trong danh sách bị bỏ ở AI gateway.
    allowed_fields: dict[str, tuple[str, ...]]
    allow_untrusted_text: bool
    external_output: bool
    temperature: float = 0.1

    @property
    def system_prompt(self) -> str:
        return (PROMPTS / self.prompt_file).read_text(encoding="utf-8")


RULE_FIELDS = (
    "finding_id", "order_id", "merchant_id", "channel", "method", "provider", "order_time", "order_status",
    "gmv_vnd", "contractual_net_vnd", "entitled_net_vnd", "net_breakdown", "contract_id", "expected_payout_date",
    "grace_end_date", "recheck_date", "days_overdue", "received_vnd", "in_transit_vnd", "open_exposure_vnd",
    "root_cause_code", "category", "priority", "owner", "evidence_refs", "reasoning", "date_reasoning",
    "cutoff_date", "extra",
)

AGENTS: dict[str, AgentSpec] = {
    "investigator": AgentSpec(
        name="investigator", prompt_file="investigator.md", prompt_version="investigator-v4",
        output_model=InvestigatorOutput, allow_untrusted_text=True, external_output=False,
        allowed_fields={
            "RULE_OUTPUT": RULE_FIELDS,
            "sales_orders": ("order_id", "channel", "method", "provider", "order_time", "gmv_vnd", "order_status",
                             "payment_status_reported", "channel_order_ref"),
            "payments": ("payment_id", "order_id", "provider", "provider_txn_id", "provider_order_ref", "status",
                         "amount_vnd", "captured_at"),
            "settlement_lines": ("line_id", "settlement_id", "line_type", "provider_txn_id", "channel_order_ref", "gross_vnd",
                                 "fee_vnd", "net_vnd", "line_status"),
            "bank_statement": ("bank_line_id", "value_date", "amount_vnd", "end_to_end_id", "txn_type"),
            "gl_journal": ("journal_id", "order_id", "account", "side", "amount_vnd"),
        },
    ),
    "advisor": AgentSpec(
        name="advisor", prompt_file="advisor.md", prompt_version="advisor-v9",
        output_model=AdvisorOutput, allow_untrusted_text=False, external_output=True,
        allowed_fields={
            "RULE_OUTPUT": RULE_FIELDS,
            # Không gửi action_id và shipment_id: Advisor không cần, không thấy thì không lộ được.
            "ACTION": ("action_type", "label", "amount_vnd", "owner", "recipient",
                       "required_approvals", "recheck_date"),
            "cod_shipments": ("carrier", "tracking_no", "delivered_at", "cod_amount_vnd", "carrier_fee_vnd",
                              "remit_status"),
            # Chỉ mã và ID: Investigator đọc chữ tự do nên câu văn của nó không được sang Advisor.
            "INVESTIGATION": ("status", "root_cause_code", "confidence", "secondary_causes", "evidence_refs", "proposed_link"),
        },
    ),
    "advisor_note": AgentSpec(
        name="advisor_note", prompt_file="advisor_note.md", prompt_version="advisor-note-v2",
        output_model=AdvisorNote, allow_untrusted_text=False, external_output=False,
        allowed_fields={
            "RULE_OUTPUT": RULE_FIELDS,
            "ACTION": ("action_type", "label", "amount_vnd", "recipient"),
            "sales_orders": ("order_id", "order_status", "payment_status_reported", "gmv_vnd"),
            "payments": ("payment_id", "order_id", "provider", "provider_txn_id", "status", "amount_vnd", "captured_at"),
            "settlement_lines": ("line_id", "line_type", "provider_txn_id", "net_vnd", "line_status"),
            "bank_statement": ("bank_line_id", "value_date", "amount_vnd", "txn_type"),
            # Các khả năng chỉ gồm mã nguyên nhân và ID bản ghi, không có câu văn của Investigator.
            "INVESTIGATION": ("status", "root_cause_code", "confidence", "secondary_causes", "evidence_refs", "proposed_link",
                              "hypotheses"),
        },
    ),
}
