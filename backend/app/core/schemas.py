"""Pydantic schemas shared across services and v2 API routes."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

CaseStatus = Literal[
    "New",
    "Approved",
    "Waiting",
    "Fix applied",
    "Recovered",
    "Reopened",
    "Dismissed",
]
AudienceType = Literal["buyer", "dsp", "internal"]


class PlaybookOut(BaseModel):
    title: str
    owner: str
    steps: list[str] = Field(default_factory=list)
    message_template: str = ""


class RootCause(BaseModel):
    code: str
    shown_as: str = ""
    who_acts: str = "Ad-ops"
    severity: str
    description: str
    evidence: dict[str, Any] = Field(default_factory=dict)
    recommended_action: str = ""
    playbook: PlaybookOut | None = None


class DealInfo(BaseModel):
    deal_id: str
    name: str = ""
    deal_type: str = "PMP"
    buyer: str = "Unknown Buyer"
    dsp: str = "Unknown DSP"
    publisher: str = "Unknown Publisher"
    owner: str = "Unassigned"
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


class ForecastResult(BaseModel):
    too_early: bool = False
    is_last_day: bool = False
    is_flagged: bool = False
    assumption: str = "Forecast assumes the current daily rate continues."
    forecast_delivery: float = 0.0
    projected_shortfall: float = 0.0
    value_at_risk: float = 0.0
    required_daily_rate: float = 0.0
    remaining_impressions: int = 0
    days_elapsed: int = 0
    days_left: int = 0
    total_days: int = 1
    deal_type_weight: float = 1.0
    priority_score: float = 0.0


class Diagnosis(BaseModel):
    deal_id: str
    deal_info: DealInfo
    performance_summary: PerformanceSummary
    root_causes: list[RootCause] = Field(default_factory=list)
    forecast: ForecastResult | None = None
    score: float = 0.0
    shortfall: float = 0.0
    revenue_at_risk: float = 0.0


class Draft(BaseModel):
    id: str | None = None
    diagnosis_id: str | None = None
    deal_id: str
    audience: AudienceType = "buyer"
    summary: str
    next_action: str
    client_note: str
    passed: bool = False
    unmatched_numbers: list[str] = Field(default_factory=list)


class DecisionCreate(BaseModel):
    action: Literal["approve", "edit", "reject"]
    edited_text: str | None = None
    override_reason: str | None = None


class DecisionOut(BaseModel):
    id: str
    draft_id: str
    action: Literal["approve", "edit", "reject"]
    edited_text: str | None = None
    decided_at: datetime


class ScanCreate(BaseModel):
    deal_ids: list[str] | None = None


class ScanCreateResponse(BaseModel):
    scan_id: str
    status: str


class RankedDealOut(BaseModel):
    diagnosis_id: str
    case_id: str | None = None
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


class CaseEventOut(BaseModel):
    id: str
    case_id: str
    type: str
    actor: str
    note: str | None = None
    created_at: datetime


class MessageOut(BaseModel):
    id: str
    case_id: str
    draft_id: str | None = None
    audience: str
    body: str
    sent_at: datetime


class CaseSummaryOut(BaseModel):
    id: str
    deal_id: str
    deal_name: str
    deal_type: str
    buyer: str
    dsp: str
    publisher: str
    status: CaseStatus
    owner: str | None = None
    snoozed_until: datetime | None = None
    opened_at: datetime
    closed_at: datetime | None = None
    priority_score: float = 0.0
    value_at_risk: float = 0.0
    days_left: int = 0
    days_waiting: int = 0
    delivered_pct: float = 0.0
    expected_pct: float = 0.0
    remaining_impressions: int = 0
    primary_cause: str = ""
    primary_cause_label: str = ""
    latest_draft_passed: bool | None = None


class CaseListResponse(BaseModel):
    urgent_ending_soon_count: int
    flagged_count: int
    total_value_at_risk: float
    cases: list[CaseSummaryOut]


class CaseDetailResponse(BaseModel):
    id: str
    deal_id: str
    status: CaseStatus
    owner: str | None = None
    snoozed_until: datetime | None = None
    opened_at: datetime
    closed_at: datetime | None = None
    diagnosis: dict[str, Any] | None = None
    forecast: ForecastResult | None = None
    drafts: list[Draft] = Field(default_factory=list)
    decisions: list[DecisionOut] = Field(default_factory=list)
    messages: list[MessageOut] = Field(default_factory=list)
    events: list[CaseEventOut] = Field(default_factory=list)


class CaseDraftCreate(BaseModel):
    audience: AudienceType = "buyer"


class CaseSendRequest(BaseModel):
    draft_id: str | None = None
    actor: str = "ad-ops"


class CasePatchRequest(BaseModel):
    status: CaseStatus | None = None
    owner: str | None = None
    snoozed_until: datetime | None = None
    note: str | None = None
    actor: str = "ad-ops"
