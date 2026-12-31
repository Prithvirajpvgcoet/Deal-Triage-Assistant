"""Tests for synthetic data generation (v2) and deterministic diagnostic rules + playbooks."""

import json
from pathlib import Path

from mock_server.rules import evaluate_rules, load_deals

ROOT = Path(__file__).resolve().parent.parent


def test_deals_and_labels_counts_and_v2_fields():
    deals = load_deals(ROOT / "data" / "deals.json")
    with open(ROOT / "data" / "labels.json", "r", encoding="utf-8") as f:
        labels = json.load(f)

    assert len(deals) == 103
    assert len(labels) == 103
    for deal_id, deal in deals.items():
        assert deal["delivered"] <= deal["target"]
        assert deal["deal_type"] in {"PG", "PMP"}
        for field in ("buyer", "dsp", "publisher", "name", "owner"):
            assert field in deal and deal[field]


def test_all_planted_faults_detected_with_evidence_and_playbooks():
    deals = load_deals(ROOT / "data" / "deals.json")
    with open(ROOT / "data" / "labels.json", "r", encoding="utf-8") as f:
        labels = json.load(f)

    for deal_id, expected_fault in labels.items():
        diag = evaluate_rules(deals[deal_id])
        codes = {rc["code"] for rc in diag["root_causes"]}
        if expected_fault == "healthy":
            assert codes == set(), f"{deal_id} expected healthy, got {codes}"
        else:
            assert expected_fault in codes, f"{deal_id} missing {expected_fault} in {codes}"
            for rc in diag["root_causes"]:
                assert rc["shown_as"]
                assert rc["evidence"]
                assert rc["playbook"] and len(rc["playbook"]["steps"]) >= 3


def test_multiple_causes_ordering():
    deal = {
        "deal_id": "MULTI1",
        "deal_type": "PG",
        "buyer": "Acme",
        "dsp": "DV360",
        "publisher": "Pub",
        "name": "Multi",
        "owner": "Prithviraj",
        "start_date": "2026-12-16",
        "end_date": "2026-12-31",
        "target": 1_000_000,
        "delivered": 100_000,
        "cpm": 5.0,
        "floor": 5.0,
        "avg_bid": 3.0,
        "bid_rate": 0.01,
        "bid_requests": 500_000,
        "creative_status": "blocked",
    }
    diag = evaluate_rules(deal)
    codes = [rc["code"] for rc in diag["root_causes"]]
    assert codes == ["blocked_creative", "high_floor", "low_bid_rate", "narrow_targeting"]
