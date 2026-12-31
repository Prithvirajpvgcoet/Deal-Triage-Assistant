import React, { useEffect, useState } from "react";
import {
  createCaseDraft,
  getCase,
  getCases,
  getMeta,
  getScan,
  patchCase,
  runSpeedBenchmark,
  sendCaseMessage,
  startScan,
  submitDecision,
  verifyDraftPreview,
} from "./api";
import AppHeader from "./components/AppHeader";
import SummaryLine from "./components/SummaryLine";
import PriorityList from "./components/PriorityList";
import CasePanel from "./components/CasePanel";

export default function App() {
  const [meta, setMeta] = useState({
    reference_today: "2026-12-26",
    demo_mode: true,
  });
  const [activeNav, setActiveNav] = useState("today");
  const [listTab, setListTab] = useState("priority");

  // Cases & selected case
  const [caseSummary, setCaseSummary] = useState({
    urgent_ending_soon_count: 0,
    flagged_count: 0,
    total_value_at_risk: 0,
    cases: [],
  });
  const [selectedCaseId, setSelectedCaseId] = useState(null);
  const [caseDetail, setCaseDetail] = useState(null);
  const [loadingCases, setLoadingCases] = useState(false);
  const [busy, setBusy] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");

  // All deals filters
  const [search, setSearch] = useState("");
  const [causeFilter, setCauseFilter] = useState("");
  const [typeFilter, setTypeFilter] = useState("");
  const [buyerFilter, setBuyerFilter] = useState("");
  const [dspFilter, setDspFilter] = useState("");

  // Scan modal dialog
  const [showScanDialog, setShowScanDialog] = useState(false);
  const [scanCsvInput, setScanCsvInput] = useState("");
  const [scanning, setScanning] = useState(false);
  const [scanErrors, setScanErrors] = useState([]);

  // Demo tools
  const [benchResult, setBenchResult] = useState(null);
  const [checkerTestResult, setCheckerTestResult] = useState(null);
  const [toastMsg, setToastMsg] = useState("");

  const showToast = (msg) => {
    setToastMsg(msg);
    setTimeout(() => setToastMsg((prev) => (prev === msg ? "" : prev)), 3500);
  };

  const loadCases = async (overrideParams = {}, { silent = false } = {}) => {
    if (!silent && caseSummary.cases.length === 0) {
      setLoadingCases(true);
    }
    try {
      const tabParam =
        activeNav === "today"
          ? listTab
          : activeNav === "follow_ups"
          ? "waiting"
          : activeNav === "resolved"
          ? "resolved"
          : "all";

      const data = await getCases({
        tab: tabParam,
        cause: activeNav === "all_deals" ? causeFilter : "",
        deal_type: activeNav === "all_deals" ? typeFilter : "",
        buyer: activeNav === "all_deals" ? buyerFilter : "",
        dsp: activeNav === "all_deals" ? dspFilter : "",
        search: activeNav === "all_deals" ? search : "",
        ...overrideParams,
      });
      setCaseSummary(data);

      if (data.cases.length > 0) {
        const stillPresent = data.cases.some((c) => c.id === selectedCaseId);
        if (!stillPresent) {
          setSelectedCaseId(data.cases[0].id);
        } else if (selectedCaseId) {
          const updatedDetail = await getCase(selectedCaseId);
          setCaseDetail(updatedDetail);
        }
      } else {
        setSelectedCaseId(null);
        setCaseDetail(null);
      }
    } catch (err) {
      setErrorMsg(err.message);
    } finally {
      setLoadingCases(false);
    }
  };

  useEffect(() => {
    getMeta().then(setMeta).catch(() => {});
  }, []);

  useEffect(() => {
    if (activeNav !== "demo") {
      loadCases();
    }
  }, [activeNav, listTab, causeFilter, typeFilter, buyerFilter, dspFilter]);

  useEffect(() => {
    if (!selectedCaseId) {
      setCaseDetail(null);
      return;
    }
    getCase(selectedCaseId)
      .then(setCaseDetail)
      .catch((err) => setErrorMsg(err.message));
  }, [selectedCaseId]);

  const refreshSelectedAndList = async () => {
    await loadCases({}, { silent: true });
  };

  const handleRunScan = async (allDeals = false) => {
    setErrorMsg("");
    setScanErrors([]);
    setScanning(true);
    setShowScanDialog(false);

    const ids = allDeals
      ? null
      : scanCsvInput
          .split(/[\s,]+/)
          .map((s) => s.trim())
          .filter(Boolean);

    try {
      const res = await startScan(ids);
      const poll = async () => {
        const statusData = await getScan(res.scan_id);
        if (statusData.status === "running") {
          setTimeout(poll, 600);
        } else {
          setScanning(false);
          setScanErrors(statusData.errors || []);
          await loadCases();
        }
      };
      poll();
    } catch (err) {
      setErrorMsg(err.message);
      setScanning(false);
    }
  };

  const handleGenerateDraft = async (caseId, audience) => {
    setBusy(true);
    setErrorMsg("");
    try {
      await createCaseDraft(caseId, audience);
      await refreshSelectedAndList();
    } catch (err) {
      setErrorMsg(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleDecision = async (draftId, action, editedText, overrideReason) => {
    setBusy(true);
    setErrorMsg("");
    const currentDealId = caseDetail?.deal_id;
    try {
      await submitDecision(draftId, action, editedText, overrideReason);
      await refreshSelectedAndList();
      if (action === "approve" && currentDealId) {
        showToast(`${currentDealId} approved and moved to Resolved.`);
      }
    } catch (err) {
      setErrorMsg(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleSendSimulated = async (caseId, draftId) => {
    setBusy(true);
    setErrorMsg("");
    try {
      await sendCaseMessage(caseId, draftId);
      await refreshSelectedAndList();
    } catch (err) {
      setErrorMsg(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handlePatchCase = async (caseId, payload) => {
    setBusy(true);
    setErrorMsg("");
    try {
      await patchCase(caseId, payload);
      await refreshSelectedAndList();
    } catch (err) {
      setErrorMsg(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleSpeedTest = async () => {
    setBusy(true);
    setErrorMsg("");
    try {
      const res = await runSpeedBenchmark();
      setBenchResult(res);
    } catch (err) {
      setErrorMsg(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleCheckerTest = async () => {
    if (!caseDetail?.diagnosis) return;
    setBusy(true);
    setErrorMsg("");
    try {
      const res = await verifyDraftPreview(
        caseDetail.diagnosis,
        `Deal ${caseDetail.deal_id} delivered 999,999 impressions at 88.50 CPM.`,
        "Check floor.",
        "Invented figures test."
      );
      setCheckerTestResult(res);
    } catch (err) {
      setErrorMsg(err.message);
    } finally {
      setBusy(false);
    }
  };

  const uniqueBuyers = [...new Set(caseSummary.cases.map((c) => c.buyer))].sort();
  const uniqueDsps = [...new Set(caseSummary.cases.map((c) => c.dsp))].sort();

  return (
    <div className="app-shell">
      <AppHeader
        activeNav={activeNav}
        onSelectNav={setActiveNav}
        referenceToday={meta.reference_today}
        demoMode={meta.demo_mode}
        onOpenScanDialog={() => setShowScanDialog(true)}
        scanning={scanning}
      />

      <main className="main-container">
        {errorMsg && (
          <div className="banner-error" role="alert">
            <span>{errorMsg}</span>
            <button type="button" onClick={() => setErrorMsg("")}>
              ×
            </button>
          </div>
        )}

        {toastMsg && (
          <div className="banner-toast" role="status">
            <span>✓ {toastMsg}</span>
          </div>
        )}

        {scanErrors.length > 0 && (
          <div className="banner-warn">
            {scanErrors.length} deal(s) failed during scan:{" "}
            {scanErrors.map((e) => `${e.deal_id} (${e.error})`).join(", ")}
          </div>
        )}

        {activeNav === "today" && (
          <>
            <SummaryLine
              urgentCount={caseSummary.urgent_ending_soon_count}
              flaggedCount={caseSummary.flagged_count}
              totalValueAtRisk={caseSummary.total_value_at_risk}
            />
            <div className="two-col-grid">
              <PriorityList
                cases={caseSummary.cases}
                activeTab={listTab}
                onTabChange={setListTab}
                selectedCaseId={selectedCaseId}
                onSelectCase={setSelectedCaseId}
                loading={loadingCases}
              />
              <CasePanel
                caseDetail={caseDetail}
                onGenerateDraft={handleGenerateDraft}
                onDecision={handleDecision}
                onSendSimulated={handleSendSimulated}
                onPatchCase={handlePatchCase}
                busy={busy}
              />
            </div>
          </>
        )}

        {activeNav === "all_deals" && (
          <>
            <div className="filters-bar card">
              <input
                type="text"
                placeholder="Search deal ID, name, buyer, DSP..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && loadCases()}
              />
              <select value={causeFilter} onChange={(e) => setCauseFilter(e.target.value)}>
                <option value="">All causes</option>
                <option value="blocked_creative">Creative is blocked</option>
                <option value="high_floor">Floor above average bid</option>
                <option value="low_bid_rate">Buyer is rarely bidding</option>
                <option value="narrow_targeting">Targeting is too narrow</option>
                <option value="pacing_behind">Behind pace</option>
              </select>
              <select value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)}>
                <option value="">All types</option>
                <option value="PG">PG</option>
                <option value="PMP">PMP</option>
              </select>
              <select value={buyerFilter} onChange={(e) => setBuyerFilter(e.target.value)}>
                <option value="">All buyers</option>
                {uniqueBuyers.map((b) => (
                  <option key={b} value={b}>
                    {b}
                  </option>
                ))}
              </select>
              <select value={dspFilter} onChange={(e) => setDspFilter(e.target.value)}>
                <option value="">All DSPs</option>
                {uniqueDsps.map((d) => (
                  <option key={d} value={d}>
                    {d}
                  </option>
                ))}
              </select>
              <button type="button" className="btn-outline" onClick={() => loadCases()}>
                Apply
              </button>
            </div>
            <div className="two-col-grid">
              <PriorityList
                cases={caseSummary.cases}
                activeTab="all"
                onTabChange={() => {}}
                selectedCaseId={selectedCaseId}
                onSelectCase={setSelectedCaseId}
                loading={loadingCases}
              />
              <CasePanel
                caseDetail={caseDetail}
                onGenerateDraft={handleGenerateDraft}
                onDecision={handleDecision}
                onSendSimulated={handleSendSimulated}
                onPatchCase={handlePatchCase}
                busy={busy}
              />
            </div>
          </>
        )}

        {activeNav === "follow_ups" && (
          <div className="card table-card">
            <h2>Follow-ups (Waiting on buyer / fix applied)</h2>
            {caseSummary.cases.length === 0 ? (
              <p className="muted-dark">No cases currently waiting on buyer.</p>
            ) : (
              <table className="simple-table">
                <thead>
                  <tr>
                    <th>Deal ID</th>
                    <th>Status</th>
                    <th>Cause</th>
                    <th>Days Waiting</th>
                    <th>Days Left</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {caseSummary.cases.map((c) => (
                    <tr key={c.id}>
                      <td>
                        <button
                          type="button"
                          className="btn-link"
                          onClick={() => {
                            setSelectedCaseId(c.id);
                            setActiveNav("today");
                          }}
                        >
                          {c.deal_id}
                        </button>
                      </td>
                      <td>
                        <span className="status-chip">{c.status}</span>
                      </td>
                      <td>{c.primary_cause_label}</td>
                      <td>{c.days_waiting}d</td>
                      <td>{c.days_left}d</td>
                      <td>
                        {c.status === "Waiting" && (
                          <button
                            type="button"
                            className="btn-outline"
                            disabled={busy}
                            onClick={() =>
                              handlePatchCase(c.id, {
                                status: "Fix applied",
                                note: "Fix recorded from Follow-ups.",
                              })
                            }
                          >
                            Mark fix applied
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        )}

        {activeNav === "resolved" && (
          <div className="card table-card">
            <h2>Resolved (Approved, Recovered & Dismissed deals)</h2>
            {caseSummary.cases.length === 0 ? (
              <p className="muted-dark">No approved, recovered, or dismissed deals yet.</p>
            ) : (
              <table className="simple-table">
                <thead>
                  <tr>
                    <th>Deal ID</th>
                    <th>Type</th>
                    <th>Buyer</th>
                    <th>Status</th>
                    <th>Delivered</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {caseSummary.cases.map((c) => (
                    <tr key={c.id}>
                      <td>
                        <button
                          type="button"
                          className="btn-link"
                          onClick={() => {
                            setSelectedCaseId(c.id);
                            setActiveNav("all_deals");
                          }}
                        >
                          {c.deal_id}
                        </button>
                      </td>
                      <td>{c.deal_type}</td>
                      <td>{c.buyer}</td>
                      <td>
                        <span className="status-chip">{c.status}</span>
                      </td>
                      <td>{c.delivered_pct}%</td>
                      <td>
                        {c.status === "Approved" && (
                          <button
                            type="button"
                            className="btn-send-sim"
                            disabled={busy}
                            onClick={() => handleSendSimulated(c.id, null)}
                          >
                            Send (simulated)
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        )}

        {activeNav === "demo" && meta.demo_mode && (
          <div className="card table-card">
            <h2>Demo tools</h2>
            <div className="demo-actions">
              <button
                type="button"
                className="btn-primary-blue"
                disabled={busy}
                onClick={handleSpeedTest}
              >
                Run speed test (1 vs 10 parallel)
              </button>
              <button
                type="button"
                className="btn-outline"
                disabled={busy || !caseDetail?.diagnosis}
                onClick={handleCheckerTest}
              >
                Test number checker (inject hallucination)
              </button>
            </div>
            {benchResult && (
              <div className="demo-result">
                Speed benchmark ({benchResult.deal_count} deals, {benchResult.delay_ms}ms delay):
                1-parallel = <strong>{benchResult.sequential_seconds}s</strong> → 10-parallel ={" "}
                <strong>{benchResult.parallel_seconds}s</strong> ({benchResult.speedup}x faster)
              </div>
            )}
            {checkerTestResult && (
              <div className="demo-result">
                Checker test: passed={String(checkerTestResult.passed)}, unmatched=
                {checkerTestResult.unmatched_numbers.join(", ")}
              </div>
            )}
            {caseDetail?.diagnosis && (
              <details className="history-details" open>
                <summary>Selected case raw JSON ({caseDetail.deal_id})</summary>
                <pre className="raw-json-pre">
                  {JSON.stringify(caseDetail.diagnosis, null, 2)}
                </pre>
              </details>
            )}
          </div>
        )}
      </main>

      {showScanDialog && (
        <div className="modal-backdrop" role="dialog" aria-modal="true" aria-label="Scan deals">
          <div className="modal-card">
            <h2>Scan deals</h2>
            <p className="muted-dark">
              Scan all synthetic deals, or paste comma/newline-separated deal IDs below.
            </p>
            <textarea
              rows={4}
              value={scanCsvInput}
              onChange={(e) => setScanCsvInput(e.target.value)}
              placeholder="Leave blank to scan all 103 deals, or enter e.g. DEAL101, DEAL058, DEAL999"
            />
            <div className="modal-actions">
              <button
                type="button"
                className="btn-primary-blue"
                onClick={() => handleRunScan(false)}
              >
                {scanCsvInput.trim() ? "Scan entered IDs" : "Scan all deals"}
              </button>
              <button
                type="button"
                className="btn-outline"
                onClick={() => setShowScanDialog(false)}
              >
                Cancel
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
