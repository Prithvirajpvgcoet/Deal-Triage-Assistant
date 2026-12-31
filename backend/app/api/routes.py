"""FastAPI REST API v2 routes for Deal Triage Assistant."""

from __future__ import annotations

import asyncio
import json
import time
from datetime import date, datetime
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel

from app.core.schemas import (
    CaseDetailResponse,
    CaseDraftCreate,
    CaseEventOut,
    CaseListResponse,
    CasePatchRequest,
    CaseSendRequest,
    CaseSummaryOut,
    DecisionCreate,
    DecisionOut,
    Diagnosis,
    Draft,
    ForecastResult,
    MessageOut,
    RankedDealOut,
    ScanCreate,
    ScanCreateResponse,
    ScanDetailResponse,
    ScanErrorOut,
)
from app.db.repository import (
    IllegalTransitionError,
    UnapprovedSendError,
    UncheckedApprovalError,
)
from app.services import checker

router = APIRouter()


def _load_sample_deal_ids(deals_path_str: str) -> list[str]:
    deals_path = Path(deals_path_str)
    if not deals_path.exists():
        return [f"DEAL{i:03d}" for i in range(1, 101)]
    with open(deals_path, "r", encoding="utf-8") as f:
        return list(json.load(f).keys())


def _require_demo_mode(request: Request) -> None:
    if not request.app.state.settings.demo_mode:
        raise HTTPException(status_code=404, detail="Demo endpoints are disabled")


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/meta")
async def get_meta(request: Request) -> dict[str, Any]:
    """Reference date and settings the frontend needs."""
    cfg = request.app.state.settings
    return {
        "reference_today": cfg.reference_today,
        "demo_mode": cfg.demo_mode,
        "deal_type_weights": {"PG": cfg.pg_weight, "PMP": cfg.pmp_weight},
        "forecast_assumption": "Forecast assumes the current daily rate continues.",
        "top_k_drafts": cfg.top_k_drafts,
    }


@router.get("/deals/sample")
async def get_sample_deals(request: Request) -> dict[str, Any]:
    return {"deal_ids": _load_sample_deal_ids(request.app.state.settings.deals_path)}


@router.post("/scans", response_model=ScanCreateResponse, status_code=202)
async def create_scan(payload: ScanCreate, request: Request) -> ScanCreateResponse:
    """Scan the given deal IDs, or all deals in deals.json if omitted/empty."""
    repo = request.app.state.repository
    orchestrator = request.app.state.orchestrator
    bg_tasks: set[asyncio.Task[Any]] = request.app.state.background_tasks

    deal_ids = (
        payload.deal_ids
        if payload.deal_ids
        else _load_sample_deal_ids(request.app.state.settings.deals_path)
    )

    scan = await repo.create_scan(status="running")

    async def _run() -> None:
        try:
            await orchestrator.run_scan(scan.id, deal_ids)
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
    today = date.fromisoformat(request.app.state.settings.reference_today)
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

        primary_draft_out: Draft | None = None
        decision_out: DecisionOut | None = None

        for d_row in diag_row.drafts:
            unmatched: list[str] = []
            if not d_row.passed:
                try:
                    diag_obj = Diagnosis.model_validate(diag_row.raw_json)
                    unmatched = checker.find_unmatched_numbers(
                        Draft(
                            deal_id=diag_row.deal_id,
                            audience=d_row.audience,  # type: ignore[arg-type]
                            summary=d_row.summary,
                            next_action=d_row.next_action,
                            client_note=d_row.client_note,
                        ),
                        diag_obj,
                        today=today,
                    )
                except Exception:
                    unmatched = []

            d_out = Draft(
                id=d_row.id,
                diagnosis_id=diag_row.id,
                deal_id=diag_row.deal_id,
                audience=d_row.audience,  # type: ignore[arg-type]
                summary=d_row.summary,
                next_action=d_row.next_action,
                client_note=d_row.client_note,
                passed=d_row.passed,
                unmatched_numbers=unmatched,
            )
            drafts.append(d_out)
            if primary_draft_out is None:
                primary_draft_out = d_out
                if d_row.decision is not None:
                    dec = d_row.decision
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
                case_id=diag_row.case_id,
                deal_id=diag_row.deal_id,
                score=diag_row.score,
                raw_json=diag_row.raw_json,
                draft=primary_draft_out,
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


