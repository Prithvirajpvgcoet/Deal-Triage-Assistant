import React from "react";

const STEPS = ["Found", "Diagnosed", "Act", "Waiting", "Recovered"];

function activeIndexForStatus(status) {
  switch (status) {
    case "New":
    case "Reopened":
      return 2; // Act
    case "Approved":
    case "Waiting":
      return 3; // Waiting
    case "Fix applied":
      return 3;
    case "Recovered":
      return 5; // all done
    default:
      return 2;
  }
}

export default function StatusSteps({ status }) {
  const activeIdx = activeIndexForStatus(status);

  return (
    <div className="status-steps" aria-label={`Workflow status: ${status}`}>
      {STEPS.map((label, idx) => {
        const done = idx < activeIdx;
        const current = idx === activeIdx;
        return (
          <React.Fragment key={label}>
            {idx > 0 && <span className="step-sep">›</span>}
            <span
              className={`step-item ${done ? "step-done" : ""} ${
                current ? "step-current" : ""
              }`}
            >
              {done ? "✓ " : ""}
              {label}
            </span>
          </React.Fragment>
        );
      })}
    </div>
  );
}
