"""Section 10 Evaluation Suite against a live Mock MCP Server."""

from __future__ import annotations

import asyncio
import json
import sys
import threading
import time
from datetime import date
from pathlib import Path

import uvicorn

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
for p in (str(ROOT), str(BACKEND)):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.core.schemas import Draft
from app.db.repository import Repository, create_engine_and_sessionmaker, init_db
from app.services import checker
from app.services.mcp_client import MCPClient
from app.services.orchestrator import Orchestrator
from app.services.summariser import Summariser
from mock_server.server import create_app


def _start_mock_server(port: int = 8011) -> uvicorn.Server:
    config = uvicorn.Config(create_app(), host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    time.sleep(1.0)
    return server


async def run_evaluation() -> None:
    server = _start_mock_server(port=8011)
    mcp_url = "http://127.0.0.1:8011/mcp"

    engine, session_factory = create_engine_and_sessionmaker("sqlite+aiosqlite:///:memory:")
    await init_db(engine)
    repo = Repository(session_factory)
    mcp_client = MCPClient(server_url=mcp_url, timeout=10.0)
    summariser = Summariser(provider="fallback")
    today = date(2026, 12, 26)

    with open(ROOT / "data" / "labels.json", "r", encoding="utf-8") as f:
        labels: dict[str, str] = json.load(f)

    all_ids = list(labels.keys())

    # 1. Fault detection + 2. Ranking top 10
    orch = Orchestrator(
        mcp_client=mcp_client,
        summariser=summariser,
        repository=repo,
        max_parallel=10,
        timeout=10.0,
        max_retries=2,
        top_k_drafts=10,
        today=today,
    )
    scan1 = await repo.create_scan()
    diagnoses, errors = await orch.run_scan(scan1.id, all_ids)
    assert not errors, f"Unexpected errors: {errors}"

    fault_misses = []
    for d in diagnoses:
        expected = labels[d.deal_id]
        codes = {rc.code for rc in d.root_causes}
        if expected == "healthy" and codes:
            fault_misses.append((d.deal_id, expected, codes))
        elif expected != "healthy" and expected not in codes:
            fault_misses.append((d.deal_id, expected, codes))
    assert not fault_misses, f"Fault detection mismatches: {fault_misses}"
    print("[PASS] 1. Fault detection: all planted faults found across 103 deals.")

    top10_healthy = [d.deal_id for d in diagnoses[:10] if labels[d.deal_id] == "healthy"]
    assert not top10_healthy, f"Healthy deals in top 10: {top10_healthy}"
    print("[PASS] 2. Ranking: no healthy deal in top 10.")

    # 3. Speed: 200ms delay, 1 vs 10 parallel calls on 20 deals
    sample_20 = all_ids[:20]

    async def _timed_scan(parallel: int) -> float:
        o = Orchestrator(
            mcp_client=mcp_client,
            summariser=summariser,
            repository=repo,
            max_parallel=parallel,
            timeout=10.0,
            max_retries=0,
            top_k_drafts=0,
            today=today,
        )
        s = await repo.create_scan()
        t0 = time.perf_counter()
        await o.run_scan(s.id, sample_20, delay_ms=200)
        return time.perf_counter() - t0

    t_seq = await _timed_scan(1)
    t_par = await _timed_scan(10)
    speedup = t_seq / max(t_par, 1e-6)
    assert speedup >= 5.0, f"Speedup {speedup:.2f}x < 5.0x (seq={t_seq:.2f}s, par={t_par:.2f}s)"
    print(f"[PASS] 3. Speed: 1-parallel={t_seq:.2f}s, 10-parallel={t_par:.2f}s ({speedup:.2f}x faster).")

    # 4. Checker: altered numbers rejected
    altered_rejected = 0
    for d in diagnoses[:5]:
        altered = Draft(
            deal_id=d.deal_id,
            summary=f"Deal {d.deal_id} delivered 9876543 impressions at 99.99 CPM.",
            next_action="Increase floor by 77%.",
            client_note="Target is 1234567.",
        )
        if not checker.verify(altered, d, today=today):
            altered_rejected += 1
    assert altered_rejected == 5
    print("[PASS] 4. Checker: all 5 altered-number drafts rejected.")

    # 5. Resilience: unknown deal IDs fail gracefully while scan completes
    scan_res = await repo.create_scan()
    res_diags, res_errors = await orch.run_scan(
        scan_res.id, ["DEAL001", "DEAL999", "UNKNOWN_X", "DEAL002"]
    )
    assert len(res_diags) == 2
    assert {eid for eid, _ in res_errors} == {"DEAL999", "UNKNOWN_X"}
    saved = await repo.get_scan(scan_res.id)
    assert saved is not None and saved.status == "completed"
    print("[PASS] 5. Resilience: failing deals recorded and scan completed.")

    await engine.dispose()
    server.should_exit = True


if __name__ == "__main__":
    asyncio.run(run_evaluation())
