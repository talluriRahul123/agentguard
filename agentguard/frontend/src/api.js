async function request(path, options) {
  const res = await fetch(`/api${path}`, options);
  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      message = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {
      /* not JSON */
    }
    throw new Error(message);
  }
  if (res.status === 204) return null;
  const type = res.headers.get("content-type") || "";
  return type.includes("json") ? res.json() : res.text();
}
const json = (method, body) => ({ method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

export const api = {
  dashboard: () => request("/dashboard"),
  demo: () => request("/demo", { method: "POST" }),
  models: () => request("/models"),
  addModel: (m) => request("/models", json("POST", m)),
  deleteModel: (id) => request(`/models/${id}`, { method: "DELETE" }),
  suites: () => request("/suites"),
  suite: (id) => request(`/suites/${id}`),
  addSuite: (s) => request("/suites", json("POST", s)),
  addCase: (id, c) => request(`/suites/${id}/cases`, json("POST", c)),
  deleteCase: (id) => request(`/cases/${id}`, { method: "DELETE" }),
  runSuite: (id, model_ids) => request(`/suites/${id}/run`, json("POST", { model_ids })),
  scan: (model_ids) => request("/security/scan", json("POST", { model_ids })),
  runs: (suiteId) => request(`/runs${suiteId ? `?suite_id=${suiteId}` : ""}`),
  run: (id) => request(`/runs/${id}`),
  baseline: (id) => request(`/runs/${id}/baseline`, { method: "POST" }),
  report: (id) => request(`/runs/${id}/report`),
  compare: (ids) => request(`/compare?run_ids=${ids.join(",")}`),
};

export const pct = (v) => (v == null ? "n/a" : `${Math.round(v * 100)}%`);
export const ms = (v) => `${Math.round(v ?? 0)} ms`;
export const usd = (v) => (v == null ? "n/a" : v < 0.01 ? `$${v.toFixed(5)}` : `$${v.toFixed(3)}`);

export function download(filename, text) {
  const url = URL.createObjectURL(new Blob([text], { type: "text/markdown" }));
  Object.assign(document.createElement("a"), { href: url, download: filename }).click();
  URL.revokeObjectURL(url);
}
