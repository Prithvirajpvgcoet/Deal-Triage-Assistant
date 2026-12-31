import React, { useEffect, useState } from "react";
import { assistCaseMessage } from "../api";

const AUDIENCES = [
  { id: "buyer", label: "Buyer" },
  { id: "dsp", label: "DSP" },
  { id: "internal", label: "Internal" },
];

const QUICK_AI_ACTIONS = [
  { label: "Make concise", instruction: "Make this message concise and direct." },
  { label: "Polite tone", instruction: "Rewrite in a polite, collaborative tone." },
  { label: "Urgent escalation", instruction: "Rewrite with urgent escalation tone." },
];

export default function MessageEditor({
  caseDetail,
  onGenerateDraft,
  onDecision,
  onSendSimulated,
  busy,
}) {
  const [audience, setAudience] = useState("buyer");
  const [editMode, setEditMode] = useState(false);
  const [editedText, setEditedText] = useState("");
  const [overrideReason, setOverrideReason] = useState("");
  const [customPrompt, setCustomPrompt] = useState("");
  const [assistBusy, setAssistBusy] = useState(false);
  const [assistNote, setAssistNote] = useState("");

  const drafts = caseDetail?.drafts || [];
  const activeDraft =
    drafts.filter((d) => d.audience === audience).slice(-1)[0] || null;

  const decision = activeDraft
    ? (caseDetail?.decisions || []).find((dec) => dec.draft_id === activeDraft.id)
    : null;

  useEffect(() => {
    setEditMode(false);
    setEditedText(decision?.edited_text || activeDraft?.client_note || "");
    setOverrideReason("");
    setCustomPrompt("");
    setAssistNote("");
  }, [caseDetail?.id, audience, activeDraft?.id]);

  const handleAiAssist = async (instruction) => {
    if (!instruction.trim() || !caseDetail?.id) return;
    setAssistBusy(true);
    setAssistNote("");
    try {
      const current = editMode
        ? editedText
        : decision?.edited_text || activeDraft?.client_note || "";
      const res = await assistCaseMessage(caseDetail.id, audience, current, instruction);
      setEditedText(res.suggested_text);
      setEditMode(true);
      setAssistNote(
        res.passed
          ? `AI suggestion ready (${res.provider_used}) — figures verified. Click "Save edit" to keep.`
          : `AI suggestion has unmatched figures: ${res.unmatched_numbers.join(", ")}`
      );
    } catch (err) {
      setAssistNote(`AI assist error: ${err.message}`);
    } finally {
      setAssistBusy(false);
    }
  };

  return (
    <div className="message-section">
      <div className="message-header-row">
        <h3 className="section-heading">
          {audience === "buyer"
            ? "Message to buyer"
            : audience === "dsp"
            ? "Message to DSP"
            : "Internal note"}
        </h3>
        <div className="audience-pills">
          {AUDIENCES.map((a) => (
            <button
              key={a.id}
              type="button"
              className={`aud-pill ${audience === a.id ? "aud-pill-active" : ""}`}
              onClick={() => setAudience(a.id)}
            >
              {a.label}
            </button>
          ))}
        </div>
      </div>

      {!activeDraft ? (
        <div className="no-draft-box">
          <p className="muted-dark">No {audience} draft generated yet for this deal.</p>
          <button
            type="button"
            className="btn-outline"
            disabled={busy}
            onClick={() => onGenerateDraft(caseDetail.id, audience)}
          >
            Generate {audience} draft
          </button>
        </div>
      ) : (
        <>
          <div className="ai-assist-bar">
            <span className="ai-assist-label">AI Assist:</span>
            <div className="ai-assist-pills">
              {QUICK_AI_ACTIONS.map((a) => (
                <button
                  key={a.label}
                  type="button"
                  className="ai-pill"
                  disabled={busy || assistBusy}
                  onClick={() => handleAiAssist(a.instruction)}
                >
                  {a.label}
                </button>
              ))}
            </div>
            <div className="ai-custom-row">
              <input
                type="text"
                className="ai-custom-input"
                value={customPrompt}
                onChange={(e) => setCustomPrompt(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && customPrompt.trim()) {
                    e.preventDefault();
                    handleAiAssist(customPrompt);
                  }
                }}
                placeholder="Ask AI to refine (e.g. ask for 24h turnaround)..."
              />
              <button
                type="button"
                className="ai-pill"
                disabled={busy || assistBusy || !customPrompt.trim()}
                onClick={() => handleAiAssist(customPrompt)}
              >
                {assistBusy ? "Thinking..." : "Refine"}
              </button>
            </div>
          </div>

          {assistNote && <div className="ai-assist-note">{assistNote}</div>}

          {editMode ? (
            <textarea
              className="message-textarea"
              rows={4}
              value={editedText}
              onChange={(e) => setEditedText(e.target.value)}
            />
          ) : (
            <div className="message-box">
              {decision?.edited_text || activeDraft.client_note}
            </div>
          )}

          <div className="check-status-line">
            {activeDraft.passed ? (
              <span className="check-pass-text">✓ Figures match the deal data</span>
            ) : (
              <div className="check-fail-box">
                <span>
                  ✕ Unmatched figure(s): {(activeDraft.unmatched_numbers || []).join(", ")}
                </span>
                <input
                  type="text"
                  className="override-input"
                  value={overrideReason}
                  onChange={(e) => setOverrideReason(e.target.value)}
                  placeholder="Written override reason required to approve..."
                />
              </div>
            )}
          </div>

          <div className="message-actions">
            <button
              type="button"
              className="btn-primary-blue"
              disabled={busy || (!activeDraft.passed && !overrideReason.trim())}
              onClick={() =>
                onDecision(activeDraft.id, "approve", null, overrideReason || null)
              }
            >
              Approve message
            </button>

            {editMode ? (
              <button
                type="button"
                className="btn-outline"
                disabled={busy || !editedText.trim()}
                onClick={() => {
                  onDecision(activeDraft.id, "edit", editedText, null);
                  setEditMode(false);
                }}
              >
                Save edit
              </button>
            ) : (
              <button
                type="button"
                className="btn-outline"
                disabled={busy}
                onClick={() => setEditMode(true)}
              >
                Edit
              </button>
            )}

            <button
              type="button"
              className="btn-outline"
              disabled={busy}
              onClick={() => onDecision(activeDraft.id, "reject", null, null)}
            >
              Reject
            </button>

            {caseDetail.status === "Approved" && (
              <button
                type="button"
                className="btn-send-sim"
                disabled={busy}
                onClick={() => onSendSimulated(caseDetail.id, activeDraft.id)}
              >
                Send (simulated)
              </button>
            )}
          </div>

          {decision && (
            <div className="decision-caption">
              Decision: <strong>{decision.action}</strong> (
              {new Date(decision.decided_at).toLocaleString()})
            </div>
          )}
        </>
      )}
    </div>
  );
}
