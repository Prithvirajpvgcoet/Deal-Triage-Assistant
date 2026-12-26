"""Regex-based numeric factuality checker for LLM-generated drafts."""

from __future__ import annotations

import re
from datetime import date

from app.core.schemas import Diagnosis, Draft
from app.services.ranker import DEFAULT_TODAY

_NUMBER_RE = re.compile(r"(?<![A-Za-z0-9_])[-+]?\d[\d,]*(?:\.\d+)?%?")


def _extract_numbers(text: str) -> list[tuple[str, float]]:
    """Extract numeric tokens and their float values from text."""
    results: list[tuple[str, float]] = []
    for match in _NUMBER_RE.finditer(text):
        raw = match.group(0)
        # Skip date-like fragments if part of ISO date YYYY-MM-DD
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
    ref_today = today or DEFAULT_TODAY
    info = diagnosis.deal_info
    perf = diagnosis.performance_summary

    start_date = date.fromisoformat(info.start_date)
    end_date = date.fromisoformat(info.end_date)
    total_days = max((end_date - start_date).days, 1)
    days_elapsed = max(0, min((ref_today - start_date).days, total_days))
    days_left = max((end_date - ref_today).days, 0)

    expected = info.target * days_elapsed / total_days
    shortfall = max(0.0, 1.0 - (perf.delivered / expected)) if expected > 0 else 0.0
    revenue_at_risk = max(0.0, (info.target - perf.delivered) * info.cpm / 1000.0)
    remaining_impressions = max(0, info.target - perf.delivered)

    values: list[float] = [
        float(info.target),
        float(info.cpm),
        float(info.floor),
        float(perf.delivered),
        float(perf.expected_delivery),
        float(perf.pace_pct),
        float(perf.avg_bid),
        float(perf.bid_rate),
        round(perf.bid_rate * 100.0, 4),
        float(perf.bid_requests),
        float(diagnosis.score),
        float(diagnosis.shortfall),
        round(diagnosis.shortfall * 100.0, 4),
        float(diagnosis.revenue_at_risk),
        float(expected),
        float(shortfall),
        round(shortfall * 100.0, 4),
        float(revenue_at_risk),
        float(remaining_impressions),
        float(total_days),
        float(days_elapsed),
        float(days_left),
        0.05,  # known rule threshold for low_bid_rate
        5.0,   # 0.05 as percentage
        90.0,  # known rule threshold for pacing
        100.0,
    ]
    return values


def _is_close(candidate: float, allowed: list[float]) -> bool:
    for ref in allowed:
        if abs(candidate - ref) <= 0.05:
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
