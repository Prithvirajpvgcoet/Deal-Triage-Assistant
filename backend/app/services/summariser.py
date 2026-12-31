"""M4 LLM summariser with placeholder validation and deterministic template fallback."""

from __future__ import annotations

import json
import logging
from datetime import date
from typing import Any

import httpx

from app.core.schemas import AudienceType, Diagnosis, Draft
from app.services.templates import (
    build_fallback_templates,
    build_placeholders,
    render_template,
    validate_model_template,
)

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "You are an ad-operations Deal Triage Assistant. "
    "Write templates using ONLY placeholders from the allowed list — NEVER type raw digits "
    "or invent numbers. Allowed placeholders: {deal_id}, {deal_name}, {deal_type}, {buyer}, "
    "{dsp}, {publisher}, {target}, {delivered}, {remaining}, {delivered_pct}, {pace_pct}, "
    "{cpm}, {floor}, {avg_bid}, {bid_rate_pct}, {bid_requests}, {days_left}, {value_at_risk}. "
    'Return valid JSON with keys: "summary", "next_action", "client_note".'
)


class Summariser:
    """Generates buyer, dsp, or internal Drafts using placeholder templates."""

    def __init__(
        self,
        model_name: str = "qwen/qwen-2.5-7b-instruct",
        base_url: str = "https://openrouter.ai/api/v1",
        api_key: str = "",
        provider: str = "fallback",
        timeout: float = 30.0,
        today: date | None = None,
    ) -> None:
        self.model_name = model_name
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.provider = provider.lower()
        self.timeout = timeout
        self.today = today or date(2026, 12, 26)

    async def draft(
        self,
        diagnosis: Diagnosis,
        audience: AudienceType = "buyer",
        today: date | None = None,
    ) -> Draft:
        """Produce a grounded Draft for the requested audience."""
        ref_today = today or self.today
        placeholders = build_placeholders(diagnosis, today=ref_today)
        allowed_keys = set(placeholders.keys())

        raw_templates: dict[str, str] | None = None

        if self.provider == "ollama":
            try:
                raw_templates = await self._call_ollama(diagnosis, audience)
            except Exception as exc:
                logger.warning("Ollama call failed (%s); falling back to template.", exc)
        elif self.provider == "openai":
            try:
                raw_templates = await self._call_openai(diagnosis, audience)
            except Exception as exc:
                logger.warning("OpenAI-compatible call failed (%s); falling back to template.", exc)

        if raw_templates is not None:
            combined = "\n".join(
                str(raw_templates.get(k, "")) for k in ("summary", "next_action", "client_note")
            )
            template_errors = validate_model_template(combined, allowed_keys)
            if template_errors:
                logger.warning(
                    "Model template rejected (%s); falling back to safe template.",
                    "; ".join(template_errors),
                )
                raw_templates = None

        if raw_templates is None:
            raw_templates = build_fallback_templates(diagnosis, audience=audience)

        return Draft(
            deal_id=diagnosis.deal_id,
            audience=audience,
            summary=render_template(str(raw_templates.get("summary", "")), placeholders),
            next_action=render_template(str(raw_templates.get("next_action", "")), placeholders),
            client_note=render_template(str(raw_templates.get("client_note", "")), placeholders),
        )

    async def _call_ollama(
        self, diagnosis: Diagnosis, audience: AudienceType
    ) -> dict[str, Any]:
        payload = {
            "model": self.model_name,
            "stream": False,
            "format": "json",
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": f"Audience: {audience}\nDiagnosis JSON:\n{diagnosis.model_dump_json()}",
                },
            ],
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(f"{self.base_url}/api/chat", json=payload)
            resp.raise_for_status()
            return json.loads(resp.json()["message"]["content"])

    async def _call_openai(
        self, diagnosis: Diagnosis, audience: AudienceType
    ) -> dict[str, Any]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        payload = {
            "model": self.model_name,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": f"Audience: {audience}\nDiagnosis JSON:\n{diagnosis.model_dump_json()}",
                },
            ],
        }
        base = self.base_url[:-3] if self.base_url.endswith("/v1") else self.base_url
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(
                f"{base}/v1/chat/completions", headers=headers, json=payload
            )
            resp.raise_for_status()
            return json.loads(resp.json()["choices"][0]["message"]["content"])

    async def assist(
        self,
        diagnosis: Diagnosis,
        audience: AudienceType,
        current_text: str,
        instruction: str,
        today: date | None = None,
    ) -> tuple[str, str]:
        """Refine a message using LLM (with placeholder safety) or deterministic fallback.

        Returns (suggested_text, provider_used).
        """
        ref_today = today or self.today
        placeholders = build_placeholders(diagnosis, today=ref_today)
        allowed_keys = set(placeholders.keys())

        assist_system = (
            "You are an ad-operations Deal Triage Assistant helping refine a message. "
            "Write a template using ONLY placeholders from the allowed list — NEVER type raw "
            "digits or invent numbers. Allowed placeholders: {deal_id}, {deal_name}, {deal_type}, "
            "{buyer}, {dsp}, {publisher}, {target}, {delivered}, {remaining}, {delivered_pct}, "
            "{pace_pct}, {cpm}, {floor}, {avg_bid}, {bid_rate_pct}, {bid_requests}, {days_left}, "
            '{value_at_risk}. Return valid JSON with a single key: "message".'
        )
        user_msg = (
            f"Audience: {audience}\n"
            f"Instruction: {instruction}\n"
            f"Current message: {current_text}\n"
            f"Diagnosis JSON:\n{diagnosis.model_dump_json()}"
        )

        raw_template: str | None = None
        provider_used = "fallback"

        if self.provider == "ollama":
            try:
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    resp = await client.post(
                        f"{self.base_url}/api/chat",
                        json={
                            "model": self.model_name,
                            "stream": False,
                            "format": "json",
                            "messages": [
                                {"role": "system", "content": assist_system},
                                {"role": "user", "content": user_msg},
                            ],
                        },
                    )
                    resp.raise_for_status()
                    raw_template = json.loads(resp.json()["message"]["content"]).get("message")
                    provider_used = "llm"
            except Exception as exc:
                logger.warning("Ollama assist failed (%s); using fallback.", exc)
        elif self.provider == "openai":
            try:
                headers = {"Content-Type": "application/json"}
                if self.api_key:
                    headers["Authorization"] = f"Bearer {self.api_key}"
                base = self.base_url[:-3] if self.base_url.endswith("/v1") else self.base_url
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    resp = await client.post(
                        f"{base}/v1/chat/completions",
                        headers=headers,
                        json={
                            "model": self.model_name,
                            "response_format": {"type": "json_object"},
                            "messages": [
                                {"role": "system", "content": assist_system},
                                {"role": "user", "content": user_msg},
                            ],
                        },
                    )
                    resp.raise_for_status()
                    raw_template = json.loads(
                        resp.json()["choices"][0]["message"]["content"]
                    ).get("message")
                    provider_used = "llm"
            except Exception as exc:
                logger.warning("OpenAI-compatible assist failed (%s); using fallback.", exc)

        if raw_template:
            errors = validate_model_template(str(raw_template), allowed_keys)
            if errors:
                logger.warning("Assist template rejected (%s); using fallback.", "; ".join(errors))
                raw_template = None
                provider_used = "fallback"

        if not raw_template:
            inst = instruction.lower()
            if "concise" in inst or "short" in inst:
                raw_template = (
                    "{deal_id} ({delivered_pct} delivered, {days_left} days left): "
                    "avg bid {avg_bid} vs {floor} floor. Can we adjust to unblock delivery?"
                )
            elif "urgent" in inst or "escalat" in inst:
                raw_template = (
                    "Urgent — {deal_id} has {days_left} days left with {remaining} impressions "
                    "({value_at_risk} at risk). Avg bid is {avg_bid} vs {floor} floor. "
                    "Please prioritize a fix today."
                )
            elif "polite" in inst or "collab" in inst:
                raw_template = (
                    "Hi {buyer} / {dsp} team — hope you're well! Quick check on {deal_id}: "
                    "we're at {delivered} of {target} impressions ({delivered_pct}) with "
                    "{days_left} days left. Would you be able to review the {avg_bid} avg bid "
                    "against the {floor} floor?"
                )
            else:
                raw_template = build_fallback_templates(diagnosis, audience=audience)["client_note"]

        return render_template(str(raw_template), placeholders), provider_used
