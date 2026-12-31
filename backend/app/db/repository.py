"""Repository layer converting between domain schemas and database rows."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import selectinload

from app.db.models import Base, DecisionModel, DiagnosisModel, DraftModel, ScanModel


def create_engine_and_sessionmaker(
    database_url: str,
) -> tuple[AsyncEngine, async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(database_url, echo=False, future=True)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    return engine, session_factory


async def init_db(engine: AsyncEngine) -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


class Repository:
    """Async persistence operations for scans, diagnoses, drafts, and decisions."""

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

    async def save_diagnosis(
        self,
        scan_id: str,
        deal_id: str,
        raw_json: dict[str, Any] | None,
        score: float,
        error: str | None = None,
    ) -> DiagnosisModel:
        async with self.session_factory() as session:
            row = DiagnosisModel(
                scan_id=scan_id,
                deal_id=deal_id,
                raw_json=raw_json,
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
    ) -> DraftModel:
        async with self.session_factory() as session:
            row = DraftModel(
                diagnosis_id=diagnosis_id,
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
    ) -> DecisionModel | None:
        async with self.session_factory() as session:
            draft = await session.get(DraftModel, draft_id)
            if draft is None:
                return None

            existing = (
                await session.execute(
                    select(DecisionModel).where(DecisionModel.draft_id == draft_id)
                )
            ).scalar_one_or_none()

            if existing is not None:
                existing.action = action
                existing.edited_text = edited_text
                existing.decided_at = datetime.now(timezone.utc)
                await session.commit()
                await session.refresh(existing)
                return existing

            row = DecisionModel(
                draft_id=draft_id,
                action=action,
                edited_text=edited_text,
            )
            session.add(row)
            await session.commit()
            await session.refresh(row)
            return row

    async def get_scan(self, scan_id: str) -> ScanModel | None:
        async with self.session_factory() as session:
            stmt = (
                select(ScanModel)
                .where(ScanModel.id == scan_id)
                .options(
                    selectinload(ScanModel.diagnoses)
                    .selectinload(DiagnosisModel.draft)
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
