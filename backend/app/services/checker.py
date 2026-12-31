"""Regex-based numeric factuality checker for LLM drafts and human edits."""

from __future__ import annotations

import os
import re
from datetime import date

from app.core.schemas import Diagnosis, Draft
from app.services.forecast import compute_forecast

_NUMBER_RE = re.compile(r"(?<![A-Za-z0-9_])[-+]?\d[\d,]*(?:\.\d+)?%?")


def _default_today() -> date:
    return date.fromisoformat(os.getenv("REFERENCE_TODAY", "2026-12-26"))


def _extract_numbers(text: str) -> list[tuple[str, float]]:
    """Extract numeric tokens and their float values from text."""
    results: list[tuple[str, float]] = []
    for match in _NUMBER_RE.finditer(text):
        raw = match.group(0)
        start, end = match.span()
        if start > 0 and text[start - 1] == "-" and raw.isdigit():
            continue
        if end < len(text) and text[end] == "-" and raw.isdigit():
            continue
        cleaned = raw.rstrip("%").replace(",", "")
        try:
            results.append((raw, float(cleaned)))
        except ValueError:
            continue
    return results


def _allowed_values(diagnosis: Diagnosis, today: date | None = None) -> list[float]:
    """Collect all source values and computed values from the diagnosis."""
    ref_today = today or _default_today()
    info = diagnosis.deal_info
    perf = diagnosis.performance_summary
    fc = diagnosis.forecast or compute_forecast(diagnosis, today=ref_today)

    delivered_pct = (perf.delivered / info.target * 100.0) if info.target > 0 else 0.0
    expected_pct = (
        (perf.expected_delivery / info.target * 100.0) if info.target > 0 else 0.0
    )

    values: list[float] = [
        float(info.target),
        float(info.cpm),
        float(info.floor),
        float(perf.delivered),
        float(perf.expected_delivery),
        float(perf.pace_pct),
        float(delivered_pct),
        float(expected_pct),
        float(perf.avg_bid),
        float(perf.bid_rate),
        round(perf.bid_rate * 100.0, 4),
        float(perf.bid_requests),
        float(diagnosis.score),
        float(diagnosis.shortfall),
        round(diagnosis.shortfall * 100.0, 4),
        float(diagnosis.revenue_at_risk),
        float(fc.forecast_delivery),
        float(fc.projected_shortfall),
        float(fc.value_at_risk),
        float(fc.required_daily_rate),
        float(fc.remaining_impressions),
        float(fc.days_elapsed),
        float(fc.days_left),
        float(fc.total_days),
        0.05,  # rule threshold
        5.0,   # 5% threshold
        90.0,  # pacing threshold
        100.0,
    ]
    return values


def _is_close(candidate: float, allowed: list[float]) -> bool:
    for ref in allowed:
        if abs(candidate - ref) <= 0.1:
            return True
    return False


def find_unmatched_numbers(
    text_or_draft: str | Draft,
    diagnosis: Diagnosis,
    today: date | None = None,
) -> list[str]:
    """Return any numeric tokens in the draft that do not match source/computed values."""
    if isinstance(text_or_draft, Draft):
        combined = "\n".join(
            [text_or_draft.summary, text_or_draft.next_action, text_or_draft.client_note]
        )
    else:
        combined = text_or_draft

    allowed = _allowed_values(diagnosis, today=today)
    unmatched: list[str] = []
    for raw, val in _extract_numbers(combined):
        if not _is_close(val, allowed):
            unmatched.append(raw)
    return unmatched


def verify(
    text_or_draft: str | Draft,
    diagnosis: Diagnosis,
    today: date | None = None,
) -> bool:
    """Return True iff every number in the draft matches source or computed values."""
    return len(find_unmatched_numbers(text_or_draft, diagnosis, today=today)) == 0
