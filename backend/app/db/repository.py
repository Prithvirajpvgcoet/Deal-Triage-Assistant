"""Repository layer for scans, diagnoses, drafts, decisions, cases, events, and messages."""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import selectinload

from app.core.schemas import Diagnosis
from app.db.models import (
    Base,
    CaseEventModel,
    CaseModel,
    DecisionModel,
    DiagnosisModel,
    DraftModel,
    MessageModel,
    ScanModel,
)
from app.services import checker

ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "New": {"Approved", "Dismissed"},
    "Approved": {"Waiting", "Dismissed"},
    "Waiting": {"Fix applied", "Dismissed"},
    "Fix applied": {"Recovered", "Reopened"},
    "Recovered": {"Reopened"},
    "Reopened": {"Approved", "Dismissed"},
    "Dismissed": {"Reopened"},
}


class IllegalTransitionError(ValueError):
    """Raised when a case status transition violates the workflow state machine."""


class UncheckedApprovalError(ValueError):
    """Raised when approving a draft that failed the number check without an override reason."""


class UnapprovedSendError(ValueError):
    """Raised when attempting to send a message for a case without an approved draft."""


def create_engine_and_sessionmaker(
    database_url: str,
) -> tuple[AsyncEngine, async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(database_url, echo=False, future=True)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    return engine, session_factory


async def init_db(engine: AsyncEngine) -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


def _validate_transition(current: str, target: str) -> None:
    if current == target:
        return
    allowed = ALLOWED_TRANSITIONS.get(current, set())
    if target not in allowed:
        raise IllegalTransitionError(
            f"Illegal case status transition: '{current}' -> '{target}'."
        )


class Repository:
    """Async persistence operations for Deal Triage v2."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def create_scan(self, status: str = "running") -> ScanModel:
        async with self.session_factory() as session:
            scan = ScanModel(status=status)
            session.add(scan)
            await session.commit()
            await session.refresh(scan)
            return scan

    async def update_scan_status(self, scan_id: str, status: str) -> None:
        async with self.session_factory() as session:
            scan = await session.get(ScanModel, scan_id)
            if scan is not None:
                scan.status = status
                await session.commit()

    async def upsert_case_for_diagnosis(
        self,
        deal_id: str,
        diagnosis: Diagnosis,
        today: date,
    ) -> CaseModel | None:
        """Open, update, recover, or reopen a case for a diagnosed deal."""
        is_flagged = len(diagnosis.root_causes) > 0
        async with self.session_factory() as session:
            stmt = (
                select(CaseModel)
                .where(CaseModel.deal_id == deal_id)
                .order_by(CaseModel.opened_at.desc())
                .limit(1)
            )
            existing = (await session.execute(stmt)).scalar_one_or_none()

            if existing is None:
                if not is_flagged:
                    return None
                case = CaseModel(
                    deal_id=deal_id,
                    status="New",
                    owner=diagnosis.deal_info.owner,
                )
                session.add(case)
                await session.flush()
                session.add(
                    CaseEventModel(
                        case_id=case.id,
                        type="case_opened",
                        actor="system",
                        note=f"Flagged with {len(diagnosis.root_causes)} cause(s).",
                    )
                )
                await session.commit()
                await session.refresh(case)
                return case

            # Existing case found
            if existing.status == "Fix applied":
                # M8: wait at least 1 full day of delivery before judging
                if existing.fix_applied_date:
                    fix_dt = date.fromisoformat(existing.fix_applied_date)
                    days_since_fix = (today - fix_dt).days
                else:
                    days_since_fix = 0

                if days_since_fix >= 1:
                    delivered_since_fix = max(
                        0,
                        diagnosis.performance_summary.delivered
                        - (existing.delivered_at_fix or 0),
                    )
                    avg_daily_since_fix = delivered_since_fix / days_since_fix
                    req_rate = existing.required_rate_at_fix or 0.0

                    if not is_flagged and avg_daily_since_fix >= req_rate:
                        existing.status = "Recovered"
                        existing.closed_at = datetime.now(timezone.utc)
                        session.add(
                            CaseEventModel(
                                case_id=existing.id,
                                type="recovered",
                                actor="system",
                                note=(
                                    f"Recovered: avg daily delivery {avg_daily_since_fix:,.0f}/day "
                                    f">= required {req_rate:,.0f}/day with no remaining causes."
                                ),
                            )
                        )
                    else:
                        existing.status = "Reopened"
                        existing.closed_at = None
                        session.add(
                            CaseEventModel(
                                case_id=existing.id,
                                type="reopened",
                                actor="system",
                                note=(
                                    f"Reopened: avg daily delivery {avg_daily_since_fix:,.0f}/day "
                                    f"(required {req_rate:,.0f}/day), causes={len(diagnosis.root_causes)}."
                                ),
                            )
                        )
                else:
                    session.add(
                        CaseEventModel(
                            case_id=existing.id,
                            type="rescan_pending_day",
                            actor="system",
                            note="Less than 1 full day since fix; keeping status 'Fix applied'.",
                        )
                    )
            elif existing.status in {"Recovered", "Dismissed"} and is_flagged:
                existing.status = "Reopened"
                existing.closed_at = None
                session.add(
                    CaseEventModel(
                        case_id=existing.id,
                        type="reopened",
                        actor="system",
                        note="Deal flagged again on rescan.",
                    )
                )
            elif is_flagged:
                session.add(
                    CaseEventModel(
                        case_id=existing.id,
                        type="rescanned",
                        actor="system",
                        note=f"Updated on rescan ({len(diagnosis.root_causes)} cause(s)).",
                    )
                )

            await session.commit()
            await session.refresh(existing)
            return existing

    async def save_diagnosis(
        self,
        scan_id: str,
        deal_id: str,
        raw_json: dict[str, Any] | None,
        score: float,
        error: str | None = None,
        case_id: str | None = None,
        forecast_json: dict[str, Any] | None = None,
    ) -> DiagnosisModel:
        async with self.session_factory() as session:
            row = DiagnosisModel(
                scan_id=scan_id,
                case_id=case_id,
                deal_id=deal_id,
                raw_json=raw_json,
                forecast_json=forecast_json,
                score=score,
                error=error,
            )
            session.add(row)
            await session.commit()
            await session.refresh(row)
            return row

    async def save_draft(
        self,
        diagnosis_id: str,
        summary: str,
        next_action: str,
        client_note: str,
        passed: bool,
        audience: str = "buyer",
    ) -> DraftModel:
        async with self.session_factory() as session:
            row = DraftModel(
                diagnosis_id=diagnosis_id,
                audience=audience,
                summary=summary,
                next_action=next_action,
                client_note=client_note,
                passed=passed,
            )
            session.add(row)
            await session.commit()
            await session.refresh(row)
            return row

    async def save_decision(
        self,
        draft_id: str,
        action: str,
        edited_text: str | None = None,
        override_reason: str | None = None,
        today: date | None = None,
    ) -> DecisionModel | None:
        async with self.session_factory() as session:
            stmt = (
                select(DraftModel)
                .where(DraftModel.id == draft_id)
                .options(selectinload(DraftModel.diagnosis))
            )
            draft = (await session.execute(stmt)).scalar_one_or_none()
            if draft is None:
                return None

            # Re-run number check on edit
            if action == "edit" and edited_text is not None:
                draft.client_note = edited_text
                if draft.diagnosis and draft.diagnosis.raw_json:
                    diag_obj = Diagnosis.model_validate(draft.diagnosis.raw_json)
                    draft.passed = checker.verify(
                        f"{draft.summary}\n{draft.next_action}\n{edited_text}",
                        diag_obj,
                        today=today,
                    )

            # Block approval if number check failed without written override_reason
            if action == "approve" and not draft.passed:
                if not (override_reason and override_reason.strip()):
                    raise UncheckedApprovalError(
                        "Cannot approve a draft that failed number verification without an override_reason."
                    )

            existing = (
                await session.execute(
                    select(DecisionModel).where(DecisionModel.draft_id == draft_id)
                )
            ).scalar_one_or_none()

            if existing is not None:
                existing.action = action
                existing.edited_text = edited_text
                existing.decided_at = datetime.now(timezone.utc)
                decision_row = existing
            else:
                decision_row = DecisionModel(
                    draft_id=draft_id,
                    action=action,
                    edited_text=edited_text,
                )
                session.add(decision_row)

            # Update linked case workflow & log event
            if draft.diagnosis and draft.diagnosis.case_id:
                case = await session.get(CaseModel, draft.diagnosis.case_id)
                if case is not None:
                    if action == "approve" and case.status in {"New", "Reopened"}:
                        case.status = "Approved"
                    note = f"Draft ({draft.audience}) {action}ed."
                    if override_reason:
                        note += f" Override reason: {override_reason.strip()}"
                    session.add(
                        CaseEventModel(
                            case_id=case.id,
                            type=f"draft_{action}",
                            actor="ad-ops",
                            note=note,
                        )
                    )

            await session.commit()
            await session.refresh(decision_row)
            return decision_row

    async def send_case_message(
        self,
        case_id: str,
        draft_id: str | None = None,
        actor: str = "ad-ops",
    ) -> MessageModel | None:
        async with self.session_factory() as session:
            case = await session.get(CaseModel, case_id)
            if case is None:
                return None

            _validate_transition(case.status, "Waiting")

            # Find approved draft
            stmt = (
                select(DraftModel)
                .join(DiagnosisModel, DraftModel.diagnosis_id == DiagnosisModel.id)
                .where(DiagnosisModel.case_id == case_id)
                .options(selectinload(DraftModel.decision))
                .order_by(DraftModel.id.desc())
            )
            if draft_id:
                stmt = stmt.where(DraftModel.id == draft_id)

            drafts = list((await session.execute(stmt)).scalars().all())
            approved_draft = next(
                (
                    d
                    for d in drafts
                    if d.decision and d.decision.action in {"approve", "edit"}
                ),
                None,
            )
            if approved_draft is None:
                raise UnapprovedSendError(
                    "Cannot send: case has no approved draft."
                )

            body = (
                approved_draft.decision.edited_text
                if approved_draft.decision and approved_draft.decision.edited_text
                else approved_draft.client_note
            )
            msg = MessageModel(
                case_id=case_id,
                draft_id=approved_draft.id,
                audience=approved_draft.audience,
                body=body,
            )
            session.add(msg)
            case.status = "Waiting"
            session.add(
                CaseEventModel(
                    case_id=case_id,
                    type="message_sent_simulated",
                    actor=actor,
                    note=f"Simulated send ({approved_draft.audience}) recorded.",
                )
            )
            await session.commit()
            await session.refresh(msg)
            return msg

    async def patch_case(
        self,
        case_id: str,
        status: str | None = None,
        owner: str | None = None,
        snoozed_until: datetime | None = None,
        note: str | None = None,
        actor: str = "ad-ops",
        today: date | None = None,
    ) -> CaseModel | None:
        async with self.session_factory() as session:
            stmt = (
                select(CaseModel)
                .where(CaseModel.id == case_id)
                .options(selectinload(CaseModel.diagnoses))
            )
            case = (await session.execute(stmt)).scalar_one_or_none()
            if case is None:
                return None

            if status is not None:
                _validate_transition(case.status, status)
                case.status = status
                if status in {"Dismissed", "Recovered"}:
                    case.closed_at = datetime.now(timezone.utc)
                elif status == "Reopened":
                    case.closed_at = None
                elif status == "Fix applied":
                    ref_today = today or date(2026, 12, 26)
                    case.fix_applied_date = ref_today.isoformat()
                    latest_diag = (
                        case.diagnoses[-1] if case.diagnoses else None
                    )
                    if latest_diag and latest_diag.raw_json:
                        perf = latest_diag.raw_json.get("performance_summary", {})
                        fc = latest_diag.forecast_json or {}
                        case.delivered_at_fix = int(perf.get("delivered", 0))
                        case.required_rate_at_fix = float(fc.get("required_daily_rate", 0.0))

            if owner is not None:
                case.owner = owner
            if snoozed_until is not None:
                case.snoozed_until = snoozed_until

            event_note = note or (f"Status changed to {status}." if status else "Case updated.")
            session.add(
                CaseEventModel(
                    case_id=case.id,
                    type="case_updated",
                    actor=actor,
                    note=event_note,
                )
            )
            await session.commit()
            await session.refresh(case)
            return case

    async def get_scan(self, scan_id: str) -> ScanModel | None:
        async with self.session_factory() as session:
            stmt = (
                select(ScanModel)
                .where(ScanModel.id == scan_id)
                .options(
                    selectinload(ScanModel.diagnoses)
                    .selectinload(DiagnosisModel.drafts)
                    .selectinload(DraftModel.decision)
                )
            )
            return (await session.execute(stmt)).scalar_one_or_none()

    async def list_scans(self, limit: int = 20) -> list[ScanModel]:
        async with self.session_factory() as session:
            stmt = (
                select(ScanModel)
                .order_by(ScanModel.started_at.desc())
                .limit(limit)
                .options(selectinload(ScanModel.diagnoses))
            )
            return list((await session.execute(stmt)).scalars().all())

    async def list_cases(self) -> list[CaseModel]:
        async with self.session_factory() as session:
            stmt = (
                select(CaseModel)
                .order_by(CaseModel.opened_at.desc())
                .options(
                    selectinload(CaseModel.diagnoses)
                    .selectinload(DiagnosisModel.drafts)
                    .selectinload(DraftModel.decision),
                    selectinload(CaseModel.messages),
                )
            )
            return list((await session.execute(stmt)).scalars().all())

    async def get_case(self, case_id: str) -> CaseModel | None:
        async with self.session_factory() as session:
            stmt = (
                select(CaseModel)
                .where(CaseModel.id == case_id)
                .options(
                    selectinload(CaseModel.diagnoses)
                    .selectinload(DiagnosisModel.drafts)
                    .selectinload(DraftModel.decision),
                    selectinload(CaseModel.events),
                    selectinload(CaseModel.messages),
                )
            )
            return (await session.execute(stmt)).scalar_one_or_none()

    async def list_decisions(self, limit: int = 50) -> list[DecisionModel]:
        async with self.session_factory() as session:
            stmt = (
                select(DecisionModel)
                .order_by(DecisionModel.decided_at.desc())
                .limit(limit)
                .options(
                    selectinload(DecisionModel.draft).selectinload(DraftModel.diagnosis)
                )
            )
            return list((await session.execute(stmt)).scalars().all())
