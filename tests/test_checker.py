"""Tests for M4 template validation and regex-based numeric checker."""

from app.core.schemas import DealInfo, Diagnosis, Draft, PerformanceSummary
from app.services import checker
from app.services.templates import validate_model_template


def _sample_diagnosis() -> Diagnosis:
    return Diagnosis(
        deal_id="DEAL001",
        deal_info=DealInfo(
            deal_id="DEAL001",
            start_date="2026-12-16",
            end_date="2026-12-31",
            target=1_000_000,
            cpm=5.5,
            floor=5.5,
            creative_status="approved",
        ),
        performance_summary=PerformanceSummary(
            status="underperforming",
            delivered=300_000,
            expected_delivery=666666.67,
            pace_pct=45.0,
            avg_bid=4.1,
            bid_rate=0.18,
            bid_requests=3_000_000,
        ),
        root_causes=[],
        score=385.0,
        shortfall=0.55,
        revenue_at_risk=3850.0,
    )


def test_checker_accepts_grounded_numbers():
    diag = _sample_diagnosis()
    draft = Draft(
        deal_id="DEAL001",
        summary="DEAL001 delivered 300,000 of 1,000,000 impressions (45.0% pace) at 5.5 CPM.",
        next_action="Lower floor from 5.5 since avg bid is 4.1.",
        client_note="Deal DEAL001 is at 45.0% pace with 700,000 impressions remaining.",
    )
    assert checker.verify(draft, diag) is True


def test_checker_rejects_invented_numbers():
    diag = _sample_diagnosis()
    bad_draft = Draft(
        deal_id="DEAL001",
        summary="DEAL001 delivered 999,999 impressions at 12.34 CPM.",
        next_action="Increase budget by 42%.",
        client_note="Target is 1,000,000.",
    )
    unmatched = checker.find_unmatched_numbers(bad_draft, diag)
    assert checker.verify(bad_draft, diag) is False
    assert "999,999" in unmatched
    assert "12.34" in unmatched
    assert "42%" in unmatched


def test_template_validator_rejects_typed_digits_and_unknown_placeholders():
    allowed = {"deal_id", "delivered", "target"}
    assert validate_model_template("{deal_id} delivered {delivered} of {target}.", allowed) == []
    errs = validate_model_template("{deal_id} delivered 500 of {unknown_key}.", allowed)
    assert len(errs) == 2
