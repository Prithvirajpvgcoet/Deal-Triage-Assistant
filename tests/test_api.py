"""Integration tests for v2 FastAPI endpoints, workflow rules, and M8 recovery."""

import time
from datetime import date, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.core.schemas import Diagnosis
from app.main import create_app
from mock_server.rules import evaluate_rules, load_deals


class InMemoryMCPClient:
    def __init__(self) -> None:
        self.deals = load_deals()
        self.today = date(2026, 12, 26)

    async def diagnose(self, deal_id: str, delay_ms: int | None = None) -> Diagnosis:
        deal = self.deals.get(deal_id)
        if deal is None:
            raise ValueError(f"Deal '{deal_id}' not found")
        raw = evaluate_rules(deal, today=self.today)
        return Diagnosis(
            deal_id=deal_id,
            deal_info=raw["deal_info"],
            performance_summary=raw["performance_summary"],
            root_causes=raw["root_causes"],
        )


def _wait_scan(client: TestClient, scan_id: str) -> dict:
    for _ in range(40):
        r = client.get(f"/scans/{scan_id}")
        assert r.status_code == 200
        data = r.json()
        if data["status"] == "completed":
            return data
        time.sleep(0.05)
    raise AssertionError("Scan did not complete in time")


def test_v2_api_workflow_send_and_recovery(tmp_path: Path):
    db_path = tmp_path / "test_v2.db"
    settings = Settings(database_url=f"sqlite+aiosqlite:///{db_path}", demo_mode=True)
    app = create_app(settings)

    with TestClient(app) as client:
        mem_mcp = InMemoryMCPClient()
        app.state.orchestrator.mcp_client = mem_mcp

        # M0: /meta
        meta = client.get("/meta")
        assert meta.status_code == 200
        assert meta.json()["reference_today"] == "2026-12-26"

        # Scan DEAL101 (flagged), DEAL102 (healthy), DEAL999 (unknown)
        resp = client.post("/scans", json={"deal_ids": ["DEAL101", "DEAL102", "DEAL999"]})
        assert resp.status_code == 202
        scan_data = _wait_scan(client, resp.json()["scan_id"])
        assert len(scan_data["errors"]) == 1

        # GET /cases
        cases_resp = client.get("/cases?tab=priority")
        assert cases_resp.status_code == 200
        cases = cases_resp.json()["cases"]
        assert len(cases) >= 1
        case_101 = next(c for c in cases if c["deal_id"] == "DEAL101")
        case_id = case_101["id"]

        # GET /cases/{id}
        detail = client.get(f"/cases/{case_id}").json()
        assert detail["status"] == "New"
        buyer_draft = detail["drafts"][0]

        # AI Assist on message
        assist_resp = client.post(
            f"/cases/{case_id}/assist",
            json={
                "audience": "buyer",
                "current_text": buyer_draft["client_note"],
                "instruction": "Make concise",
            },
        )
        assert assist_resp.status_code == 200
        assert assist_resp.json()["passed"] is True
        assert "DEAL101" in assist_resp.json()["suggested_text"]

        # Illegal status move -> 409
        illegal = client.patch(f"/cases/{case_id}", json={"status": "Recovered"})
        assert illegal.status_code == 409

        # Unapproved send -> 409
        unapproved_send = client.post(f"/cases/{case_id}/send", json={})
        assert unapproved_send.status_code == 409

        # Edit with invented number -> passed becomes False -> approve without override -> 422
        edit_bad = client.post(
            f"/drafts/{buyer_draft['id']}/decision",
            json={"action": "edit", "edited_text": "Delivered 999,999 impressions."},
        )
        assert edit_bad.status_code == 200
        bad_approve = client.post(
            f"/drafts/{buyer_draft['id']}/decision",
            json={"action": "approve"},
        )
        assert bad_approve.status_code == 422

        # Fix edit with grounded number -> approve -> send -> Fix applied
        client.post(
            f"/drafts/{buyer_draft['id']}/decision",
            json={"action": "edit", "edited_text": "Deal DEAL101 has 420,000 delivered."},
        )
        ok_approve = client.post(
            f"/drafts/{buyer_draft['id']}/decision",
            json={"action": "approve"},
        )
        assert ok_approve.status_code == 200

        # Once message is approved, deal leaves Today (priority) and waits in Follow-ups
        assert all(
            c["deal_id"] != "DEAL101"
            for c in client.get("/cases?tab=priority").json()["cases"]
        )
        assert any(
            c["deal_id"] == "DEAL101"
            for c in client.get("/cases?tab=waiting").json()["cases"]
        )

        sent = client.post(f"/cases/{case_id}/send", json={"draft_id": buyer_draft["id"]})
        assert sent.status_code == 200
        assert client.get(f"/cases/{case_id}").json()["status"] == "Waiting"

        fix_patch = client.patch(
            f"/cases/{case_id}",
            json={"status": "Fix applied", "note": "Buyer raised bid."},
        )
        assert fix_patch.status_code == 200

        # M8: Simulate external fix + advance 1 day -> rescan -> Recovered
        mem_mcp.deals["DEAL101"]["avg_bid"] = 6.50
        mem_mcp.deals["DEAL101"]["delivered"] = 1_000_000
        next_day = date(2026, 12, 26) + timedelta(days=1)
        mem_mcp.today = next_day
        app.state.orchestrator.today = next_day

        rescan = client.post("/scans", json={"deal_ids": ["DEAL101"]})
        _wait_scan(client, rescan.json()["scan_id"])

        after_detail = client.get(f"/cases/{case_id}").json()
        assert after_detail["status"] == "Recovered"


def test_demo_mode_false_blocks_demo_routes(tmp_path: Path):
    db_path = tmp_path / "test_nodemo.db"
    settings = Settings(database_url=f"sqlite+aiosqlite:///{db_path}", demo_mode=False)
    app = create_app(settings)
    with TestClient(app) as client:
        assert client.post("/benchmark/speed").status_code == 404
