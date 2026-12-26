"""Pydantic schemas shared across services and API routes."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class RootCause(BaseModel):
    code: str
    severity: str
    description: str
    recommended_action: str


class DealInfo(BaseModel):
    deal_id: str
    start_date: str
    end_date: str
    target: int
    cpm: float
    floor: float
    creative_status: str


class PerformanceSummary(BaseModel):
    status: str
    delivered: int
    expected_delivery: float
    pace_pct: float
    avg_bid: float
    bid_rate: float
    bid_requests: int


class Diagnosis(BaseModel):
    deal_id: str
    deal_info: DealInfo
    performance_summary: PerformanceSummary
    root_causes: list[RootCause] = Field(default_factory=list)
    score: float = 0.0
    shortfall: float = 0.0
    revenue_at_risk: float = 0.0


class Draft(BaseModel):
    id: str | None = None
    diagnosis_id: str | None = None
    deal_id: str
    summary: str
    next_action: str
    client_note: str
    passed: bool = False
    unmatched_numbers: list[str] = Field(default_factory=list)


class DecisionCreate(BaseModel):
    action: Literal["approve", "edit", "reject"]
    edited_text: str | None = None


class DecisionOut(BaseModel):
    id: str
    draft_id: str
    action: Literal["approve", "edit", "reject"]
    edited_text: str | None = None
    decided_at: datetime


class ScanCreate(BaseModel):
    deal_ids: list[str] = Field(..., min_length=1)


class ScanCreateResponse(BaseModel):
    scan_id: str
    status: str


class RankedDealOut(BaseModel):
    diagnosis_id: str
    deal_id: str
    score: float
    raw_json: dict[str, Any]
    draft: Draft | None = None
    decision: DecisionOut | None = None


class ScanErrorOut(BaseModel):
    deal_id: str
    error: str


class ScanDetailResponse(BaseModel):
    id: str
    started_at: datetime
    status: str
    ranked_deals: list[RankedDealOut]
    drafts: list[Draft]
    errors: list[ScanErrorOut]
