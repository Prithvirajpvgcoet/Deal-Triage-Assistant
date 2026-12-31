import React, { useEffect, useState } from "react";

export default function Playbook({ rootCauses }) {
  const [checked, setChecked] = useState({});

  useEffect(() => {
    setChecked({});
  }, [rootCauses]);

  if (!rootCauses || rootCauses.length === 0) return null;

  const primary = rootCauses[0];
  const steps = primary.playbook?.steps || [];
  if (steps.length === 0) return null;

  return (
    <div className="playbook-section">
      <h3 className="section-heading">What to do</h3>
      <ul className="playbook-list">
        {steps.map((step, i) => (
          <li key={i}>
            <label className="playbook-item">
              <input
                type="checkbox"
                checked={Boolean(checked[i])}
                onChange={() => setChecked((prev) => ({ ...prev, [i]: !prev[i] }))}
              />
              <span className={checked[i] ? "step-checked" : ""}>{step}</span>
            </label>
          </li>
        ))}
      </ul>
    </div>
  );
}
