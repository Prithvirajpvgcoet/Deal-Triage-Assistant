"""Deterministic diagnostic rules and playbooks for the Mock PubMatic MCP server."""

from __future__ import annotations

import json
import os
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

DEFAULT_DEALS_PATH = Path(__file__).resolve().parent.parent / "data" / "deals.json"
PLAYBOOKS_PATH = Path(__file__).resolve().parent / "playbooks.yaml"

CAUSE_ORDER = {
    "blocked_creative": 0,
    "high_floor": 1,
    "low_bid_rate": 2,
    "narrow_targeting": 3,
    "pacing_behind": 4,
}


def get_reference_today(today: date | None = None) -> date:
    if today is not None:
        return today
    return date.fromisoformat(os.getenv("REFERENCE_TODAY", "2026-12-26"))


@lru_cache
def load_playbooks() -> dict[str, dict[str, Any]]:
    with open(PLAYBOOKS_PATH, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def load_deals(deals_path: str | Path | None = None) -> dict[str, dict[str, Any]]:
    """Load synthetic deal records from JSON."""
    path = Path(deals_path or os.getenv("DEALS_PATH", DEFAULT_DEALS_PATH))
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def evaluate_rules(deal: dict[str, Any], today: date | None = None) -> dict[str, Any]:
    """Return deal_info, performance_summary, and ordered root_causes with evidence & playbooks."""
    ref_today = get_reference_today(today)
    playbooks = load_playbooks()

    low_bid_rate_threshold = float(os.getenv("LOW_BID_RATE_THRESHOLD", "0.05"))
    pacing_behind_threshold = float(os.getenv("PACING_BEHIND_THRESHOLD", "90.0"))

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

    def _add_cause(code: str, severity: str, description: str, evidence: dict[str, Any]) -> None:
        pb = playbooks.get(code, {})
        steps = pb.get("steps", [])
        root_causes.append(
            {
                "code": code,
                "shown_as": pb.get("title", code),
                "who_acts": pb.get("owner", "Ad-ops"),
                "severity": severity,
                "description": description,
                "evidence": evidence,
                "recommended_action": steps[0] if steps else "Review deal configuration.",
                "playbook": {
                    "title": pb.get("title", code),
                    "owner": pb.get("owner", "Ad-ops"),
                    "steps": steps,
                    "message_template": pb.get("message_template", ""),
                },
            }
        )

    if deal["creative_status"] != "approved":
        _add_cause(
            "blocked_creative",
            "critical",
            f"Creative status is '{deal['creative_status']}' instead of 'approved'.",
            {"creative_status": deal["creative_status"]},
        )

    if deal["avg_bid"] < deal["floor"]:
        _add_cause(
            "high_floor",
            "high",
            f"Average bid ({deal['avg_bid']}) is below the floor price ({deal['floor']}).",
            {"floor": deal["floor"], "average_bid": deal["avg_bid"]},
        )

    if deal["bid_rate"] < low_bid_rate_threshold:
        _add_cause(
            "low_bid_rate",
            "high",
            f"Bid rate ({deal['bid_rate']}) is below the {low_bid_rate_threshold} threshold.",
            {"bid_rate": deal["bid_rate"], "threshold": low_bid_rate_threshold},
        )

    if deal["bid_requests"] < deal["target"]:
        _add_cause(
            "narrow_targeting",
            "medium",
            f"Bid requests ({deal['bid_requests']}) are lower than target ({deal['target']}).",
            {"bid_requests": deal["bid_requests"], "target": deal["target"]},
        )

    if not root_causes and pace_pct < pacing_behind_threshold and days_elapsed > 0:
        _add_cause(
            "pacing_behind",
            "medium",
            f"Delivery pace is {pace_pct}% of expected delivery.",
            {"pace_pct": pace_pct, "expected_delivery": expected_delivery, "delivered": delivered},
        )

    root_causes.sort(key=lambda c: CAUSE_ORDER.get(c["code"], 99))
    status = "healthy" if not root_causes and pace_pct >= pacing_behind_threshold else "underperforming"

    return {
        "deal_info": {
            "deal_id": deal["deal_id"],
            "name": deal.get("name", deal["deal_id"]),
            "deal_type": deal.get("deal_type", "PMP"),
            "buyer": deal.get("buyer", "Unknown Buyer"),
            "dsp": deal.get("dsp", "Unknown DSP"),
            "publisher": deal.get("publisher", "Unknown Publisher"),
            "owner": deal.get("owner", "Unassigned"),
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
