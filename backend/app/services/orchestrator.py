"""Orchestrator v2: parallel MCP calls, M3 forecast/ranking, M4 drafting, M5 case lifecycle."""

from __future__ import annotations

import asyncio
import logging
from datetime import date

from app.core.logging import deal_id_var, scan_id_var
from app.core.schemas import Diagnosis
from app.db.repository import Repository
from app.services import checker, ranker
from app.services.mcp_client import MCPClient
from app.services.summariser import Summariser

logger = logging.getLogger(__name__)


class Orchestrator:
    """Coordinates parallel deal diagnosis, forecasting, case lifecycle, drafting, and checking."""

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
        pg_weight: float = 1.5,
        pmp_weight: float = 1.0,
    ) -> None:
        self.mcp_client = mcp_client
        self.summariser = summariser
        self.repository = repository
        self.max_parallel = max_parallel
        self.timeout = timeout
        self.max_retries = max_retries
        self.top_k_drafts = top_k_drafts
        self.today = today or date(2026, 12, 26)
        self.pg_weight = pg_weight
        self.pmp_weight = pmp_weight

    async def _diagnose_with_retry(
        self,
        semaphore: asyncio.Semaphore,
        deal_id: str,
        delay_ms: int | None = None,
    ) -> tuple[str, Diagnosis | None, str | None]:
        deal_token = deal_id_var.set(deal_id)
        last_error: str | None = None
        try:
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
                        logger.warning(last_error)
                    except Exception as exc:
                        last_error = str(exc) or exc.__class__.__name__
                        logger.warning("Attempt %d failed: %s", attempt + 1, last_error)
            return deal_id, None, last_error
        finally:
            deal_id_var.reset(deal_token)

    async def run_scan(
        self,
        scan_id: str,
        deal_ids: list[str],
        delay_ms: int | None = None,
    ) -> tuple[list[Diagnosis], list[tuple[str, str]]]:
        """Scan all deal IDs in parallel, compute forecast/priority, update cases, and draft top K."""
        scan_token = scan_id_var.set(scan_id)
        try:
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
                    priority, shortfall_ratio, rev_risk = ranker.compute_metrics(
                        diag,
                        today=self.today,
                        pg_weight=self.pg_weight,
                        pmp_weight=self.pmp_weight,
                    )
                    diag.score = priority
                    diag.shortfall = shortfall_ratio
                    diag.revenue_at_risk = rev_risk
                    diagnoses.append(diag)

            diagnoses.sort(key=lambda d: d.score, reverse=True)

            saved_diag_rows = []
            for diag in diagnoses:
                deal_token = deal_id_var.set(diag.deal_id)
                try:
                    case = await self.repository.upsert_case_for_diagnosis(
                        deal_id=diag.deal_id,
                        diagnosis=diag,
                        today=self.today,
                    )
                    row = await self.repository.save_diagnosis(
                        scan_id=scan_id,
                        deal_id=diag.deal_id,
                        raw_json=diag.model_dump(),
                        score=diag.score,
                        error=None,
                        case_id=case.id if case else None,
                        forecast_json=diag.forecast.model_dump() if diag.forecast else None,
                    )
                    saved_diag_rows.append((row, diag))
                finally:
                    deal_id_var.reset(deal_token)

            # Draft top K flagged deals during scan
            flagged_rows = [
                (row, diag) for row, diag in saved_diag_rows if len(diag.root_causes) > 0
            ]
            for row, diag in flagged_rows[: self.top_k_drafts]:
                draft = await self.summariser.draft(diag, audience="buyer", today=self.today)
                unmatched = checker.find_unmatched_numbers(draft, diag, today=self.today)
                draft.passed = len(unmatched) == 0
                draft.unmatched_numbers = unmatched
                await self.repository.save_draft(
                    diagnosis_id=row.id,
                    summary=draft.summary,
                    next_action=draft.next_action,
                    client_note=draft.client_note,
                    passed=draft.passed,
                    audience=draft.audience,
                )

            await self.repository.update_scan_status(scan_id, "completed")
            logger.info(
                "Scan completed: %d diagnosed, %d errors", len(diagnoses), len(errors)
            )
            return diagnoses, errors
        finally:
            scan_id_var.reset(scan_token)
