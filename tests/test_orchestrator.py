"""Tests for Orchestrator parallelism, retries, timeouts, and resilience."""

import asyncio
from datetime import date

import pytest

from app.core.schemas import Diagnosis
from app.db.repository import Repository, create_engine_and_sessionmaker, init_db
from app.services.orchestrator import Orchestrator
from app.services.summariser import Summariser
from mock_server.rules import evaluate_rules, load_deals


class FakeMCPClient:
    def __init__(self, deals: dict, fail_ids: set[str] | None = None, slow_ids: set[str] | None = None):
        self.deals = deals
        self.fail_ids = fail_ids or set()
        self.slow_ids = slow_ids or set()
        self.active = 0
        self.max_seen_parallel = 0

    async def diagnose(self, deal_id: str, delay_ms: int | None = None) -> Diagnosis:
        self.active += 1
        self.max_seen_parallel = max(self.max_seen_parallel, self.active)
        try:
            if deal_id in self.slow_ids:
                await asyncio.sleep(1.0)
            else:
                await asyncio.sleep(0.02)
            if deal_id in self.fail_ids or deal_id not in self.deals:
                raise ValueError(f"Deal '{deal_id}' failed")
            raw = evaluate_rules(self.deals[deal_id])
            return Diagnosis(
                deal_id=deal_id,
                deal_info=raw["deal_info"],
                performance_summary=raw["performance_summary"],
                root_causes=raw["root_causes"],
            )
        finally:
            self.active -= 1


@pytest.mark.asyncio
async def test_orchestrator_parallelism_and_resilience():
    engine, session_factory = create_engine_and_sessionmaker("sqlite+aiosqlite:///:memory:")
    await init_db(engine)
    repo = Repository(session_factory)
    deals = load_deals()

    fake_mcp = FakeMCPClient(deals, fail_ids={"DEAL002"}, slow_ids={"DEAL003"})
    orch = Orchestrator(
        mcp_client=fake_mcp,  # type: ignore[arg-type]
        summariser=Summariser(provider="fallback"),
        repository=repo,
        max_parallel=10,
        timeout=0.1,
        max_retries=1,
        top_k_drafts=5,
        today=date(2026, 12, 26),
    )

    scan = await repo.create_scan()
    deal_ids = [f"DEAL{i:03d}" for i in range(1, 21)] + ["DEAL999"]
    diagnoses, errors = await orch.run_scan(scan.id, deal_ids)

    assert fake_mcp.max_seen_parallel <= 10
    assert fake_mcp.max_seen_parallel >= 2
    assert len(diagnoses) == 18
    assert {d_id for d_id, _ in errors} == {"DEAL002", "DEAL003", "DEAL999"}

    saved_scan = await repo.get_scan(scan.id)
    assert saved_scan is not None
    assert saved_scan.status == "completed"
    await engine.dispose()
