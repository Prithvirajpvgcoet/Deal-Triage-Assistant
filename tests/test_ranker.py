"""Tests for M3 Forecast and Priority Ranker."""

from datetime import date

from app.core.schemas import DealInfo, Diagnosis, PerformanceSummary, RootCause
from app.services import forecast, ranker


def _make_diagnosis(
    deal_id: str = "DEAL001",
    deal_type: str = "PMP",
    start_date: str = "2026-12-16",
    end_date: str = "2026-12-31",
    target: int = 1_000_000,
    delivered: int = 300_000,
    cpm: float = 5.0,
    flagged: bool = True,
) -> Diagnosis:
    causes = (
        [
            RootCause(
                code="high_floor",
                shown_as="Floor above average bid",
                severity="high",
                description="avg bid < floor",
            )
        ]
        if flagged
        else []
    )
    return Diagnosis(
        deal_id=deal_id,
        deal_info=DealInfo(
            deal_id=deal_id,
            deal_type=deal_type,
            start_date=start_date,
            end_date=end_date,
            target=target,
            cpm=cpm,
            floor=cpm,
            creative_status="approved",
        ),
        performance_summary=PerformanceSummary(
            status="underperforming" if flagged else "healthy",
            delivered=delivered,
            expected_delivery=666666.67,
            pace_pct=45.0,
            avg_bid=cpm,
            bid_rate=0.2,
            bid_requests=3_000_000,
        ),
        root_causes=causes,
    )


def test_forecast_and_ranker_exact_math_and_edge_cases():
    today = date(2026, 12, 26)
    # total=15, elapsed=10, left=5 -> forecast = 300k/10*15 = 450k -> shortfall = 550k
    # value_at_risk = 550k * 5 / 1000 = 2750; priority(PMP=1.0) = 2750 / 5 * 1.0 = 550
    pmp = _make_diagnosis(deal_type="PMP")
    fc = forecast.compute_forecast(pmp, today=today)
    assert fc.forecast_delivery == 450_000.0
    assert fc.projected_shortfall == 550_000.0
    assert fc.value_at_risk == 2750.0
    assert fc.priority_score == 550.0

    # PG weight = 1.5 -> 550 * 1.5 = 825
    pg = _make_diagnosis(deal_type="PG")
    assert ranker.score(pg, today=today) == 825.0

    # Healthy deals add nothing to value_at_risk and are not ranked
    healthy = _make_diagnosis(flagged=False)
    fc_h = forecast.compute_forecast(healthy, today=today)
    assert fc_h.value_at_risk == 0.0
    assert fc_h.priority_score == 0.0

    # Day 0 (just started): too_early=True, priority_score=0.0
    day0 = _make_diagnosis(start_date="2026-12-26", delivered=0)
    fc_0 = forecast.compute_forecast(day0, today=today)
    assert fc_0.too_early is True
    assert fc_0.priority_score == 0.0

    # Last day (ends today): is_last_day=True, max(days_left, 1) = 1
    last_day = _make_diagnosis(end_date="2026-12-26")
    fc_last = forecast.compute_forecast(last_day, today=today)
    assert fc_last.is_last_day is True
    assert fc_last.remaining_impressions == 700_000
    assert fc_last.priority_score > fc.priority_score
