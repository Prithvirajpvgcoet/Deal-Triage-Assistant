"""Tests for synthetic data generation and deterministic diagnostic rules."""

import json
from pathlib import Path

from mock_server.rules import evaluate_rules, load_deals

ROOT = Path(__file__).resolve().parent.parent


def test_deals_and_labels_counts():
    deals = load_deals(ROOT / "data" / "deals.json")
    with open(ROOT / "data" / "labels.json", "r", encoding="utf-8") as f:
        labels = json.load(f)

    assert len(deals) == 103
    assert len(labels) == 103
    for deal_id, deal in deals.items():
        assert deal["delivered"] <= deal["target"]


def test_all_planted_faults_detected():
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
