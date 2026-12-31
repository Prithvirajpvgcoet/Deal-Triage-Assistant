"""M3 Forecast and Priority calculations."""

from __future__ import annotations

from datetime import date

from app.core.schemas import Diagnosis, ForecastResult


def compute_forecast(
    diagnosis: Diagnosis,
    today: date,
    pg_weight: float = 1.5,
    pmp_weight: float = 1.0,
) -> ForecastResult:
    """Compute M3 forecast delivery, projected shortfall, value at risk, and priority score."""
    info = diagnosis.deal_info
    perf = diagnosis.performance_summary

    start_date = date.fromisoformat(info.start_date)
    end_date = date.fromisoformat(info.end_date)

    total_days = max((end_date - start_date).days, 1)
    days_elapsed = max(0, min((today - start_date).days, total_days))
    days_left = max((end_date - today).days, 0)
    remaining_impressions = max(0, info.target - perf.delivered)
    is_flagged = len(diagnosis.root_causes) > 0
    is_last_day = days_left == 0

    weight = pg_weight if info.deal_type.upper() == "PG" else pmp_weight
    required_daily_rate = remaining_impressions / max(days_left, 1)

    if days_elapsed < 1:
        return ForecastResult(
            too_early=True,
            is_last_day=is_last_day,
            is_flagged=is_flagged,
            forecast_delivery=0.0,
            projected_shortfall=0.0,
            value_at_risk=0.0,
            required_daily_rate=round(required_daily_rate, 2),
            remaining_impressions=remaining_impressions,
            days_elapsed=days_elapsed,
            days_left=days_left,
            total_days=total_days,
            deal_type_weight=weight,
            priority_score=0.0,
        )

    forecast_delivery = min(float(info.target), (perf.delivered / days_elapsed) * total_days)
    projected_shortfall = max(0.0, float(info.target) - forecast_delivery)
    raw_value_at_risk = projected_shortfall * info.cpm / 1000.0

    # Only flagged deals count towards value at risk total and priority ranking
    value_at_risk = raw_value_at_risk if is_flagged else 0.0
    priority_score = (value_at_risk / max(days_left, 1)) * weight if is_flagged else 0.0

    return ForecastResult(
        too_early=False,
        is_last_day=is_last_day,
        is_flagged=is_flagged,
        forecast_delivery=round(forecast_delivery, 2),
        projected_shortfall=round(projected_shortfall, 2),
        value_at_risk=round(value_at_risk, 2),
        required_daily_rate=round(required_daily_rate, 2),
        remaining_impressions=remaining_impressions,
        days_elapsed=days_elapsed,
        days_left=days_left,
        total_days=total_days,
        deal_type_weight=weight,
        priority_score=round(priority_score, 4),
    )
