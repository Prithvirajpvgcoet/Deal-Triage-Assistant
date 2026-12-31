import React from "react";

export default function PacingBar({ deliveredPct, expectedPct }) {
  const actual = Math.max(0, Math.min(100, Number(deliveredPct || 0)));
  const expected = Math.max(0, Math.min(100, Number(expectedPct || 0)));
  const fillColor = actual < expected * 0.6 ? "#b91c1c" : "#b45309";

  return (
    <div className="pacing-bar-wrap" aria-label={`${actual}% delivered, ${expected}% expected`}>
      <div className="pacing-track">
        <div
          className="pacing-fill"
          style={{ width: `${actual}%`, backgroundColor: fillColor }}
        />
        <div
          className="pacing-expected-tick"
          style={{ left: `${expected}%` }}
          title={`Expected: ${expected}%`}
        />
      </div>
      <div className="pacing-caption">
        {Math.round(actual)}% delivered, {Math.round(expected)}% expected by now
      </div>
    </div>
  );
}
