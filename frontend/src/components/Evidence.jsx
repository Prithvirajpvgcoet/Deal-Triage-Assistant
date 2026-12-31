import React from "react";

export default function Evidence({ diagnosis, forecast }) {
  if (!diagnosis) return null;
  const info = diagnosis.deal_info || {};
  const perf = diagnosis.performance_summary || {};
  const avgBelowFloor = Number(perf.avg_bid) < Number(info.floor);
  const lowBidRate = Number(perf.bid_rate) < 0.05;
  const blockedCreative = info.creative_status !== "approved";

  return (
    <div className="evidence-section">
      <div className="evidence-grid">
        <div className="evidence-tile">
          <span className="evidence-label">Floor price</span>
          <strong className="evidence-val">${Number(info.floor || 0).toFixed(2)}</strong>
        </div>
        <div className="evidence-tile">
          <span className="evidence-label">Average bid</span>
          <strong className={`evidence-val ${avgBelowFloor ? "val-alert" : ""}`}>
            ${Number(perf.avg_bid || 0).toFixed(2)}
          </strong>
        </div>
        <div className="evidence-tile">
          <span className="evidence-label">Bid rate</span>
          <strong className={`evidence-val ${lowBidRate ? "val-alert" : ""}`}>
            {Math.round(Number(perf.bid_rate || 0) * 100)}%
          </strong>
        </div>
        {blockedCreative && (
          <div className="evidence-tile">
            <span className="evidence-label">Creative</span>
            <strong className="evidence-val val-alert">{info.creative_status}</strong>
          </div>
        )}
      </div>

      {forecast && (
        <div className="forecast-note">
          {forecast.too_early ? (
            <span>Too early to forecast (no full day elapsed).</span>
          ) : forecast.is_last_day ? (
            <span>
              Last day of deal — {Number(forecast.remaining_impressions).toLocaleString()} impressions
              remaining. {forecast.assumption}
            </span>
          ) : (
            <span>
              Projected shortfall: {Number(forecast.projected_shortfall).toLocaleString()} imp (
              ${Number(forecast.value_at_risk).toLocaleString(undefined, { maximumFractionDigits: 0 })}{" "}
              at risk). {forecast.assumption}
            </span>
          )}
        </div>
      )}
    </div>
  );
}
