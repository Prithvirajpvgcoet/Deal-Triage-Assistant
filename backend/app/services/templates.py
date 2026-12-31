"""M4 placeholder templates and template-safety validator."""

from __future__ import annotations

import re
from datetime import date
from typing import Any

from app.core.schemas import AudienceType, Diagnosis
from app.services.forecast import compute_forecast

_PLACEHOLDER_RE = re.compile(r"\{([a-zA-Z_][a-zA-Z0-9_]*)\}")
_TYPED_DIGIT_RE = re.compile(r"\d")


def build_placeholders(diagnosis: Diagnosis, today: date) -> dict[str, Any]:
    """Build the authoritative placeholder dictionary from a Diagnosis."""
    info = diagnosis.deal_info
    perf = diagnosis.performance_summary
    fc = diagnosis.forecast or compute_forecast(diagnosis, today=today)

    delivered_pct = (
        round((perf.delivered / info.target) * 100, 1) if info.target > 0 else 0.0
    )

    return {
        "deal_id": info.deal_id,
        "deal_name": info.name or info.deal_id,
        "deal_type": info.deal_type,
        "buyer": info.buyer,
        "dsp": info.dsp,
        "publisher": info.publisher,
        "target": f"{info.target:,}",
        "delivered": f"{perf.delivered:,}",
        "remaining": f"{fc.remaining_impressions:,}",
        "delivered_pct": f"{delivered_pct}%",
        "pace_pct": f"{perf.pace_pct}%",
        "cpm": f"${info.cpm:.2f}",
        "floor": f"${info.floor:.2f}",
        "avg_bid": f"${perf.avg_bid:.2f}",
        "bid_rate_pct": f"{round(perf.bid_rate * 100, 1)}%",
        "bid_requests": f"{perf.bid_requests:,}",
        "days_left": str(fc.days_left),
        "value_at_risk": f"${fc.value_at_risk:,.2f}",
    }


def validate_model_template(template_text: str, allowed_keys: set[str]) -> list[str]:
    """Reject a model-written template if it contains typed digits or unknown placeholders."""
    errors: list[str] = []
    # Strip valid placeholders before checking for typed digits
    without_placeholders = _PLACEHOLDER_RE.sub("", template_text)
    if _TYPED_DIGIT_RE.search(without_placeholders):
        errors.append("Template contains typed digits instead of placeholders.")

    for match in _PLACEHOLDER_RE.finditer(template_text):
        key = match.group(1)
        if key not in allowed_keys:
            errors.append(f"Unknown placeholder '{{{key}}}'.")
    return errors


def render_template(template_text: str, placeholders: dict[str, Any]) -> str:
    """Fill placeholders into a validated template."""
    return _PLACEHOLDER_RE.sub(
        lambda m: str(placeholders.get(m.group(1), m.group(0))), template_text
    )


def build_fallback_templates(
    diagnosis: Diagnosis, audience: AudienceType
) -> dict[str, str]:
    """Return deterministic placeholder-based templates for buyer, dsp, or internal."""
    causes = diagnosis.root_causes
    if causes:
        cause_titles = "; ".join(c.shown_as or c.code for c in causes)
        first_action = causes[0].recommended_action or "Review deal setup."
    else:
        cause_titles = "No single rule triggered; cause unclear"
        first_action = "Monitor delivery and buyer pacing."

    summary = (
        "{deal_id} ({deal_type}) has delivered {delivered} of {target} impressions "
        "({delivered_pct}, {pace_pct} of expected pace) with {days_left} days left. "
        f"Diagnosis: {cause_titles}."
    )
    next_action = f"{first_action} Remaining to deliver: {{remaining}} impressions."

    if audience == "dsp":
        client_note = (
            "Hi {dsp} team, deal {deal_id} for {buyer} has delivered {delivered} of {target} "
            "impressions ({delivered_pct}) with {days_left} days left. Bid rate is {bid_rate_pct} "
            "and average bid is {avg_bid} against a {floor} floor. Could you inspect bidder logs?"
        )
    elif audience == "internal":
        client_note = (
            "Internal triage note for {deal_id} ({deal_type}, {buyer} / {publisher}): "
            "{delivered} of {target} delivered ({delivered_pct}), {value_at_risk} value at risk, "
            "{days_left} days left. Next step: " + first_action
        )
    else:
        # buyer
        if causes and causes[0].code == "high_floor":
            client_note = (
                "Hi team, {deal_id} has delivered {delivered} of {target} impressions "
                "({delivered_pct}) and has {days_left} days left. The average bid of {avg_bid} "
                "is below the {floor} floor. Can you raise the bid?"
            )
        elif causes and causes[0].code == "blocked_creative":
            client_note = (
                "Hi team, {deal_id} has delivered {delivered} of {target} impressions "
                "({delivered_pct}) with {days_left} days left. The creative is currently blocked. "
                "Can you resubmit an approved creative?"
            )
        else:
            client_note = (
                "Hi team, {deal_id} has delivered {delivered} of {target} impressions "
                "({delivered_pct}) with {days_left} days left. Average bid is {avg_bid} vs "
                "{floor} floor and bid rate is {bid_rate_pct}. Could you review delivery?"
            )

    return {
        "summary": summary,
        "next_action": next_action,
        "client_note": client_note,
    }
