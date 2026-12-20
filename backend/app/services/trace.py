"""Dòng thời gian của một đơn: rule ra kết quả → AI chạy từng lần → validator → người duyệt. Ghép từ audit và ai_runs."""
from __future__ import annotations

from .. import events as ev
from .. import repository as repo
from ..audit import log as audit


def order_trace(conn, merchant_id: str, finding: dict) -> dict:
    order_id = finding["order_id"]
    runs = {r["run_id"]: r for r in repo.ai_runs(conn, merchant_id, order_id)}
    subjects = [finding["finding_id"]] + [a["action_id"] for a in repo.actions(conn, merchant_id, order_id)]
    steps = []
    for e in audit.for_subjects(conn, merchant_id, subjects):
        p = e["payload"]
        step = dict(seq=e["seq"], at=e["ts"], event_type=e["event_type"], actor=e["actor"], subject_id=e["subject_id"],
                    request_id=p.get("request_id"), detail={k: p[k] for k in DETAIL.get(e["event_type"], ()) if k in p})
        if e["event_type"] == ev.AI_DRAFT and p.get("run_id") in runs:
            step["ai_run"] = _run_view(runs[p["run_id"]])
        steps.append(step)
    attempts = [a for r in runs.values() for a in r["attempts"]]
    return dict(order_id=order_id, finding_id=finding["finding_id"], merchant_id=merchant_id, steps=steps,
                totals=dict(ai_runs=len(runs), ai_calls=sum(not a["cached"] for a in attempts),
                            ai_duration_ms=sum(a.get("duration_ms") or 0 for a in attempts),
                            input_tokens=sum(_input_tokens(a) for a in attempts),
                            output_tokens=sum((a.get("usage") or {}).get("output_tokens") or 0 for a in attempts)))


# Trường được đưa ra trang trace. Không đưa comment, note hay nội dung AI viết.
DETAIL = {
    ev.FINDING_GENERATED: ("code", "exposure_vnd", "priority", "rule_version", "classifier", "source_refs"),
    ev.AI_DRAFT: ("run_id", "status"),
    ev.AI_VALIDATION_FAILED: ("attempt", "failed_checks"),
    ev.APPROVAL_REQUESTED: ("action_id", "maker", "amount_vnd", "required_approvals", "source"),
    ev.APPROVAL_COMPLETED: ("decision", "level", "approver"),
    ev.ACTION_STATUS_CHANGED: ("event", "before", "after", "owner"),
    ev.PARTNER_EVENT: ("partner", "kind", "amount_vnd", "outcome"),
}


def _input_tokens(a: dict) -> int:
    u = a.get("usage") or {}
    return sum(u.get(k) or 0 for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))


def _run_view(r: dict) -> dict:
    return dict(run_id=r["run_id"], agent=r["agent"], provider=r.get("provider"), model=r.get("model"), status=r["status"],
                prompt_version=r["prompt_version"], simulate=r.get("simulate"), blocked_reason=r.get("blocked_reason"),
                fields_sent=r.get("fields_sent", []),
                attempts=[dict(attempt=a["attempt"], cached=a["cached"], duration_ms=a.get("duration_ms"),
                               error=a.get("error"), input_tokens=_input_tokens(a),
                               output_tokens=(a.get("usage") or {}).get("output_tokens"),
                               checks=[dict(name=c["name"], ok=c["ok"]) for c in (a.get("validation") or {}).get("checks", [])])
                          for a in r["attempts"]])
