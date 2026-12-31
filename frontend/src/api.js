const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

async function request(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  if (!res.ok) {
    const detail = await res.text();
    throw new Error(`HTTP ${res.status}: ${detail}`);
  }
  return res.json();
}

export function fetchSampleDeals() {
  return request("/deals/sample");
}

export function startScan(dealIds) {
  return request("/scans", {
    method: "POST",
    body: JSON.stringify({ deal_ids: dealIds }),
  });
}

export function getScan(scanId) {
  return request(`/scans/${scanId}`);
}

export function submitDecision(draftId, action, editedText = null) {
  return request(`/drafts/${draftId}/decision`, {
    method: "POST",
    body: JSON.stringify({ action, edited_text: editedText }),
  });
}

export function verifyDraftPreview(rawJson, summary, nextAction, clientNote) {
  return request("/drafts/verify-preview", {
    method: "POST",
    body: JSON.stringify({
      raw_json: rawJson,
      summary,
      next_action: nextAction,
      client_note: clientNote,
    }),
  });
}

export function listScans() {
  return request("/scans");
}

export function listDecisions() {
  return request("/decisions");
}

export function runSpeedBenchmark() {
  return request("/benchmark/speed", { method: "POST" });
}
