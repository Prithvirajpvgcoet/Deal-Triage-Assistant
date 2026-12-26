import React from "react";

export default function DealTable({ rankedDeals, selectedDealId, onSelectDeal }) {
  if (!rankedDeals || rankedDeals.length === 0) {
    return <p className="muted">No diagnosed deals to display yet.</p>;
  }

  return (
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
          {rankedDeals.map((item, idx) => {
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
          })}
        </tbody>
      </table>
    </div>
  );
}
