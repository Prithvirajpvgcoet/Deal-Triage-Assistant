import React, { useEffect, useState } from "react";
import {
  fetchSampleDeals,
  getScan,
  listDecisions,
  listScans,
  runSpeedBenchmark,
  startScan,
  submitDecision,
} from "./api";
import DealTable from "./components/DealTable";
import DraftReview from "./components/DraftReview";

export default function App() {
  const [dealInput, setDealInput] = useState("");
  const [scanId, setScanId] = useState(null);
  const [scan, setScan] = useState(null);
  const [selectedDealId, setSelectedDealId] = useState(null);
  const [loading, setLoading] = useState(false);
  const [decisionBusy, setDecisionBusy] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const [scanHistory, setScanHistory] = useState([]);
  const [decisionsLog, setDecisionsLog] = useState([]);
  const [showAuditLog, setShowAuditLog] = useState(false);
  const [benchBusy, setBenchBusy] = useState(false);
  const [benchResult, setBenchResult] = useState(null);

  const refreshMeta = () => {
    listScans().then(setScanHistory).catch(() => {});
    listDecisions().then(setDecisionsLog).catch(() => {});
  };

  useEffect(() => {
    fetchSampleDeals()
      .then((res) => {
        if (res.deal_ids && res.deal_ids.length > 0) {
          setDealInput(res.deal_ids.join(", "));
        }
      })
      .catch(() => {
        setDealInput("DEAL001, DEAL002, DEAL003, DEAL101, DEAL999");
      });
    refreshMeta();
  }, []);

  useEffect(() => {
    if (!scanId) return;
    let cancelled = false;

    const poll = async () => {
      try {
        const data = await getScan(scanId);
        if (cancelled) return;
        setScan(data);
        if (!selectedDealId && data.ranked_deals?.length > 0) {
          setSelectedDealId(data.ranked_deals[0].deal_id);
        }
        if (data.status === "running") {
          setTimeout(poll, 750);
        } else {
          setLoading(false);
          refreshMeta();
        }
      } catch (err) {
        if (!cancelled) {
          setErrorMsg(err.message);
          setLoading(false);
        }
      }
    };

    poll();
    return () => {
      cancelled = true;
    };
  }, [scanId]);

  const handleStartScan = async (e) => {
    e.preventDefault();
    setErrorMsg("");
    const ids = dealInput
      .split(/[\s,]+/)
      .map((s) => s.trim())
      .filter(Boolean);
    if (ids.length === 0) {
      setErrorMsg("Enter at least one deal ID.");
      return;
    }

    setLoading(true);
    setScan(null);
    setSelectedDealId(null);
    try {
      const res = await startScan(ids);
      setScanId(res.scan_id);
    } catch (err) {
      setErrorMsg(err.message);
      setLoading(false);
    }
  };

  const handleDecision = async (draftId, action, editedText) => {
    setDecisionBusy(true);
    setErrorMsg("");
    try {
      await submitDecision(draftId, action, editedText);
      const updated = await getScan(scanId);
      setScan(updated);
      refreshMeta();
    } catch (err) {
      setErrorMsg(err.message);
    } finally {
      setDecisionBusy(false);
    }
  };

  const handleSpeedBenchmark = async () => {
    setBenchBusy(true);
    setErrorMsg("");
    try {
      const res = await runSpeedBenchmark();
      setBenchResult(res);
    } catch (err) {
      setErrorMsg(err.message);
    } finally {
      setBenchBusy(false);
    }
  };

  const handleExportApproved = () => {
    if (!scan) return;
    const approved = (scan.ranked_deals || []).filter(
      (d) => d.decision && (d.decision.action === "approve" || d.decision.action === "edit")
    );
    const lines = [
      `# Approved Deal Triage Notes (Scan ${scan.id.slice(0, 8)})`,
      "",
      ...approved.map((d) => {
        const note = d.decision.edited_text || d.draft?.client_note || "";
        return `## ${d.deal_id} (Score: ${d.score.toFixed(2)}, Action: ${d.decision.action})\n\n${note}\n`;
      }),
    ];
    const blob = new Blob([lines.join("\n")], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `approved-deal-notes-${scan.id.slice(0, 8)}.md`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const selectedDeal = scan?.ranked_deals?.find((d) => d.deal_id === selectedDealId) || null;

  const kpis = React.useMemo(() => {
    if (!scan) return null;
    const deals = scan.ranked_deals || [];
    const errorsCount = scan.errors?.length || 0;
    const unhealthyCount = deals.filter(
      (d) => (d.raw_json?.root_causes || []).length > 0
    ).length;
    const totalRevAtRisk = deals.reduce(
      (sum, d) => sum + Number(d.raw_json?.revenue_at_risk || 0),
      0
    );
    const drafts = deals.filter((d) => d.draft);
    const passedDrafts = drafts.filter((d) => d.draft.passed).length;
    const reviewedCount = drafts.filter((d) => d.decision).length;

    return {
      totalScanned: deals.length + errorsCount,
      unhealthyCount,
      totalRevAtRisk,
      passedDrafts,
      totalDrafts: drafts.length,
      reviewedCount,
    };
  }, [scan]);

  return (
    <div className="container">
      <header className="header">
        <div>
          <h1>Deal Triage Assistant</h1>
          <p className="subtitle">
            Batch scan synthetic PubMatic deals, rank by urgency, verify figures, and approve actions.
          </p>
        </div>
        {scan && (
          <div className="scan-status">
            Scan <span className="mono">{scan.id.slice(0, 8)}</span>:{" "}
            <span className={`badge badge-${scan.status === "completed" ? "ok" : "warn"}`}>
              {scan.status}
            </span>
          </div>
        )}
      </header>

      <form className="scan-bar" onSubmit={handleStartScan}>
        <input
          type="text"
          value={dealInput}
          onChange={(e) => setDealInput(e.target.value)}
          placeholder="Comma-separated deal IDs (e.g. DEAL001, DEAL002, DEAL999)"
        />
        <button className="btn btn-primary" type="submit" disabled={loading}>
          {loading ? "Scanning..." : "Start Scan"}
        </button>
      </form>

      <div className="toolbar-row">
        <div className="toolbar-group">
          <label className="muted" htmlFor="scan-history-select">
            Scan History:
          </label>
          <select
            id="scan-history-select"
            className="history-select"
            value={scanId || ""}
            onChange={(e) => {
              if (e.target.value) {
                setSelectedDealId(null);
                setScanId(e.target.value);
              }
            }}
          >
            <option value="">-- Select past scan --</option>
            {scanHistory.map((s) => (
              <option key={s.id} value={s.id}>
                {s.id.slice(0, 8)} · {s.status} · {s.diagnosed_count} deals ({new Date(s.started_at).toLocaleTimeString()})
              </option>
            ))}
          </select>
        </div>

        <div className="toolbar-group">
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            disabled={benchBusy}
            onClick={handleSpeedBenchmark}
          >
            {benchBusy ? "Benchmarking 20 deals..." : "Run Speed Demo (1 vs 10 parallel)"}
          </button>
          <button
            type="button"
            className="btn btn-secondary btn-sm"
            onClick={() => {
              refreshMeta();
              setShowAuditLog((v) => !v);
            }}
          >
            {showAuditLog ? "Hide Audit Log" : `Audit Log (${decisionsLog.length})`}
          </button>
          <button
            type="button"
            className="btn btn-approve btn-sm"
            disabled={
              !scan ||
              !(scan.ranked_deals || []).some(
                (d) => d.decision && (d.decision.action === "approve" || d.decision.action === "edit")
              )
            }
            onClick={handleExportApproved}
          >
            Export Approved Notes (MD)
          </button>
        </div>
      </div>

      {benchResult && (
        <div className="alert alert-ok">
          Parallelism Benchmark ({benchResult.deal_count} deals, {benchResult.delay_ms}ms mock delay):{" "}
          <strong>1-parallel = {benchResult.sequential_seconds}s</strong> →{" "}
          <strong>10-parallel = {benchResult.parallel_seconds}s</strong> (
          <strong>{benchResult.speedup}x faster</strong>)
        </div>
      )}

      {showAuditLog && (
        <div className="panel" style={{ marginBottom: "20px" }}>
          <div className="panel-header">
            <h2>Persistent Decisions Audit Log</h2>
            <span className="muted">{decisionsLog.length} recorded</span>
          </div>
          {decisionsLog.length === 0 ? (
            <p className="muted">No decisions recorded yet.</p>
          ) : (
            <div className="table-wrap" style={{ maxHeight: "240px" }}>
              <table className="deal-table">
                <thead>
                  <tr>
                    <th>Deal ID</th>
                    <th>Action</th>
                    <th>Final Note</th>
                    <th>Decided At</th>
                  </tr>
                </thead>
                <tbody>
                  {decisionsLog.map((d) => (
                    <tr key={d.id}>
                      <td className="mono">{d.deal_id}</td>
                      <td>
                        <span className={`badge badge-dec-${d.action}`}>{d.action}</span>
                      </td>
                      <td>{d.edited_text || d.client_note}</td>
                      <td className="muted">{new Date(d.decided_at).toLocaleString()}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {errorMsg && <div className="alert alert-fail">{errorMsg}</div>}

      {kpis && (
        <section className="kpi-grid" aria-label="Triage summary metrics">
          <div className="kpi-card">
            <span className="kpi-label">Deals Scanned</span>
            <strong className="kpi-value mono">{kpis.totalScanned}</strong>
          </div>
          <div className="kpi-card">
            <span className="kpi-label">Unhealthy Deals</span>
            <strong className="kpi-value mono kpi-warn">{kpis.unhealthyCount}</strong>
          </div>
          <div className="kpi-card">
            <span className="kpi-label">Revenue at Risk</span>
            <strong className="kpi-value mono">
              ${kpis.totalRevAtRisk.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
            </strong>
          </div>
          <div className="kpi-card">
            <span className="kpi-label">Number Check</span>
            <strong className="kpi-value mono kpi-ok">
              {kpis.passedDrafts} / {kpis.totalDrafts} passed
            </strong>
          </div>
          <div className="kpi-card">
            <span className="kpi-label">Human Reviewed</span>
            <strong className="kpi-value mono">
              {kpis.reviewedCount} / {kpis.totalDrafts}
            </strong>
          </div>
        </section>
      )}

      <div className="grid">
        <div className="panel">
          <div className="panel-header">
            <h2>Ranked Deals</h2>
            {scan && <span className="muted">{scan.ranked_deals.length} diagnosed</span>}
          </div>
          <DealTable
            rankedDeals={scan?.ranked_deals || []}
            selectedDealId={selectedDealId}
            onSelectDeal={setSelectedDealId}
          />

          {scan?.errors && scan.errors.length > 0 && (
            <div className="errors-box">
              <h3>Scan Errors ({scan.errors.length})</h3>
              <ul>
                {scan.errors.map((err) => (
                  <li key={err.deal_id}>
                    <span className="mono">{err.deal_id}</span>: {err.error}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>

        <DraftReview deal={selectedDeal} onDecision={handleDecision} busy={decisionBusy} />
      </div>
    </div>
  );
}