class ScanSummaryOut(BaseModel):
    id: str
    started_at: datetime
    status: str
    diagnosed_count: int
    error_count: int


@router.get("/scans", response_model=list[ScanSummaryOut])
async def list_scans(request: Request) -> list[ScanSummaryOut]:
    repo = request.app.state.repository
    scans = await repo.list_scans(limit=20)
    return [
        ScanSummaryOut(
            id=s.id,
            started_at=s.started_at,
            status=s.status,
            diagnosed_count=sum(1 for d in s.diagnoses if d.error is None),
            error_count=sum(1 for d in s.diagnoses if d.error is not None),
        )
        for s in scans
    ]


@router.get("/cases", response_model=CaseListResponse)
async def list_cases(
    request: Request,
    tab: str = Query("priority"),
    cause: str | None = Query(None),
    deal_type: str | None = Query(None),
    buyer: str | None = Query(None),
    dsp: str | None = Query(None),
    search: str | None = Query(None),
) -> CaseListResponse:
    """Priority list with filters and totals."""
    repo = request.app.state.repository
    ref_today = date.fromisoformat(request.app.state.settings.reference_today)
    all_cases = await repo.list_cases()

    summaries: list[CaseSummaryOut] = []
    flagged_count = 0
    urgent_ending_soon_count = 0
    total_value_at_risk = 0.0

    for c in all_cases:
        latest_diag = c.diagnoses[-1] if c.diagnoses else None
        raw = latest_diag.raw_json if latest_diag and latest_diag.raw_json else {}
        fc = latest_diag.forecast_json if latest_diag and latest_diag.forecast_json else {}
        info = raw.get("deal_info", {})
        perf = raw.get("performance_summary", {})
        causes = raw.get("root_causes", [])

        target = int(info.get("target", 0))
        delivered = int(perf.get("delivered", 0))
        expected = float(perf.get("expected_delivery", 0.0))
        delivered_pct = round((delivered / target) * 100, 1) if target > 0 else 0.0
        expected_pct = round((expected / target) * 100, 1) if target > 0 else 0.0
        days_left = int(fc.get("days_left", 0))
        val_risk = float(fc.get("value_at_risk", 0.0))
        priority_score = float(fc.get("priority_score", latest_diag.score if latest_diag else 0.0))
        remaining = int(fc.get("remaining_impressions", max(0, target - delivered)))

        primary_cause = causes[0]["code"] if causes else ""
        primary_label = causes[0].get("shown_as", primary_cause) if causes else "Healthy"

        latest_draft = (
            latest_diag.drafts[-1] if latest_diag and latest_diag.drafts else None
        )

        days_waiting = 0
        if c.status == "Waiting" and c.messages:
            last_sent = c.messages[-1].sent_at
            days_waiting = max(0, (ref_today - last_sent.date()).days)

        is_active_flagged = c.status in {"New", "Reopened"} and len(causes) > 0
        if is_active_flagged:
            flagged_count += 1
            total_value_at_risk += val_risk
            if days_left <= 3:
                urgent_ending_soon_count += 1

        summary = CaseSummaryOut(
            id=c.id,
            deal_id=c.deal_id,
            deal_name=info.get("name", c.deal_id),
            deal_type=info.get("deal_type", "PMP"),
            buyer=info.get("buyer", "Unknown Buyer"),
            dsp=info.get("dsp", "Unknown DSP"),
            publisher=info.get("publisher", "Unknown Publisher"),
            status=c.status,  # type: ignore[arg-type]
            owner=c.owner,
            snoozed_until=c.snoozed_until,
            opened_at=c.opened_at,
            closed_at=c.closed_at,
            priority_score=priority_score,
            value_at_risk=val_risk,
            days_left=days_left,
            days_waiting=days_waiting,
            delivered_pct=delivered_pct,
            expected_pct=expected_pct,
            remaining_impressions=remaining,
            primary_cause=primary_cause,
            primary_cause_label=primary_label,
            latest_draft_passed=latest_draft.passed if latest_draft else None,
        )
        summaries.append(summary)

    # Apply tab & facet filters
    filtered = summaries
    if tab == "priority":
        filtered = [s for s in filtered if s.status in {"New", "Reopened"}]
    elif tab == "ending_soon":
        filtered = [
            s
            for s in filtered
            if s.status in {"New", "Reopened"} and s.days_left <= 3
        ]
    elif tab == "waiting":
        filtered = [s for s in filtered if s.status in {"Approved", "Waiting", "Fix applied"}]
    elif tab in {"reports", "resolved"}:
        filtered = [s for s in filtered if s.status in {"Recovered", "Dismissed"}]

    if cause:
        filtered = [s for s in filtered if s.primary_cause == cause]
    if deal_type:
        filtered = [s for s in filtered if s.deal_type.upper() == deal_type.upper()]
    if buyer:
        filtered = [s for s in filtered if s.buyer.lower() == buyer.lower()]
    if dsp:
        filtered = [s for s in filtered if s.dsp.lower() == dsp.lower()]
    if search:
        q = search.strip().lower()
        filtered = [
            s
            for s in filtered
            if q in s.deal_id.lower()
            or q in s.deal_name.lower()
            or q in s.buyer.lower()
            or q in s.dsp.lower()
        ]

    filtered.sort(key=lambda s: s.priority_score, reverse=True)

    return CaseListResponse(
        urgent_ending_soon_count=urgent_ending_soon_count,
        flagged_count=flagged_count,
        total_value_at_risk=round(total_value_at_risk, 2),
        cases=filtered,
    )


