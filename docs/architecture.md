# Architecture

## Microservice Boundaries

1. **Mock MCP Server (`mock_server/`)**
   - Independent ASGI microservice (`uvicorn`) serving the `deal_troubleshooting` MCP tool over Streamable HTTP (`/mcp`).
   - Evaluates deterministic rules (`mock_server/rules.py`) over `data/deals.json` and returns `deal_info`, `performance_summary`, and `root_causes`.

2. **Backend API & Triage Engine (`backend/app/`)**
   - `services/mcp_client.py`: The **only** module that knows how to reach the MCP server.
   - `services/orchestrator.py`: Fans out `diagnose(deal_id)` calls using `asyncio.Semaphore(10)`, `10s` timeout, and `2` retries; records failed deals without aborting the scan; ranks, drafts top deals, runs the number checker, and saves to the repository.
   - `services/ranker.py`: Deterministic urgency formula (`revenue_at_risk * shortfall / max(days_left, 1)`).
   - `services/summariser.py`: Unified LLM interface (`ollama`, `openai`, or `fallback`).
   - `services/checker.py`: Regex-based numeric verification against source and computed fields.
   - `db/models.py` & `db/repository.py`: SQLAlchemy async persistence for `scans`, `diagnoses`, `drafts`, and `decisions`.

3. **Frontend (`frontend/src/`)**
   - `DealTable.jsx`: Displays ranked deals, root causes, number-check badges, and decision status.
   - `DraftReview.jsx`: Displays draft summary, next action, client note, number-check warnings, raw diagnosis JSON, and Approve / Edit / Reject controls.
