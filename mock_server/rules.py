"""Deterministic diagnostic rules for the Mock PubMatic Deal Troubleshooting MCP server."""

from __future__ import annotations

import json
import os
from datetime import date
from pathlib import Path
from typing import Any

DEFAULT_TODAY = date(2026, 12, 26)
DEFAULT_DEALS_PATH = Path(__file__).resolve().parent.parent / "data" / "deals.json"


def load_deals(deals_path: str | Path | None = None) -> dict[str, dict[str, Any]]:
    """Load synthetic deal records from JSON."""
    path = Path(deals_path or os.getenv("DEALS_PATH", DEFAULT_DEALS_PATH))
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def evaluate_rules(deal: dict[str, Any], today: date | None = None) -> dict[str, Any]:
    """Return deal_info, performance_summary, and root_causes for a single deal."""
    ref_today = today or DEFAULT_TODAY
    start_date = date.fromisoformat(deal["start_date"])
    end_date = date.fromisoformat(deal["end_date"])

    total_days = max((end_date - start_date).days, 1)
    days_elapsed = max(0, min((ref_today - start_date).days, total_days))
    expected_delivery = round(deal["target"] * days_elapsed / total_days, 2)
    delivered = deal["delivered"]
    pace_pct = (
        round((delivered / expected_delivery) * 100, 2)
        if expected_delivery > 0
        else 100.0
    )

    root_causes: list[dict[str, Any]] = []

    if deal["avg_bid"] < deal["floor"]:
        root_causes.append(
            {
                "code": "high_floor",
                "severity": "high",
                "description": (
                    f"Average bid ({deal['avg_bid']}) is below the floor price ({deal['floor']})."
                ),
                "recommended_action": "Lower the deal floor price or ask the buyer to raise bid CPM.",
            }
        )

    if deal["bid_rate"] < 0.05:
        root_causes.append(
            {
                "code": "low_bid_rate",
                "severity": "high",
                "description": (
                    f"Bid rate ({deal['bid_rate']}) is below the 0.05 healthy threshold."
                ),
                "recommended_action": "Check DSP seat targeting, QPS throttling, and bidder timeout logs.",
            }
        )

    if deal["creative_status"] != "approved":
        root_causes.append(
            {
                "code": "blocked_creative",
                "severity": "critical",
                "description": (
                    f"Creative status is '{deal['creative_status']}' instead of 'approved'."
                ),
                "recommended_action": "Review ad quality policy flags and resubmit or unblock the creative.",
            }
        )

    if deal["bid_requests"] < deal["target"]:
        root_causes.append(
            {
                "code": "narrow_targeting",
                "severity": "medium",
                "description": (
                    f"Bid requests ({deal['bid_requests']}) are lower than the impression target ({deal['target']})."
                ),
                "recommended_action": "Broaden geo, audience, or inventory targeting parameters.",
            }
        )

    status = "healthy" if not root_causes and pace_pct >= 90.0 else "underperforming"
    if not root_causes and pace_pct < 90.0 and days_elapsed > 0:
        root_causes.append(
            {
                "code": "pacing_behind",
                "severity": "medium",
                "description": f"Delivery pace is {pace_pct}% of expected delivery.",
                "recommended_action": "Monitor buyer pacing caps and daily budget allocation.",
            }
        )

    return {
        "deal_info": {
            "deal_id": deal["deal_id"],
            "start_date": deal["start_date"],
            "end_date": deal["end_date"],
            "target": deal["target"],
            "cpm": deal["cpm"],
            "floor": deal["floor"],
            "creative_status": deal["creative_status"],
        },
        "performance_summary": {
            "status": status,
            "delivered": delivered,
            "expected_delivery": expected_delivery,
            "pace_pct": pace_pct,
            "avg_bid": deal["avg_bid"],
            "bid_rate": deal["bid_rate"],
            "bid_requests": deal["bid_requests"],
        },
        "root_causes": root_causes,
    }
