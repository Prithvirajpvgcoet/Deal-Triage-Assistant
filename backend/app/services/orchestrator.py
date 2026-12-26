"""Orchestrator: parallel MCP calls with limits, timeouts, retries, ranking, and drafting."""

from __future__ import annotations

import asyncio
from datetime import date

from app.core.schemas import Diagnosis
from app.db.repository import Repository
from app.services import checker, ranker
from app.services.mcp_client import MCPClient
from app.services.summariser import Summariser


class Orchestrator:
    """Coordinates parallel deal diagnosis, ranking, drafting, checking, and persistence."""

    def __init__(
        self,
        mcp_client: MCPClient,
        summariser: Summariser,
        repository: Repository,
        max_parallel: int = 10,
        timeout: float = 10.0,
        max_retries: int = 2,
        top_k_drafts: int = 10,
        today: date | None = None,
    ) -> None:
        self.mcp_client = mcp_client
        self.summariser = summariser
        self.repository = repository
        self.max_parallel = max_parallel
        self.timeout = timeout
        self.max_retries = max_retries
        self.top_k_drafts = top_k_drafts
        self.today = today

    async def _diagnose_with_retry(
        self,
        semaphore: asyncio.Semaphore,
        deal_id: str,
        delay_ms: int | None = None,
    ) -> tuple[str, Diagnosis | None, str | None]:
        """Run a single deal diagnosis bounded by semaphore, timeout, and retries."""
        last_error: str | None = None
        async with semaphore:
            for attempt in range(self.max_retries + 1):
                try:
                    diag = await asyncio.wait_for(
                        self.mcp_client.diagnose(deal_id, delay_ms=delay_ms),
                        timeout=self.timeout,
                    )
                    return deal_id, diag, None
                except asyncio.TimeoutError:
                    last_error = f"Timed out after {self.timeout}s (attempt {attempt + 1})"
                except Exception as exc:
                    last_error = str(exc) or exc.__class__.__name__
        return deal_id, None, last_error

    async def run_scan(
        self,
        scan_id: str,
        deal_ids: list[str],
        delay_ms: int | None = None,
    ) -> tuple[list[Diagnosis], list[tuple[str, str]]]:
        """Scan all deal IDs in parallel, rank, draft top deals, check numbers, and persist."""
        semaphore = asyncio.Semaphore(self.max_parallel)
        tasks = [
            self._diagnose_with_retry(semaphore, deal_id, delay_ms=delay_ms)
            for deal_id in deal_ids
        ]
        results = await asyncio.gather(*tasks)

        diagnoses: list[Diagnosis] = []
        errors: list[tuple[str, str]] = []

        for deal_id, diag, err in results:
            if err is not None or diag is None:
                errors.append((deal_id, err or "Unknown error"))
                await self.repository.save_diagnosis(
                    scan_id=scan_id,
                    deal_id=deal_id,
                    raw_json=None,
                    score=0.0,
                    error=err or "Unknown error",
                )
            else:
                urgency, shortfall, rev_risk = ranker.compute_metrics(diag, today=self.today)
                diag.score = urgency
                diag.shortfall = shortfall
                diag.revenue_at_risk = rev_risk
                diagnoses.append(diag)

        diagnoses.sort(key=lambda d: d.score, reverse=True)

        # Persist diagnoses in ranked order and draft top K deals
        saved_diag_rows = []
        for diag in diagnoses:
            row = await self.repository.save_diagnosis(
                scan_id=scan_id,
                deal_id=diag.deal_id,
                raw_json=diag.model_dump(),
                score=diag.score,
                error=None,
            )
            saved_diag_rows.append((row, diag))

        # Draft top K deals (prioritizing deals with score > 0 or root causes)
        for row, diag in saved_diag_rows[: self.top_k_drafts]:
            draft = await self.summariser.draft(diag)
            unmatched = checker.find_unmatched_numbers(draft, diag, today=self.today)
            draft.passed = len(unmatched) == 0
            draft.unmatched_numbers = unmatched
            await self.repository.save_draft(
                diagnosis_id=row.id,
                summary=draft.summary,
                next_action=draft.next_action,
                client_note=draft.client_note,
                passed=draft.passed,
            )

        await self.repository.update_scan_status(scan_id, "completed")
        return diagnoses, errors
