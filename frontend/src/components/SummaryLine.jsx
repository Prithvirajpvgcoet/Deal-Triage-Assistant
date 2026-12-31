import React from "react";

export default function SummaryLine({ urgentCount, flaggedCount, totalValueAtRisk }) {
  return (
    <section className="summary-line">
      <h1>
        {urgentCount} flagged {urgentCount === 1 ? "deal ends" : "deals end"} within 3 days
      </h1>
      <p className="summary-subtitle">
        {flaggedCount} {flaggedCount === 1 ? "deal needs" : "deals need"} attention, with{" "}
        <strong>
          ${Number(totalValueAtRisk || 0).toLocaleString(undefined, { maximumFractionDigits: 0 })}
        </strong>{" "}
        of value still undelivered.
      </p>
    </section>
  );
}
