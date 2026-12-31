"""LLM summariser behind a unified interface (Ollama, OpenAI-compatible, or deterministic fallback)."""

from __future__ import annotations

import json
import logging
from typing import Any

import httpx

from app.core.schemas import Diagnosis, Draft

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = (
    "You are an ad-operations Deal Triage Assistant. "
    "Use ONLY the supplied JSON. Invent NO figures or dates. "
    "Return valid JSON with exactly three string keys: "
    '"summary", "next_action", and "client_note". '
    "If root_causes is empty or the cause is unclear, explicitly state that the cause is unclear."
)


class Summariser:
    """Generates summary, next_action, and client_note drafts from a Diagnosis."""

    def __init__(
        self,
        model_name: str = "qwen2.5:7b",
        base_url: str = "http://localhost:11434",
        api_key: str = "",
        provider: str = "fallback",
        timeout: float = 30.0,
    ) -> None:
        self.model_name = model_name
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.provider = provider.lower()
        self.timeout = timeout

    async def draft(self, diagnosis: Diagnosis) -> Draft:
        """Produce a Draft for a diagnosed deal."""
        if self.provider == "ollama":
            try:
                data = await self._call_ollama(diagnosis)
                return self._to_draft(diagnosis.deal_id, data)
            except Exception as exc:
                logger.warning("Ollama call failed (%s); falling back to template.", exc)
        elif self.provider == "openai":
            try:
                data = await self._call_openai(diagnosis)
                return self._to_draft(diagnosis.deal_id, data)
            except Exception as exc:
                logger.warning("OpenAI-compatible call failed (%s); falling back to template.", exc)

        return self._fallback_draft(diagnosis)

    async def _call_ollama(self, diagnosis: Diagnosis) -> dict[str, Any]:
        payload = {
            "model": self.model_name,
            "stream": False,
            "format": "json",
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": diagnosis.model_dump_json()},
            ],
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(f"{self.base_url}/api/chat", json=payload)
            resp.raise_for_status()
            content = resp.json()["message"]["content"]
            return json.loads(content)

    async def _call_openai(self, diagnosis: Diagnosis) -> dict[str, Any]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        payload = {
            "model": self.model_name,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": diagnosis.model_dump_json()},
            ],
        }
        base = self.base_url[:-3] if self.base_url.endswith("/v1") else self.base_url
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(
                f"{base}/v1/chat/completions", headers=headers, json=payload
            )
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"]
            return json.loads(content)

    @staticmethod
    def _to_draft(deal_id: str, data: dict[str, Any]) -> Draft:
        return Draft(
            deal_id=deal_id,
            summary=str(data.get("summary", "")),
            next_action=str(data.get("next_action", "")),
            client_note=str(data.get("client_note", "")),
        )

    @staticmethod
    def _fallback_draft(diagnosis: Diagnosis) -> Draft:
        info = diagnosis.deal_info
        perf = diagnosis.performance_summary
        causes = diagnosis.root_causes

        if causes:
            cause_codes = ", ".join(c.code for c in causes)
            actions = " ".join(c.recommended_action for c in causes)
            cause_sentence = f"Identified root cause(s): {cause_codes}."
        else:
            cause_sentence = "The root cause is unclear from current telemetry."
            actions = "Review buyer DSP logs and pacing settings manually."

        summary = (
            f"Deal {info.deal_id} is {perf.status}, delivering {perf.delivered} of "
            f"{info.target} target impressions ({perf.pace_pct}% pace) at {info.cpm} CPM. "
            f"{cause_sentence}"
        )
        next_action = f"Recommended action for {info.deal_id}: {actions}"
        client_note = (
            f"Hi team, deal {info.deal_id} has delivered {perf.delivered} impressions "
            f"against a {info.target} target (pace {perf.pace_pct}%). {cause_sentence} "
            f"{actions}"
        )
        return Draft(
            deal_id=info.deal_id,
            summary=summary,
            next_action=next_action,
            client_note=client_note,
        )
