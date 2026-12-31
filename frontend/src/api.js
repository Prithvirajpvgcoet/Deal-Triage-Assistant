const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

async function request(path, options = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  if (!res.ok) {
    let detail = await res.text();
    try {
      const parsed = JSON.parse(detail);
      if (parsed.detail) detail = parsed.detail;
    } catch {
      // keep raw text
    }
    throw new Error(detail || `HTTP ${res.status}`);
  }
  return res.json();
}

export function getMeta() {
  return request("/meta");
}

export function startScan(dealIds = null) {
  return request("/scans", {
    method: "POST",
    body: JSON.stringify({ deal_ids: dealIds && dealIds.length > 0 ? dealIds : null }),
  });
}

export function getScan(scanId) {
  return request(`/scans/${scanId}`);
}

export function getCases(params = {}) {
  const qs = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== "") qs.set(k, String(v));
  });
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return request(`/cases${suffix}`);
}

export function getCase(caseId) {
  return request(`/cases/${caseId}`);
}

export function createCaseDraft(caseId, audience = "buyer") {
  return request(`/cases/${caseId}/drafts`, {
    method: "POST",
    body: JSON.stringify({ audience }),
  });
}

export function assistCaseMessage(caseId, audience, currentText, instruction) {
  return request(`/cases/${caseId}/assist`, {
    method: "POST",
    body: JSON.stringify({
      audience,
      current_text: currentText,
      instruction,
    }),
  });
}

export function submitDecision(draftId, action, editedText = null, overrideReason = null) {
  return request(`/drafts/${draftId}/decision`, {
    method: "POST",
    body: JSON.stringify({
      action,
      edited_text: editedText,
      override_reason: overrideReason,
    }),
  });
}

export function sendCaseMessage(caseId, draftId = null) {
  return request(`/cases/${caseId}/send`, {
    method: "POST",
    body: JSON.stringify({ draft_id: draftId }),
  });
}

export function patchCase(caseId, payload) {
  return request(`/cases/${caseId}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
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

export function runSpeedBenchmark() {
  return request("/benchmark/speed", { method: "POST" });
}