@router.get("/cases/{case_id}", response_model=CaseDetailResponse)
async def get_case(case_id: str, request: Request) -> CaseDetailResponse:
    """Return case details: evidence, playbook, forecast, drafts, messages, history."""
    repo = request.app.state.repository
    today = date.fromisoformat(request.app.state.settings.reference_today)
    case = await repo.get_case(case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found")

    latest_diag = case.diagnoses[-1] if case.diagnoses else None
    raw_json = latest_diag.raw_json if latest_diag else None
    forecast = (
        ForecastResult.model_validate(latest_diag.forecast_json)
        if latest_diag and latest_diag.forecast_json
        else None
    )

    drafts_out: list[Draft] = []
    decisions_out: list[DecisionOut] = []

    if latest_diag:
        for d_row in latest_diag.drafts:
            unmatched: list[str] = []
            if not d_row.passed and raw_json:
                diag_obj = Diagnosis.model_validate(raw_json)
                unmatched = checker.find_unmatched_numbers(
                    Draft(
                        deal_id=case.deal_id,
                        audience=d_row.audience,  # type: ignore[arg-type]
                        summary=d_row.summary,
                        next_action=d_row.next_action,
                        client_note=d_row.client_note,
                    ),
                    diag_obj,
                    today=today,
                )
            drafts_out.append(
                Draft(
                    id=d_row.id,
                    diagnosis_id=latest_diag.id,
                    deal_id=case.deal_id,
                    audience=d_row.audience,  # type: ignore[arg-type]
                    summary=d_row.summary,
                    next_action=d_row.next_action,
                    client_note=d_row.client_note,
                    passed=d_row.passed,
                    unmatched_numbers=unmatched,
                )
            )
            if d_row.decision is not None:
                dec = d_row.decision
                decisions_out.append(
                    DecisionOut(
                        id=dec.id,
                        draft_id=dec.draft_id,
                        action=dec.action,  # type: ignore[arg-type]
                        edited_text=dec.edited_text,
                        decided_at=dec.decided_at,
                    )
                )

    events_out = [
        CaseEventOut(
            id=e.id,
            case_id=e.case_id,
            type=e.type,
            actor=e.actor,
            note=e.note,
            created_at=e.created_at,
        )
        for e in case.events
    ]
    messages_out = [
        MessageOut(
            id=m.id,
            case_id=m.case_id,
            draft_id=m.draft_id,
            audience=m.audience,
            body=m.body,
            sent_at=m.sent_at,
        )
        for m in case.messages
    ]

    return CaseDetailResponse(
        id=case.id,
        deal_id=case.deal_id,
        status=case.status,  # type: ignore[arg-type]
        owner=case.owner,
        snoozed_until=case.snoozed_until,
        opened_at=case.opened_at,
        closed_at=case.closed_at,
        diagnosis=raw_json,
        forecast=forecast,
        drafts=drafts_out,
        decisions=decisions_out,
        messages=messages_out,
        events=events_out,
    )


@router.post("/cases/{case_id}/drafts", response_model=Draft, status_code=201)
async def create_case_draft(
    case_id: str, payload: CaseDraftCreate, request: Request
) -> Draft:
    """Generate and verify a draft for a specific audience (buyer, dsp, internal)."""
    repo = request.app.state.repository
    summariser = request.app.state.orchestrator.summariser
    today = date.fromisoformat(request.app.state.settings.reference_today)

    case = await repo.get_case(case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found")

    latest_diag = case.diagnoses[-1] if case.diagnoses else None
    if latest_diag is None or latest_diag.raw_json is None:
        raise HTTPException(status_code=400, detail="Case has no diagnosis")

    diag_obj = Diagnosis.model_validate(latest_diag.raw_json)
    draft = await summariser.draft(diag_obj, audience=payload.audience, today=today)
    unmatched = checker.find_unmatched_numbers(draft, diag_obj, today=today)
    draft.passed = len(unmatched) == 0
    draft.unmatched_numbers = unmatched

    saved = await repo.save_draft(
        diagnosis_id=latest_diag.id,
        summary=draft.summary,
        next_action=draft.next_action,
        client_note=draft.client_note,
        passed=draft.passed,
        audience=draft.audience,
    )
    draft.id = saved.id
    draft.diagnosis_id = latest_diag.id
    return draft


class CaseAssistRequest(BaseModel):
    audience: str = "buyer"
    current_text: str = ""
    instruction: str = "Make concise"


class CaseAssistResponse(BaseModel):
    suggested_text: str
    passed: bool
    unmatched_numbers: list[str]
    provider_used: str


@router.post("/cases/{case_id}/assist", response_model=CaseAssistResponse)
async def assist_case_message(
    case_id: str, payload: CaseAssistRequest, request: Request
) -> CaseAssistResponse:
    """AI-assisted message refinement checked against the deal's source numbers."""
    repo = request.app.state.repository
    summariser = request.app.state.orchestrator.summariser
    today = date.fromisoformat(request.app.state.settings.reference_today)

    case = await repo.get_case(case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Case not found")

    latest_diag = case.diagnoses[-1] if case.diagnoses else None
    if latest_diag is None or latest_diag.raw_json is None:
        raise HTTPException(status_code=400, detail="Case has no diagnosis")

    diag_obj = Diagnosis.model_validate(latest_diag.raw_json)
    audience = payload.audience if payload.audience in {"buyer", "dsp", "internal"} else "buyer"
    suggested, provider_used = await summariser.assist(
        diagnosis=diag_obj,
        audience=audience,  # type: ignore[arg-type]
        current_text=payload.current_text,
        instruction=payload.instruction,
        today=today,
    )
    unmatched = checker.find_unmatched_numbers(suggested, diag_obj, today=today)
    return CaseAssistResponse(
        suggested_text=suggested,
        passed=len(unmatched) == 0,
        unmatched_numbers=unmatched,
        provider_used=provider_used,
    )


@router.post("/drafts/{draft_id}/decision", response_model=DecisionOut)
async def decide_draft(
    draft_id: str, payload: DecisionCreate, request: Request
) -> DecisionOut:
    """Approve, edit, or reject a draft. Rejects unchecked approval with 422."""
    if payload.action == "edit" and not (payload.edited_text and payload.edited_text.strip()):
        raise HTTPException(
            status_code=422, detail="edited_text is required when action is 'edit'"
        )

    repo = request.app.state.repository
    today = date.fromisoformat(request.app.state.settings.reference_today)
    try:
        decision = await repo.save_decision(
            draft_id=draft_id,
            action=payload.action,
            edited_text=payload.edited_text,
            override_reason=payload.override_reason,
            today=today,
        )
    except UncheckedApprovalError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    if decision is None:
        raise HTTPException(status_code=404, detail="Draft not found")

    return DecisionOut(
        id=decision.id,
        draft_id=decision.draft_id,
        action=decision.action,  # type: ignore[arg-type]
        edited_text=decision.edited_text,
        decided_at=decision.decided_at,
    )


@router.post("/cases/{case_id}/send", response_model=MessageOut)
async def send_case_message(
    case_id: str, payload: CaseSendRequest, request: Request
) -> MessageOut:
    """Simulated send of an approved message. Rejects unapproved/illegal state with 409."""
    repo = request.app.state.repository
    try:
        msg = await repo.send_case_message(
            case_id=case_id,
            draft_id=payload.draft_id,
            actor=payload.actor,
        )
    except (IllegalTransitionError, UnapprovedSendError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    if msg is None:
        raise HTTPException(status_code=404, detail="Case not found")

    return MessageOut(
        id=msg.id,
        case_id=msg.case_id,
        draft_id=msg.draft_id,
        audience=msg.audience,
        body=msg.body,
        sent_at=msg.sent_at,
    )


@router.patch("/cases/{case_id}")
async def patch_case(
    case_id: str, payload: CasePatchRequest, request: Request
) -> dict[str, Any]:
    """Update case status, owner, snooze, or note. Rejects illegal status moves with 409."""
    repo = request.app.state.repository
    today = date.fromisoformat(request.app.state.settings.reference_today)
    try:
        case = await repo.patch_case(
            case_id=case_id,
            status=payload.status,
            owner=payload.owner,
            snoozed_until=payload.snoozed_until,
            note=payload.note,
            actor=payload.actor,
            today=today,
        )
    except IllegalTransitionError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

    if case is None:
        raise HTTPException(status_code=404, detail="Case not found")

    return {"id": case.id, "status": case.status, "owner": case.owner}


class VerifyPreviewRequest(BaseModel):
    raw_json: dict[str, Any]
    summary: str
    next_action: str
    client_note: str


class VerifyPreviewResponse(BaseModel):
    passed: bool
    unmatched_numbers: list[str]


@router.post("/drafts/verify-preview", response_model=VerifyPreviewResponse)
async def verify_preview(payload: VerifyPreviewRequest, request: Request) -> VerifyPreviewResponse:
    _require_demo_mode(request)
    today = date.fromisoformat(request.app.state.settings.reference_today)
    diag = Diagnosis.model_validate(payload.raw_json)
    draft = Draft(
        deal_id=diag.deal_id,
        summary=payload.summary,
        next_action=payload.next_action,
        client_note=payload.client_note,
    )
    unmatched = checker.find_unmatched_numbers(draft, diag, today=today)
    return VerifyPreviewResponse(passed=len(unmatched) == 0, unmatched_numbers=unmatched)


class SpeedBenchmarkResponse(BaseModel):
    deal_count: int
    delay_ms: int
    sequential_seconds: float
    parallel_seconds: float
    speedup: float


@router.post("/benchmark/speed", response_model=SpeedBenchmarkResponse)
async def run_speed_benchmark(request: Request) -> SpeedBenchmarkResponse:
    _require_demo_mode(request)
    mcp_client = request.app.state.orchestrator.mcp_client
    deal_ids = [f"DEAL{i:03d}" for i in range(1, 21)]
    delay_ms = 200

    async def _run_batch(max_parallel: int) -> float:
        sem = asyncio.Semaphore(max_parallel)

        async def _call(did: str) -> None:
            async with sem:
                await mcp_client.diagnose(did, delay_ms=delay_ms)

        t0 = time.perf_counter()
        await asyncio.gather(*[_call(d) for d in deal_ids])
        return time.perf_counter() - t0

    seq_s = await _run_batch(1)
    par_s = await _run_batch(10)
    speedup = seq_s / max(par_s, 1e-6)

    return SpeedBenchmarkResponse(
        deal_count=len(deal_ids),
        delay_ms=delay_ms,
        sequential_seconds=round(seq_s, 2),
        parallel_seconds=round(par_s, 2),
        speedup=round(speedup, 2),
    )
