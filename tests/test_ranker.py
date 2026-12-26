"""Tests for the deterministic urgency ranker."""

from datetime import date

from app.core.schemas import DealInfo, Diagnosis, PerformanceSummary
from app.services import ranker


def _make_diagnosis(
    deal_id: str = "DEAL001",
    start_date: str = "2026-12-16",
    end_date: str = "2026-12-31",
    target: int = 1_000_000,
    delivered: int = 300_000,
    cpm: float = 5.0,
) -> Diagnosis:
    return Diagnosis(
        deal_id=deal_id,
        deal_info=DealInfo(
            deal_id=deal_id,
            start_date=start_date,
            end_date=end_date,
            target=target,
            cpm=cpm,
            floor=cpm,
            creative_status="approved",
        ),
        performance_summary=PerformanceSummary(
            status="underperforming",
            delivered=delivered,
            expected_delivery=666666.67,
            pace_pct=45.0,
            avg_bid=cpm,
            bid_rate=0.2,
            bid_requests=3_000_000,
        ),
        root_causes=[],
    )


def test_ranker_formula_and_edge_cases():
    today = date(2026, 12, 26)
    d = _make_diagnosis()
    # total=15, elapsed=10, left=5 -> expected=666666.67, shortfall=0.55, rev_risk=3500, score=385
    urgency, shortfall, rev_risk = ranker.compute_metrics(d, today=today)
    assert round(shortfall, 2) == 0.55
    assert rev_risk == 3500.0
    assert urgency > 0

    # Ends today (0 days left) should clamp max(days_left, 1) = 1
    ends_today = _make_diagnosis(end_date="2026-12-26")
    assert ranker.score(ends_today, today=today) > urgency

    # Just started (0 days elapsed) -> expected=0 -> shortfall=0 -> score=0
    just_started = _make_diagnosis(start_date="2026-12-26", delivered=0)
    assert ranker.score(just_started, today=today) == 0.0
