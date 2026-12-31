"""Integration tests for FastAPI REST endpoints."""

import asyncio
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.core.schemas import Diagnosis
from app.main import create_app
from mock_server.rules import evaluate_rules, load_deals


class InMemoryMCPClient:
    def __init__(self) -> None:
        self.deals = load_deals()

    async def diagnose(self, deal_id: str, delay_ms: int | None = None) -> Diagnosis:
        deal = self.deals.get(deal_id)
        if deal is None:
            raise ValueError(f"Deal '{deal_id}' not found")
        raw = evaluate_rules(deal)
        return Diagnosis(
            deal_id=deal_id,
            deal_info=raw["deal_info"],
            performance_summary=raw["performance_summary"],
            root_causes=raw["root_causes"],
        )


def test_api_scan_and_decision_flow(tmp_path: Path):
    db_path = tmp_path / "test_api.db"
    settings = Settings(database_url=f"sqlite+aiosqlite:///{db_path}")
    app = create_app(settings)

    with TestClient(app) as client:
        # Inject in-memory MCP client so no external server is needed for unit API test
        app.state.orchestrator.mcp_client = InMemoryMCPClient()

        resp = client.post(
            "/scans",
            json={"deal_ids": ["DEAL001", "DEAL002", "DEAL101", "DEAL999"]},
        )
        assert resp.status_code == 202
        scan_id = resp.json()["scan_id"]

        # Poll until completed
        scan_data = None
        for _ in range(30):
            r = client.get(f"/scans/{scan_id}")
            assert r.status_code == 200
            scan_data = r.json()
            if scan_data["status"] == "completed":
                break
            import time
            time.sleep(0.05)

        assert scan_data is not None
        assert scan_data["status"] == "completed"
        assert len(scan_data["ranked_deals"]) == 3
        assert len(scan_data["errors"]) == 1
        assert scan_data["errors"][0]["deal_id"] == "DEAL999"

        first_draft_id = scan_data["drafts"][0]["id"]
        dec = client.post(
            f"/drafts/{first_draft_id}/decision",
            json={"action": "edit", "edited_text": "Updated client note."},
        )
        assert dec.status_code == 200
        assert dec.json()["action"] == "edit"
        assert dec.json()["edited_text"] == "Updated client note."

        first_raw = scan_data["ranked_deals"][0]["raw_json"]
        sim = client.post(
            "/drafts/verify-preview",
            json={
                "raw_json": first_raw,
                "summary": "Delivered 999,999 impressions at 88.50 CPM.",
                "next_action": "Review floor.",
                "client_note": "Checking.",
            },
        )
        assert sim.status_code == 200
        assert sim.json()["passed"] is False
        assert "999,999" in sim.json()["unmatched_numbers"]
        assert "88.50" in sim.json()["unmatched_numbers"]

        scans_list = client.get("/scans")
        assert scans_list.status_code == 200
        assert any(s["id"] == scan_id for s in scans_list.json())

        decs_list = client.get("/decisions")
        assert decs_list.status_code == 200
        assert len(decs_list.json()) == 1
        assert decs_list.json()[0]["action"] == "edit"
