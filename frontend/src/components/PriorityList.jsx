import React from "react";
import PacingBar from "./PacingBar";

const LIST_TABS = [
  { id: "priority", label: "Priority" },
  { id: "ending_soon", label: "Ending soon" },
  { id: "waiting", label: "Waiting on buyer" },
];

function formatDaysLeft(daysLeft) {
  if (daysLeft <= 0) return "Ends today";
  if (daysLeft === 1) return "1 day left";
  return `${daysLeft} days left`;
}

export default function PriorityList({
  cases,
  activeTab,
  onTabChange,
  selectedCaseId,
  onSelectCase,
  loading,
}) {
  return (
    <div className="card priority-card">
      <div className="priority-tabs" role="tablist">
        {LIST_TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            role="tab"
            aria-selected={activeTab === t.id}
            className={`tab-pill ${activeTab === t.id ? "tab-pill-active" : ""}`}
            onClick={() => onTabChange(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div>

      {loading ? (
        <div className="empty-state">Loading cases...</div>
      ) : !cases || cases.length === 0 ? (
        <div className="empty-state">
          No deals in this view. Click <strong>Scan deals</strong> above to run a scan.
        </div>
      ) : (
        <ul className="priority-list">
          {cases.map((c) => {
            const isSelected = c.id === selectedCaseId;
            const urgentClass = c.days_left <= 2 ? "urgency-critical" : "urgency-warn";
            return (
              <li key={c.id}>
                <button
                  type="button"
                  className={`priority-item ${isSelected ? "priority-item-selected" : ""}`}
                  onClick={() => onSelectCase(c.id)}
                >
                  <div className="priority-item-top">
                    <span className="deal-id-label">{c.deal_id}</span>
                    <span className={`days-label ${urgentClass}`}>
                      {formatDaysLeft(c.days_left)}
                    </span>
                  </div>
                  <div className="cause-subtitle">
                    {c.primary_cause_label || "Healthy"}
                    {c.status !== "New" && (
                      <span className="status-chip">{c.status}</span>
                    )}
                  </div>
                  <PacingBar
                    deliveredPct={c.delivered_pct}
                    expectedPct={c.expected_pct}
                  />
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
