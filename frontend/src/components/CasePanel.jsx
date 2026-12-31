import React, { useState } from "react";
import StatusSteps from "./StatusSteps";
import Evidence from "./Evidence";
import Playbook from "./Playbook";
import MessageEditor from "./MessageEditor";

export default function CasePanel({
  caseDetail,
  onGenerateDraft,
  onDecision,
  onSendSimulated,
  onPatchCase,
  busy,
}) {
  const [dismissNote, setDismissNote] = useState("");
  const [showDismiss, setShowDismiss] = useState(false);

  if (!caseDetail) {
    return (
      <div className="card case-panel empty-panel">
        <p className="muted-dark">
          Select a deal from the priority list to review its evidence, playbook, and message.
        </p>
      </div>
    );
  }

  const diag = caseDetail.diagnosis || {};
  const info = diag.deal_info || {};
  const causes = diag.root_causes || [];
  const fc = caseDetail.forecast;
  const primaryTitle = causes[0]?.shown_as || "Healthy";

  const daysText =
    fc && fc.days_left <= 0
      ? "Ends today."
      : fc
      ? `${fc.days_left} days left.`
      : "";
  const remainingText = fc
    ? `${Number(fc.remaining_impressions).toLocaleString()} impressions still to deliver.`
    : "";

  return (
    <div className="card case-panel">
      <div className="case-title-row">
        <div>
          <h2 className="case-title">
            {caseDetail.deal_id}: {primaryTitle.toLowerCase()}
          </h2>
          <p className="case-subtitle">
            {daysText} {remainingText}
          </p>
        </div>
        <div className="case-meta-badges">
          <span className="meta-tag">{info.deal_type || "PMP"}</span>
          <span className="meta-tag">{info.buyer}</span>
        </div>
      </div>

      <StatusSteps status={caseDetail.status} />

      <Evidence diagnosis={diag} forecast={fc} />

      <Playbook rootCauses={causes} />

      <MessageEditor
        caseDetail={caseDetail}
        onGenerateDraft={onGenerateDraft}
        onDecision={onDecision}
        onSendSimulated={onSendSimulated}
        busy={busy}
      />

      <div className="case-footer-actions">
        {caseDetail.status === "Waiting" && (
          <button
            type="button"
            className="btn-outline"
            disabled={busy}
            onClick={() =>
              onPatchCase(caseDetail.id, {
                status: "Fix applied",
                note: "Reviewer recorded external fix applied.",
              })
            }
          >
            Mark fix applied
          </button>
        )}

        {caseDetail.status !== "Dismissed" && caseDetail.status !== "Recovered" && (
          <>
            {showDismiss ? (
              <div className="dismiss-inline">
                <input
                  type="text"
                  value={dismissNote}
                  onChange={(e) => setDismissNote(e.target.value)}
                  placeholder="Reason to dismiss..."
                />
                <button
                  type="button"
                  className="btn-outline"
                  disabled={busy || !dismissNote.trim()}
                  onClick={() => {
                    onPatchCase(caseDetail.id, {
                      status: "Dismissed",
                      note: dismissNote,
                    });
                    setShowDismiss(false);
                    setDismissNote("");
                  }}
                >
                  Confirm dismiss
                </button>
              </div>
            ) : (
              <button
                type="button"
                className="btn-link"
                onClick={() => setShowDismiss(true)}
              >
                Dismiss case
              </button>
            )}
          </>
        )}
      </div>

      {caseDetail.events && caseDetail.events.length > 0 && (
        <details className="history-details">
          <summary>Case history ({caseDetail.events.length} events)</summary>
          <ul className="history-list">
            {caseDetail.events.map((ev) => (
              <li key={ev.id}>
                <span className="history-type">{ev.type}</span> — {ev.note}{" "}
                <span className="muted-dark">
                  ({new Date(ev.created_at).toLocaleString()})
                </span>
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}
