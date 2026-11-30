"""Deterministic synthetic SaaS dataset generator for evals and demo seeding."""
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq


def build_saas_tables() -> dict[str, pa.Table]:
    segments = ["Enterprise", "Mid-Market", "SMB"]
    plans = ["Scale", "Growth", "Starter"]
    plan_mrr = {"Scale": 2400, "Growth": 800, "Starter": 200}

    account_ids: list[str] = []
    acc_segments: list[str] = []
    acc_plans: list[str] = []
    acc_mrr: list[int] = []

    # 100 accounts: 20 Enterprise/Scale, 40 Mid-Market/Growth, 40 SMB/Starter
    for i in range(1, 101):
        account_ids.append(f"acct_{i:03d}")
        if i <= 20:
            seg, plan = segments[0], plans[0]
        elif i <= 60:
            seg, plan = segments[1], plans[1]
        else:
            seg, plan = segments[2], plans[2]
        acc_segments.append(seg)
        acc_plans.append(plan)
        acc_mrr.append(plan_mrr[plan])

    accounts = pa.table(
        {
            "account_id": account_ids,
            "segment": acc_segments,
            "plan": acc_plans,
            "mrr": acc_mrr,
        }
    )

    # Monthly usage across Jul, Aug, Sep 2026
    mu_acc: list[str] = []
    mu_month: list[str] = []
    mu_seats: list[int] = []
    for m_idx, month in enumerate(["2026-07", "2026-08", "2026-09"]):
        for i, aid in enumerate(account_ids, start=1):
            base = 40 if i <= 20 else (15 if i <= 60 else 5)
            mu_acc.append(aid)
            mu_month.append(month)
            mu_seats.append(base + m_idx)

    monthly_usage = pa.table(
        {
            "account_id": mu_acc,
            "month": mu_month,
            "active_seats": mu_seats,
        }
    )

    # 5 churn events in Q3 2026: 0 Enterprise, 3 Mid-Market (acct_21..23), 2 SMB (acct_61..62)
    churn_events = pa.table(
        {
            "account_id": ["acct_021", "acct_022", "acct_023", "acct_061", "acct_062"],
            "month": ["2026-07", "2026-08", "2026-09", "2026-08", "2026-09"],
            "quarter": ["Q3 2026", "Q3 2026", "Q3 2026", "Q3 2026", "Q3 2026"],
            "reason": ["budget", "adoption", "competitor", "budget", "support"],
        }
    )

    pricing = pa.table(
        {
            "plan": ["Starter", "Growth", "Scale"],
            "monthly_price": [200, 800, 2400],
            "included_seats": [5, 20, 50],
        }
    )

    return {
        "accounts": accounts,
        "monthly_usage": monthly_usage,
        "churn_events": churn_events,
        "pricing": pricing,
    }


def write_saas_parquets(out_dir: Path) -> dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths: dict[str, Path] = {}
    for name, tbl in build_saas_tables().items():
        p = out_dir / f"{name}.parquet"
        pq.write_table(tbl, p)
        paths[name] = p
    return paths
