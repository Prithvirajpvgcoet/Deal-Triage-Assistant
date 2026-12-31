"""SQLAlchemy ORM models for Deal Triage v2 (scans, diagnoses, drafts, decisions, cases, events, messages)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _uuid() -> str:
    return str(uuid.uuid4())


class Base(DeclarativeBase):
    pass


class ScanModel(Base):
    __tablename__ = "scans"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    status: Mapped[str] = mapped_column(String(32), default="running")

    diagnoses: Mapped[list["DiagnosisModel"]] = relationship(
        back_populates="scan", cascade="all, delete-orphan"
    )


class CaseModel(Base):
    __tablename__ = "cases"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    deal_id: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(32), default="New", index=True)
    owner: Mapped[str | None] = mapped_column(String(64), nullable=True)
    snoozed_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # M8 recovery verification snapshots recorded when Fix applied
    fix_applied_date: Mapped[str | None] = mapped_column(String(16), nullable=True)
    delivered_at_fix: Mapped[int | None] = mapped_column(Integer, nullable=True)
    required_rate_at_fix: Mapped[float | None] = mapped_column(Float, nullable=True)

    diagnoses: Mapped[list["DiagnosisModel"]] = relationship(back_populates="case")
    events: Mapped[list["CaseEventModel"]] = relationship(
        back_populates="case", cascade="all, delete-orphan", order_by="CaseEventModel.created_at"
    )
    messages: Mapped[list["MessageModel"]] = relationship(
        back_populates="case", cascade="all, delete-orphan", order_by="MessageModel.sent_at"
    )


class CaseEventModel(Base):
    __tablename__ = "case_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), index=True)
    type: Mapped[str] = mapped_column(String(48))
    actor: Mapped[str] = mapped_column(String(64), default="system")
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    case: Mapped[CaseModel] = relationship(back_populates="events")


class DiagnosisModel(Base):
    __tablename__ = "diagnoses"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    scan_id: Mapped[str] = mapped_column(ForeignKey("scans.id", ondelete="CASCADE"), index=True)
    case_id: Mapped[str | None] = mapped_column(
        ForeignKey("cases.id", ondelete="SET NULL"), nullable=True, index=True
    )
    deal_id: Mapped[str] = mapped_column(String(64), index=True)
    raw_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    forecast_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    score: Mapped[float] = mapped_column(Float, default=0.0)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)

    scan: Mapped[ScanModel] = relationship(back_populates="diagnoses")
    case: Mapped[CaseModel | None] = relationship(back_populates="diagnoses")
    drafts: Mapped[list["DraftModel"]] = relationship(
        back_populates="diagnosis", cascade="all, delete-orphan"
    )


class DraftModel(Base):
    __tablename__ = "drafts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    diagnosis_id: Mapped[str] = mapped_column(
        ForeignKey("diagnoses.id", ondelete="CASCADE"), index=True
    )
    audience: Mapped[str] = mapped_column(String(16), default="buyer")
    summary: Mapped[str] = mapped_column(Text)
    next_action: Mapped[str] = mapped_column(Text)
    client_note: Mapped[str] = mapped_column(Text)
    passed: Mapped[bool] = mapped_column(Boolean, default=False)

    diagnosis: Mapped[DiagnosisModel] = relationship(back_populates="drafts")
    decision: Mapped["DecisionModel | None"] = relationship(
        back_populates="draft", uselist=False, cascade="all, delete-orphan"
    )


class DecisionModel(Base):
    __tablename__ = "decisions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    draft_id: Mapped[str] = mapped_column(
        ForeignKey("drafts.id", ondelete="CASCADE"), unique=True, index=True
    )
    action: Mapped[str] = mapped_column(String(16))
    edited_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    draft: Mapped[DraftModel] = relationship(back_populates="decision")


class MessageModel(Base):
    __tablename__ = "messages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"), index=True)
    draft_id: Mapped[str | None] = mapped_column(
        ForeignKey("drafts.id", ondelete="SET NULL"), nullable=True
    )
    audience: Mapped[str] = mapped_column(String(16), default="buyer")
    body: Mapped[str] = mapped_column(Text)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)

    case: Mapped[CaseModel] = relationship(back_populates="messages")
