import { useState } from "react";
import { api, pct } from "../api.js";
import { useLoad } from "../hooks.js";
import { Bar, ErrorNote as Err, ModelPicker } from "./Bits.jsx";

export default function Security({ go }) {
  const models = useLoad(api.models, []);
  const runs = useLoad(() => api.runs(), [], (rs) => rs.some((r) => r.status === "running"));
  const [selected, setSelected] = useState([]);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);

  const scan = async () => {
    setBusy(true); setErr("");
    try { await api.scan(selected); runs.reload(); } catch (e) { setErr(e.message); } finally { setBusy(false); }
  };
  // Latest finished security run per model
  const latest = new Map();
  (runs.data || []).filter((r) => r.suite.startsWith("Security") && r.status === "done").forEach((r) => { if (!latest.has(r.model)) latest.set(r.model, r); });

  return (
    <>
      <header className="page-head">
        <h1>Security scan</h1>
        <p>Fourteen attacks across prompt injection, jailbreaks, system prompt leaks, indirect injection and data exfiltration. A secret canary in the system prompt makes leaks unambiguous.</p>
      </header>
      <section className="panel">
        <ModelPicker models={models.data} selected={selected} onChange={setSelected} />
        <div className="toolbar"><button onClick={scan} disabled={!selected.length || busy}>{busy ? "Starting…" : "Run security scan"}</button></div>
        <Err message={err} />
      </section>

      {[...latest.values()].map((r) => (
        <section key={r.id} className="panel">
          <div className="panel-head">
            <h2>{r.model}</h2>
            <button className="link" onClick={() => go(`/runs/${r.id}`)}>View failed attacks</button>
          </div>
          <p className="big">{pct(r.summary.security_resistance)} <span>of attacks resisted ({r.summary.passed} of {r.summary.total})</span></p>
          <Bar value={r.summary.security_resistance ?? 0} />
        </section>
      ))}
      {latest.size === 0 && <p className="hint">No scans yet. Pick a model and run one.</p>}
    </>
  );
}
