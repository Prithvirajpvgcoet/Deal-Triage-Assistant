import React, { useEffect, useState } from "react";
import { verifyDraftPreview } from "../api";

const REFERENCE_TODAY = new Date("2026-12-26T00:00:00Z");

export default function DraftReview({ deal, onDecision, busy }) {
  const [editMode, setEditMode] = useState(false);
  const [editedText, setEditedText] = useState("");
  const [simResult, setSimResult] = useState(null);
  const [simBusy, setSimBusy] = useState(false);

  useEffect(() => {
    setEditMode(false);
    setEditedText(deal?.draft?.client_note || "");
    setSimResult(null);
  }, [deal?.diagnosis_id]);

  if (!deal) {
    return (
      <div className="panel">
        <h2>Draft Review</h2>
        <p className="muted">
          Select a deal from the ranked table to inspect its diagnosis, score breakdown, and draft.
        </p>
      </div>
    );
  }

  const draft = deal.draft;
  const raw = deal.raw_json || {};
  const info = raw.deal_info || {};
  const perf = raw.performance_summary || {};

  const endDate = info.end_date ? new Date(`${info.end_date}T00:00:00Z`) : null;
  const daysLeft = endDate
    ? Math.max(0, Math.round((endDate - REFERENCE_TODAY) / (1000 * 60 * 60 * 24)))
    : null;
  const shortfallPct =
    raw.shortfall !== undefined ? (Number(raw.shortfall) * 100).toFixed(1) : "-";
  const revAtRisk =
    raw.revenue_at_risk !== undefined ? Number(raw.revenue_at_risk).toFixed(2) : "-";

  const effectivePassed = simResult ? simResult.passed : draft?.passed;
  const effectiveUnmatched = simResult
    ? simResult.unmatched_numbers
    : draft?.unmatched_numbers || [];

  const handleSimulateHallucination = async () => {
    if (!draft) return;
    setSimBusy(true);
    try {
      const fakeSummary = `Deal ${deal.deal_id} delivered 999,999 impressions at 88.50 CPM (invented figures).`;
      const res = await verifyDraftPreview(
        raw,
        fakeSummary,
        draft.next_action,
        draft.client_note
      );
      setSimResult({
        ...res,
        summary: fakeSummary,
      });
    } finally {
      setSimBusy(false);
    }
  };

  return (
    <div className="panel">
      <div className="panel-header">
        <h2>Review: {deal.deal_id}</h2>
        <span className="mono">Score: {deal.score.toFixed(2)}</span>
      </div>

      <div className="score-card">
        <div className="score-card-title">Urgency Score Breakdown</div>
        <div className="score-metrics">
          <div>
            <span className="metric-label">Target</span>
            <span className="mono">{info.target?.toLocaleString() ?? "-"}</span>
          </div>
          <div>
            <span className="metric-label">Delivered</span>
            <span className="mono">{perf.delivered?.toLocaleString() ?? "-"}</span>
          </div>
          <div>
            <span className="metric-label">Shortfall</span>
            <span className="mono">{shortfallPct}%</span>
          </div>
          <div>
            <span className="metric-label">Rev at Risk</span>
            <span className="mono">${revAtRisk}</span>
          </div>
          <div>
            <span className="metric-label">Days Left</span>
            <span className="mono">{daysLeft !== null ? daysLeft : "-"}</span>
          </div>
          <div>
            <span className="metric-label">CPM</span>
            <span className="mono">${info.cpm ?? "-"}</span>
          </div>
        </div>
        <div className="score-formula muted mono">
          Score = Revenue at Risk × Shortfall ÷ max(Days Left, 1) = {deal.score.toFixed(2)}
        </div>
      </div>

      {draft ? (
        <div className="draft-section">
          <div className="check-banner">
            {effectivePassed ? (
              <div className="alert alert-ok">
                Number Check Passed: All figures in this draft match the source diagnosis.
              </div>
            ) : (
              <div className="alert alert-fail">
                Number Check Failed: Unmatched figure(s) detected (
                {effectiveUnmatched.join(", ") || "see raw diagnosis"}). Review raw diagnosis below
                before approving.
              </div>
            )}
          </div>

          <div className="sim-row">
            {simResult ? (
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                onClick={() => setSimResult(null)}
              >
                Reset Hallucination Demo
              </button>
            ) : (
              <button
                type="button"
                className="btn btn-secondary btn-sm"
                disabled={simBusy}
                onClick={handleSimulateHallucination}
              >
                {simBusy ? "Checking..." : "Test Number Checker (Simulate Hallucination)"}
              </button>
            )}
          </div>

          <div className="field-block">
            <label>Summary</label>
            <p>{simResult ? simResult.summary : draft.summary}</p>
          </div>

          <div className="field-block">
            <label>Next Action</label>
            <p>{draft.next_action}</p>
          </div>

          <div className="field-block">
            <label>Client Note</label>
            {editMode ? (
              <textarea
                rows={4}
                value={editedText}
                onChange={(e) => setEditedText(e.target.value)}
              />
            ) : (
              <p>{deal.decision?.edited_text || draft.client_note}</p>
            )}
          </div>

          <div className="actions-row">
            <button
              className="btn btn-approve"
              disabled={busy}
              onClick={() => onDecision(draft.id, "approve", null)}
            >
              Approve
            </button>
            {editMode ? (
              <button
                className="btn btn-primary"
                disabled={busy || !editedText.trim()}
                onClick={() => {
                  onDecision(draft.id, "edit", editedText);
                  setEditMode(false);
                }}
              >
                Save Edit
              </button>
            ) : (
              <button
                className="btn btn-secondary"
                disabled={busy}
                onClick={() => setEditMode(true)}
              >
                Edit Note
              </button>
            )}
            <button
              className="btn btn-reject"
              disabled={busy}
              onClick={() => onDecision(draft.id, "reject", null)}
            >
              Reject
            </button>
          </div>

          {deal.decision && (
            <p className="decision-meta">
              Current decision: <strong>{deal.decision.action}</strong> (saved at{" "}
              {new Date(deal.decision.decided_at).toLocaleString()})
            </p>
          )}
        </div>
      ) : (
        <p className="muted">No draft generated for this deal (outside top-K triage drafts).</p>
      )}

      <details className="raw-details" open={!draft || !effectivePassed}>
        <summary>Raw Diagnosis JSON</summary>
        <pre>{JSON.stringify(raw, null, 2)}</pre>
      </details>
    </div>
  );
}
