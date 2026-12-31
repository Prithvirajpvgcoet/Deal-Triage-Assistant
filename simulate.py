"""Standalone demo script standing in for an external fix + date advance.

The backend never calls this script. Use it during a demo to simulate a buyer or
publisher applying a fix outside the assistant and advancing REFERENCE_TODAY by N days.
"""

from __future__ import annotations

import argparse
import json
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEALS_PATH = ROOT / "data" / "deals.json"


def apply_fix(deal_id: str, advance_days: int = 1, recover_rate: float = 1.0) -> None:
    with open(DEALS_PATH, "r", encoding="utf-8") as f:
        deals = json.load(f)

    if deal_id not in deals:
        raise SystemExit(f"Deal {deal_id} not found in {DEALS_PATH}")

    deal = deals[deal_id]
    # Clear common faults so a subsequent scan confirms recovery
    if deal["avg_bid"] < deal["floor"]:
        deal["avg_bid"] = round(deal["floor"] * 1.15, 2)
    if deal["bid_rate"] < 0.05:
        deal["bid_rate"] = 0.20
    if deal["creative_status"] != "approved":
        deal["creative_status"] = "approved"
    if deal["bid_requests"] < deal["target"]:
        deal["bid_requests"] = deal["target"] * 4

    # Simulate strong daily delivery during the advanced days
    start = date.fromisoformat(deal["start_date"])
    end = date.fromisoformat(deal["end_date"])
    total_days = max((end - start).days, 1)
    daily_needed = max(1, int((deal["target"] - deal["delivered"]) / max(1, total_days // 3)))
    deal["delivered"] = min(
        deal["target"], deal["delivered"] + int(daily_needed * advance_days * recover_rate)
    )

    with open(DEALS_PATH, "w", encoding="utf-8") as f:
        json.dump(deals, f, indent=2)

    print(f"Simulated external fix for {deal_id}: delivered={deal['delivered']}/{deal['target']}")
    if advance_days > 0:
        new_date = date(2026, 12, 26) + timedelta(days=advance_days)
        print(f"To advance the system date, set REFERENCE_TODAY={new_date.isoformat()}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Simulate an external deal fix for M8 demo.")
    parser.add_argument("deal_id", help="Deal ID to fix (e.g. DEAL058)")
    parser.add_argument("--days", type=int, default=1, help="Simulated days of delivery to add")
    args = parser.parse_args()
    apply_fix(args.deal_id, advance_days=args.days)
