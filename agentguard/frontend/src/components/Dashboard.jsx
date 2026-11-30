import { useState } from "react";
import { api, pct, usd } from "../api.js";
import { useLoad } from "../hooks.js";
import { ErrorNote as Err, Rate, Stat, Verdict } from "./Bits.jsx";

function Trend({ points }) {
  if (points.length < 2) return <p className="hint">Run a suite at least twice to see a trend.</p>;
  const W = 640, H = 150, pad = 28;
  const x = (i) => pad + (i * (W - pad * 2)) / (points.length - 1);
  const y = (v) => H - pad - v * (H - pad * 2);
  const path = points.map((p, i) => `${i ? "L" : "M"}${x(i)},${y(p.pass_rate)}`).join(" ");
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="trend" role="img" aria-label="Pass rate across runs">
      {[0, 0.5, 1].map((t) => (
        <g key={t}>
          <line x1={pad} x2={W - pad} y1={y(t)} y2={y(t)} className="grid" />
          <text x={4} y={y(t) + 4}>{pct(t)}</text>
        </g>
      ))}
      <path d={path} className="line" />
      {points.map((p, i) => (
        <circle key={p.id} cx={x(i)} cy={y(p.pass_rate)} r="4.5" className={p.pass_rate >= 0.9 ? "dot good" : p.pass_rate >= 0.7 ? "dot warn" : "dot bad"}>
          <title>{`${p.label}: ${pct(p.pass_rate)}`}</title>
        </circle>
      ))}
    </svg>
  );
}

export default function Dashboard({ go }) {
  const { data, error, reload } = useLoad(api.dashboard, [], (d) => d.counts.running > 0);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  const demo = async () => {
    setBusy(true);
    try { await api.demo(); await reload(); } catch (e) { setErr(e.message); } finally { setBusy(false); }
  };

  if (error) return <Err message={`Could not reach the API: ${error}`} />;
  if (!data) return <p className="hint">Loading…</p>;

  if (data.empty) {
    return (
      <section className="first-run">
        <h1>Test an AI agent before it ships</h1>
        <p>Create a suite of test cases, run it against one or more models, and see accuracy, hallucinations, security weaknesses, latency and cost in one place.</p>
        <p>The demo loads a banking support agent, three simulated models and the built-in attack library. It needs no API key.</p>
        <button onClick={demo} disabled={busy}>{busy ? "Loading demo…" : "Load demo data"}</button>
        <Err message={err} />
      </section>
    );
  }

  return (
    <>
      <header className="page-head"><h1>Dashboard</h1></header>
      <dl className="stats">
        <Stat label="Runs" value={data.counts.runs} note={data.counts.running ? `${data.counts.running} in progress` : "all finished"} />
        <Stat label="Suites" value={data.counts.suites} />
        <Stat label="Models" value={data.counts.models} />
        <Stat label="Estimated spend" value={usd(data.total_cost_usd)} note="across all runs" />
      </dl>

      <section className="panel">
        <h2>Pass rate across runs</h2>
        <Trend points={data.trend} />
      </section>

      <section className="panel">
        <h2>Recent runs</h2>
        <div className="table-wrap">
          <table>
            <thead><tr><th>Suite</th><th>Model</th><th>Status</th><th className="num">Pass rate</th><th className="num">p95 latency</th><th className="num">Cost</th></tr></thead>
            <tbody>
              {data.recent.map((r) => (
                <tr key={r.id} className="click" tabIndex={0} onClick={() => go(`/runs/${r.id}`)} onKeyDown={(e) => e.key === "Enter" && go(`/runs/${r.id}`)}>
                  <td>{r.suite}</td><td>{r.model}</td><td><Verdict status={r.status} /></td>
                  <td className="num"><Rate value={r.summary.pass_rate} /></td>
                  <td className="num">{r.summary.latency_p95_ms != null ? `${Math.round(r.summary.latency_p95_ms)} ms` : "n/a"}</td>
                  <td className="num">{r.summary.cost_usd != null ? usd(r.summary.cost_usd) : "n/a"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}
