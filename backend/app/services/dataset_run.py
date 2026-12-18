"""Chạy đối soát trọn bộ dataset BTC ngoài API (script kiểm số, test). Hàm thuần, không gọi AI.

Nạp gói dữ liệu vào kho SQLite tạm (có token hóa PII như đường nạp chính), chạy rule engine cho từng merchant
qua MerchantScope, rồi tổng hợp số đếm theo trạng thái và theo mã nguyên nhân.
"""
from __future__ import annotations

import csv
import sqlite3
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from .. import db
from ..adapters.official import load_official
from ..ingest.pii import init_vault
from ..rules.evaluate import evaluate_merchant
from ..rules.metrics import by_channel, merchant_summary


@dataclass
class DatasetRun:
    findings: dict[str, dict]
    summaries: dict[str, dict]
    channels: dict[str, list[dict]]
    non_revenue: dict[str, list[dict]]
    batch_checks: dict[str, list[dict]]
    ingest_report: dict[str, int]
    store_path: Path
    vault_path: Path
    status_counts: Counter = field(default_factory=Counter)

    def by_code(self) -> list[tuple[str, int, int]]:
        agg: dict[str, list[int]] = defaultdict(lambda: [0, 0])
        for f in self.findings.values():
            if f["is_exception"]:
                k = f["root_cause_code"] or f["status"]
                agg[k][0] += 1
                agg[k][1] += f["open_exposure_vnd"]
        return sorted(((k, n, e) for k, (n, e) in agg.items()), key=lambda x: (-x[1], x[0]))


def run_dataset(dataset_root: Path, work_dir: Path) -> DatasetRun:
    work_dir = Path(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    store, vault_path = work_dir / "store.db", work_dir / "vault.db"
    for p in (store, vault_path):
        if p.exists():
            p.unlink()
    conn = db.connect(store)
    vault = init_vault(vault_path)
    try:
        report = load_official(Path(dataset_root), conn, vault)
        mids = [r[0] for r in conn.execute("SELECT merchant_id FROM merchants ORDER BY merchant_id")]
        findings, summaries, channels, non_rev, batches = {}, {}, {}, {}, {}
        for mid in mids:
            res = evaluate_merchant(db.MerchantScope(conn, mid).load_all())
            for f in res["findings"]:
                findings[f["order_id"]] = f
            summaries[mid] = merchant_summary(res["findings"], res["non_revenue"], res["batch_checks"])
            channels[mid] = by_channel(res["findings"])
            non_rev[mid] = res["non_revenue"]
            batches[mid] = res["batch_checks"]
    finally:
        conn.close()
        vault.close()
    run = DatasetRun(findings, summaries, channels, non_rev, batches, report, store, vault_path)
    run.status_counts = Counter(f["status"] for f in findings.values())
    return run


def practice_check(dataset_root: Path, findings: dict[str, dict]) -> list[dict]:
    """So với practice_set/practice_t2_payouts.csv. Ô trống của BTC phải là None ở finding."""
    path = Path(dataset_root) / "practice_set" / "practice_t2_payouts.csv"
    with open(path, encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    out = []
    for r in rows:
        f = findings.get(r["order_id"])
        want_net = int(r["contractual_net_vnd"]) if r["contractual_net_vnd"].strip() else None
        want_date = r["expected_payout_date"].strip() or None
        got_net = f["contractual_net_vnd"] if f else "missing"
        got_date = f["expected_payout_date"] if f else "missing"
        out.append(dict(order_id=r["order_id"], want_net=want_net, got_net=got_net, want_date=want_date,
                        got_date=got_date, ok=(want_net == got_net and want_date == got_date)))
    return out


def raw_values(vault_path: Path) -> list[str]:
    """Giá trị PII gốc trong vault (chỉ dùng trong kiểm thử rò rỉ)."""
    conn = sqlite3.connect(vault_path)
    try:
        return [v for (v,) in conn.execute("SELECT value FROM vault") if v and len(v) >= 4]
    finally:
        conn.close()
