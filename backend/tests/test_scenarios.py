"""Chạy toàn bộ kịch bản trong data/scenarios/kich_ban_kiem_thu.csv.

Mỗi kịch bản là 1 test riêng, nên khi trượt pytest in đúng mã KB và trường lệch.
"""
from __future__ import annotations

import pytest

from app import scenarios as sc
from app.api.main import C

SCENARIOS = sc.load()


def _results():
    return {r["id"]: r for r in sc.run_all(C().conn)}


@pytest.fixture(scope="module")
def results(client):
    return _results()


def test_catalog_is_not_empty():
    assert len(SCENARIOS) >= 40
    assert len({s["ma"] for s in SCENARIOS}) == len(SCENARIOS), "mã kịch bản bị trùng"
    for s in SCENARIOS:
        assert s["cach_tinh_tay"], f"{s['ma']} thiếu phần giải thích cách tính tay"


@pytest.mark.parametrize("sid", [s["ma"] for s in SCENARIOS])
def test_scenario(results, sid):
    r = results[sid]
    assert r["found"], f"{sid}: không tìm thấy {r['target']} trong dữ liệu đang nạp"
    wrong = [f"{c['label']}: mong đợi {c['expected']}, thực tế {c['actual']}" for c in r["checks"] if not c["ok"]]
    assert not wrong, f"{sid} {r['title']}: " + "; ".join(wrong)


def test_checker_catches_a_wrong_answer(client):
    """Tự kiểm bộ so sánh: đổi sai 1 đáp án thì kịch bản phải trượt (tránh test luôn xanh)."""
    bad = [dict(s) for s in SCENARIOS if s["ma"] == "KB-01"]
    bad[0]["net_hop_dong"] = "418461"
    bad[0]["ngay_payout"] = "2026-09-15"
    r = sc.run_merchant(C().conn, "MCH-018", bad)[0]
    assert not r["ok"]
    assert {c["field"] for c in r["checks"] if not c["ok"]} == {"net_hop_dong", "ngay_payout"}


def test_missing_target_fails(client):
    r = sc.run_merchant(C().conn, "MCH-018", [dict(SCENARIOS[0], doi_tuong="ORD-KHONG-CO")])[0]
    assert not r["found"] and not r["ok"]


def test_scenarios_api_is_merchant_scoped(client, login):
    rows = client.get("/api/v1/scenarios", headers=login("u-011-acct")).json()
    assert rows["results"] and {r["merchant_id"] for r in rows["results"]} == {"MCH-011"}
    assert rows["summary"]["passed"] == rows["summary"]["total"]
    assert client.get("/api/v1/scenarios").status_code == 401


def test_analysis_check_skips_on_fixture(client):
    assert sc.analysis_check(C().conn)["status"] == "skipped"
