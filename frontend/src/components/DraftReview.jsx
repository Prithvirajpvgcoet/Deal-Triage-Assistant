import React, { useEffect, useState } from "react";

export default function DraftReview({ deal, onDecision, busy }) {
  const [editMode, setEditMode] = useState(false);
  const [editedText, setEditedText] = useState("");

  useEffect(() => {
    setEditMode(false);
    setEditedText(deal?.draft?.client_note || "");
  }, [deal?.diagnosis_id]);

  if (!deal) {
    return (
      <div className="panel">
        <h2>Draft Review</h2>
        <p className="muted">Select a deal from the ranked table to inspect its diagnosis and draft.</p>
      </div>
    );
  }

  const draft = deal.draft;
  const raw = deal.raw_json || {};

  return (
    <div className="panel">
      <div className="panel-header">
        <h2>Review: {deal.deal_id}</h2>
        <span className="mono">Score: {deal.score.toFixed(2)}</span>
      </div>

      {draft ? (
        <div className="draft-section">
          <div className="check-banner">
            {draft.passed ? (
              <div className="alert alert-ok">
                Number Check Passed: All figures in this draft match the source diagnosis.
              </div>
            ) : (
              <div className="alert alert-fail">
                Number Check Failed: Unmatched figure(s) detected (
                {(draft.unmatched_numbers || []).join(", ") || "see raw diagnosis"}). Review raw
                diagnosis below before approving.
              </div>
            )}
          </div>

          <div className="field-block">
            <label>Summary</label>
            <p>{draft.summary}</p>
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

      <details className="raw-details" open={!draft || !draft.passed}>
        <summary>Raw Diagnosis JSON</summary>
        <pre>{JSON.stringify(raw, null, 2)}</pre>
      </details>
    </div>
  );
}
