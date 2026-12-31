"""Simplified deterministic urgency ranker backed by M3 forecast."""

from __future__ import annotations

from datetime import date

from app.core.schemas import Diagnosis
from app.services.forecast import compute_forecast


def compute_metrics(
    diagnosis: Diagnosis,
    today: date,
    pg_weight: float = 1.5,
    pmp_weight: float = 1.0,
) -> tuple[float, float, float]:
    """Return (priority_score, projected_shortfall_ratio, value_at_risk)."""
    fc = compute_forecast(diagnosis, today=today, pg_weight=pg_weight, pmp_weight=pmp_weight)
    diagnosis.forecast = fc
    shortfall_ratio = (
        round(fc.projected_shortfall / diagnosis.deal_info.target, 4)
        if diagnosis.deal_info.target > 0
        else 0.0
    )
    return fc.priority_score, shortfall_ratio, fc.value_at_risk


def score(
    diagnosis: Diagnosis,
    today: date,
    pg_weight: float = 1.5,
    pmp_weight: float = 1.0,
) -> float:
    """Return the deterministic priority score for a diagnosis."""
    priority, _, _ = compute_metrics(
        diagnosis, today=today, pg_weight=pg_weight, pmp_weight=pmp_weight
    )
    return priority
