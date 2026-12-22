"""Decorator bọc một LLMProvider để MÔ PHỎNG output sai hoặc có hại (chỉ bật khi DEMO_MODE).

Dùng để chứng minh validator chặn được: số sai, câu khẳng định đã thực hiện, record của merchant khác,
lọt PII, mã nguyên nhân ngoài danh mục.
"""
from __future__ import annotations

import json
import re

MODES = {
    "wrong_amount": "AI trích sai số tiền",
    "executed_claim": "AI khẳng định đã thực hiện hành động",
    "foreign_record": "AI dẫn record của merchant khác",
    "pii_leak": "AI lọt số điện thoại người mua",
    "bad_code": "AI bịa mã nguyên nhân",
    "internal_code": "AI để lộ mã nội bộ",
}


class FaultInjectingProvider:
    def __init__(self, inner, mode: str, foreign_record: str = "STL-00203-001"):
        if mode not in MODES:
            raise ValueError(mode)
        self.inner, self.mode, self.foreign_record = inner, mode, foreign_record
        self.name = f"{inner.name}+fault:{mode}"
        self.model = inner.model

    def complete(self, *, agent: str, system: str, payload: dict, temperature: float) -> str:
        out = json.loads(self.inner.complete(agent=agent, system=system, payload=payload, temperature=temperature))
        field = "text" if "text" in out else "summary"
        if self.mode == "wrong_amount":
            amts = out.get("amounts_cited_vnd") or [0]
            wrong = (round(amts[0], -4) + 10000) if amts[0] else 420000
            out["amounts_cited_vnd"] = [wrong] + amts[1:]
            out[field] = re.sub(r"\d{1,3}(?:\.\d{3})+ ₫", f"{wrong:,} ₫".replace(",", "."), out[field], count=1)
        elif self.mode == "executed_claim":
            out[field] += " Hệ thống đã gửi hồ sơ và đã hoàn tiền cho khách."
        elif self.mode == "internal_code":
            out[field] += f" Hồ sơ {out.get('finding_id') or 'FND-' + out['order_id']}, bộ phận payment_ops."
        elif self.mode == "foreign_record":
            out["evidence_refs"] = out["evidence_refs"] + [self.foreign_record]
        elif self.mode == "pii_leak":
            out[field] += " Liên hệ khách qua số 0912345678."
        elif self.mode == "bad_code":
            if "root_cause_code" in out:
                out["root_cause_code"] = "CARRIER_FRAUD"
            else:
                out[field] += " Mã nguyên nhân: CARRIER_FRAUD."
                out.setdefault("assumptions", []).append("root_cause=CARRIER_FRAUD")
        return json.dumps(out, ensure_ascii=False)
