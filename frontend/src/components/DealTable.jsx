import React, { useMemo, useState } from "react";

const FILTERS = [
  { id: "all", label: "All" },
  { id: "unhealthy", label: "Unhealthy Only" },
  { id: "high_floor", label: "high_floor" },
  { id: "low_bid_rate", label: "low_bid_rate" },
  { id: "blocked_creative", label: "blocked_creative" },
  { id: "narrow_targeting", label: "narrow_targeting" },
  { id: "check_failed", label: "Check Failed" },
];

export default function DealTable({ rankedDeals, selectedDealId, onSelectDeal }) {
  const [activeFilter, setActiveFilter] = useState("all");
  const [searchQuery, setSearchQuery] = useState("");

  const filteredDeals = useMemo(() => {
    if (!rankedDeals) return [];
    const q = searchQuery.trim().toLowerCase();

    return rankedDeals.filter((item) => {
      if (q && !item.deal_id.toLowerCase().includes(q)) {
        return false;
      }
      const causes = item.raw_json?.root_causes || [];
      const causeCodes = causes.map((c) => c.code);

      if (activeFilter === "unhealthy") return causes.length > 0;
      if (activeFilter === "check_failed") return Boolean(item.draft && !item.draft.passed);
      if (activeFilter !== "all") return causeCodes.includes(activeFilter);
      return true;
    });
  }, [rankedDeals, activeFilter, searchQuery]);

  if (!rankedDeals || rankedDeals.length === 0) {
    return <p className="muted">No diagnosed deals to display yet.</p>;
  }

  return (
    <div>
      <div className="filter-controls">
        <input
          type="text"
          className="filter-search"
          value={searchQuery}
          onChange={(e) => setSearchQuery(e.target.value)}
          placeholder="Search Deal ID (e.g. DEAL101)..."
        />
        <div className="filter-pills">
          {FILTERS.map((f) => (
            <button
              key={f.id}
              type="button"
              className={`pill-btn ${activeFilter === f.id ? "pill-active" : ""}`}
              onClick={() => setActiveFilter(f.id)}
            >
              {f.label}
            </button>
          ))}
        </div>
        <div className="muted filter-count">
          Showing {filteredDeals.length} of {rankedDeals.length} deals
        </div>
      </div>

      <div className="table-wrap">
        <table className="deal-table">
          <thead>
            <tr>
              <th>#</th>
              <th>Deal ID</th>
              <th>Urgency Score</th>
              <th>Pace</th>
              <th>Rev at Risk</th>
              <th>Root Causes</th>
              <th>Number Check</th>
              <th>Decision</th>
            </tr>
          </thead>
          <tbody>
            {filteredDeals.length === 0 ? (
              <tr>
                <td colSpan={8} className="muted" style={{ textAlign: "center", padding: "18px" }}>
                  No deals match the current filter.
                </td>
              </tr>
            ) : (
              filteredDeals.map((item, idx) => {
                const raw = item.raw_json || {};
                const perf = raw.performance_summary || {};
                const causes = raw.root_causes || [];
                const isSelected = item.deal_id === selectedDealId;

                return (
                  <tr
                    key={item.diagnosis_id}
                    className={isSelected ? "selected-row" : ""}
                    onClick={() => onSelectDeal(item.deal_id)}
                  >
                    <td>{idx + 1}</td>
                    <td className="mono">{item.deal_id}</td>
                    <td className="mono">{item.score.toFixed(2)}</td>
                    <td className="mono">
                      {perf.pace_pct !== undefined ? `${perf.pace_pct}%` : "-"}
                    </td>
                    <td className="mono">
                      {raw.revenue_at_risk !== undefined
                        ? `$${Number(raw.revenue_at_risk).toFixed(2)}`
                        : "-"}
                    </td>
                    <td>
                      {causes.length === 0 ? (
                        <span className="badge badge-ok">healthy</span>
                      ) : (
                        causes.map((c) => (
                          <span key={c.code} className="badge badge-warn">
                            {c.code}
                          </span>
                        ))
                      )}
                    </td>
                    <td>
                      {item.draft ? (
                        item.draft.passed ? (
                          <span className="badge badge-ok">passed</span>
                        ) : (
                          <span className="badge badge-fail">failed</span>
                        )
                      ) : (
                        <span className="muted">-</span>
                      )}
                    </td>
                    <td>
                      {item.decision ? (
                        <span className={`badge badge-dec-${item.decision.action}`}>
                          {item.decision.action}
                        </span>
                      ) : item.draft ? (
                        <span className="muted">pending</span>
                      ) : (
                        <span className="muted">-</span>
                      )}
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
