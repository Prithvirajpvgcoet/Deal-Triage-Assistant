"""FastAPI REST API routes for Deal Triage Assistant."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request

from app.core.schemas import (
    DecisionCreate,
    DecisionOut,
    Diagnosis,
    Draft,
    RankedDealOut,
    ScanCreate,
    ScanCreateResponse,
    ScanDetailResponse,
    ScanErrorOut,
)
from app.services import checker

router = APIRouter()


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/deals/sample")
async def get_sample_deals(request: Request) -> dict[str, Any]:
    """Return available synthetic deal IDs for quick scan launching."""
    deals_path = Path(request.app.state.settings.deals_path)
    if not deals_path.exists():
        return {"deal_ids": [f"DEAL{i:03d}" for i in range(1, 101)]}
    with open(deals_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return {"deal_ids": list(data.keys())}


@router.post("/scans", response_model=ScanCreateResponse, status_code=202)
async def create_scan(payload: ScanCreate, request: Request) -> ScanCreateResponse:
    """Start an asynchronous deal triage scan for the given deal IDs."""
    repo = request.app.state.repository
    orchestrator = request.app.state.orchestrator
    bg_tasks: set[asyncio.Task[Any]] = request.app.state.background_tasks

    scan = await repo.create_scan(status="running")

    async def _run() -> None:
        try:
            await orchestrator.run_scan(scan.id, payload.deal_ids)
        except Exception:
            await repo.update_scan_status(scan.id, "failed")

    task = asyncio.create_task(_run())
    bg_tasks.add(task)
    task.add_done_callback(bg_tasks.discard)

    return ScanCreateResponse(scan_id=scan.id, status=scan.status)


@router.get("/scans/{scan_id}", response_model=ScanDetailResponse)
async def get_scan(scan_id: str, request: Request) -> ScanDetailResponse:
    """Return scan status, ranked deals, drafts, and errors."""
    repo = request.app.state.repository
    scan = await repo.get_scan(scan_id)
    if scan is None:
        raise HTTPException(status_code=404, detail="Scan not found")

    ranked_deals: list[RankedDealOut] = []
    drafts: list[Draft] = []
    errors: list[ScanErrorOut] = []

    sorted_diags = sorted(scan.diagnoses, key=lambda d: d.score, reverse=True)
    for diag_row in sorted_diags:
        if diag_row.error is not None or diag_row.raw_json is None:
            errors.append(
                ScanErrorOut(deal_id=diag_row.deal_id, error=diag_row.error or "Unknown error")
            )
            continue

        draft_out: Draft | None = None
        decision_out: DecisionOut | None = None

        if diag_row.draft is not None:
            unmatched: list[str] = []
            if not diag_row.draft.passed:
                try:
                    diag_obj = Diagnosis.model_validate(diag_row.raw_json)
                    unmatched = checker.find_unmatched_numbers(
                        Draft(
                            deal_id=diag_row.deal_id,
                            summary=diag_row.draft.summary,
                            next_action=diag_row.draft.next_action,
                            client_note=diag_row.draft.client_note,
                        ),
                        diag_obj,
                    )
                except Exception:
                    unmatched = []

            draft_out = Draft(
                id=diag_row.draft.id,
                diagnosis_id=diag_row.id,
                deal_id=diag_row.deal_id,
                summary=diag_row.draft.summary,
                next_action=diag_row.draft.next_action,
                client_note=diag_row.draft.client_note,
                passed=diag_row.draft.passed,
                unmatched_numbers=unmatched,
            )
            drafts.append(draft_out)

            if diag_row.draft.decision is not None:
                dec = diag_row.draft.decision
                decision_out = DecisionOut(
                    id=dec.id,
                    draft_id=dec.draft_id,
                    action=dec.action,  # type: ignore[arg-type]
                    edited_text=dec.edited_text,
                    decided_at=dec.decided_at,
                )

        ranked_deals.append(
            RankedDealOut(
                diagnosis_id=diag_row.id,
                deal_id=diag_row.deal_id,
                score=diag_row.score,
                raw_json=diag_row.raw_json,
                draft=draft_out,
                decision=decision_out,
            )
        )

    return ScanDetailResponse(
        id=scan.id,
        started_at=scan.started_at,
        status=scan.status,
        ranked_deals=ranked_deals,
        drafts=drafts,
        errors=errors,
    )


@router.post("/drafts/{draft_id}/decision", response_model=DecisionOut)
async def decide_draft(
    draft_id: str, payload: DecisionCreate, request: Request
) -> DecisionOut:
    """Record a human reviewer's approve, edit, or reject decision for a draft."""
    if payload.action == "edit" and not (payload.edited_text and payload.edited_text.strip()):
        raise HTTPException(
            status_code=422, detail="edited_text is required when action is 'edit'"
        )

    repo = request.app.state.repository
    decision = await repo.save_decision(
        draft_id=draft_id,
        action=payload.action,
        edited_text=payload.edited_text,
    )
    if decision is None:
        raise HTTPException(status_code=404, detail="Draft not found")

    return DecisionOut(
        id=decision.id,
        draft_id=decision.draft_id,
        action=decision.action,  # type: ignore[arg-type]
        edited_text=decision.edited_text,
        decided_at=decision.decided_at,
    )
