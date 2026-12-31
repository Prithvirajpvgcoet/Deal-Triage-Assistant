import React from "react";

function formatDisplayDate(isoDate) {
  if (!isoDate) return "";
  const dt = new Date(`${isoDate}T00:00:00Z`);
  return dt.toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  });
}

export default function AppHeader({
  activeNav,
  onSelectNav,
  referenceToday,
  demoMode,
  onOpenScanDialog,
  scanning,
}) {
  const navItems = [
    { id: "today", label: "Today" },
    { id: "all_deals", label: "All deals" },
    { id: "follow_ups", label: "Follow-ups" },
    { id: "resolved", label: "Resolved" },
  ];
  if (demoMode) {
    navItems.push({ id: "demo", label: "Demo tools" });
  }

  return (
    <header className="top-nav">
      <div className="top-nav-inner">
        <div className="nav-left">
          <span className="brand-title">Deal Triage</span>
          <nav className="nav-links" aria-label="Main navigation">
            {navItems.map((item) => (
              <button
                key={item.id}
                type="button"
                className={`nav-link ${activeNav === item.id ? "nav-link-active" : ""}`}
                onClick={() => onSelectNav(item.id)}
              >
                {item.label}
              </button>
            ))}
          </nav>
        </div>

        <div className="nav-right">
          {referenceToday && (
            <span className="nav-date">Data as of {formatDisplayDate(referenceToday)}</span>
          )}
          <button
            type="button"
            className="btn-scan-nav"
            onClick={onOpenScanDialog}
            disabled={scanning}
          >
            {scanning ? "Scanning..." : "Scan deals"}
          </button>
        </div>
      </div>
    </header>
  );
}
