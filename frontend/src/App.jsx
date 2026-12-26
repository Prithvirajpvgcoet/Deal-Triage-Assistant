import React, { useEffect, useState } from "react";
import { fetchSampleDeals, getScan, startScan, submitDecision } from "./api";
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
    } catch (err) {
      setErrorMsg(err.message);
    } finally {
      setDecisionBusy(false);
    }
  };

  const selectedDeal = scan?.ranked_deals?.find((d) => d.deal_id === selectedDealId) || null;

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

      {errorMsg && <div className="alert alert-fail">{errorMsg}</div>}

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
