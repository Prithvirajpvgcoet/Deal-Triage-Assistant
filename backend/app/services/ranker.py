"""Deterministic urgency ranker for diagnosed advertising deals."""

from __future__ import annotations

from datetime import date

from app.core.schemas import Diagnosis

DEFAULT_TODAY = date(2026, 12, 26)


def compute_metrics(diagnosis: Diagnosis, today: date | None = None) -> tuple[float, float, float]:
    """Compute (score, shortfall, revenue_at_risk) using the plan's exact formula."""
    ref_today = today or DEFAULT_TODAY
    info = diagnosis.deal_info
    perf = diagnosis.performance_summary

    start_date = date.fromisoformat(info.start_date)
    end_date = date.fromisoformat(info.end_date)

    total_days = max((end_date - start_date).days, 1)
    days_elapsed = max(0, min((ref_today - start_date).days, total_days))
    days_left = max((end_date - ref_today).days, 0)

    expected_delivery = info.target * days_elapsed / total_days
    if expected_delivery > 0:
        shortfall = max(0.0, 1.0 - (perf.delivered / expected_delivery))
    else:
        shortfall = 0.0

    revenue_at_risk = max(0.0, (info.target - perf.delivered) * info.cpm / 1000.0)
    urgency_score = revenue_at_risk * shortfall / max(days_left, 1)

    return round(urgency_score, 4), round(shortfall, 4), round(revenue_at_risk, 2)


def score(diagnosis: Diagnosis, today: date | None = None) -> float:
    """Return the deterministic urgency score for a diagnosis."""
    urgency_score, _, _ = compute_metrics(diagnosis, today=today)
    return urgency_score
