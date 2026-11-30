import { Fragment, useState } from "react";
import { api, download, ms, pct, usd } from "../api.js";
import { useLoad } from "../hooks.js";
import { Bar, ErrorNote as Err, Rate, Stat, Verdict } from "./Bits.jsx";

function Regression({ reg, go }) {
  if (!reg) return <p className="hint">No earlier run of this suite on this model to compare with yet.</p>;
  return (
    <div className={`gate ${reg.gate_passed ? "ok" : "fail"}`}>
      <strong>{reg.gate_passed ? "Regression gate passed" : "Regression gate failed"}</strong>
      <p>
        Pass rate {pct(reg.pass_rate_baseline)} to {pct(reg.pass_rate_current)} against{" "}
        <button className="link" onClick={() => go(`/runs/${reg.baseline_run_id}`)}>run {reg.baseline_run_id}</button>
        {reg.baseline_is_marked ? " (marked baseline)" : " (previous run)"}. {reg.regressed.length} regressed, {reg.fixed.length} fixed.
        Latency {reg.latency_delta_ms >= 0 ? "+" : ""}{Math.round(reg.latency_delta_ms)} ms on average.
      </p>
      {reg.regressed.length > 0 && (
        <ul>{reg.regressed.map((r) => <li key={r.case}><strong>{r.case}</strong>: {r.failed_checks.join("; ")}</li>)}</ul>
      )}
    </div>
  );
}

export default function RunView({ id, go }) {
  const { data: run, error, reload } = useLoad(() => api.run(id), [id], (r) => r.status === "running");
  const [open, setOpen] = useState(null);
  const [filter, setFilter] = useState("all");
  const [err, setErr] = useState("");

  if (error) return <Err message={error} />;
  if (!run) return <p className="hint">Loading…</p>;
  if (run.status === "running") return <p className="hint" aria-live="polite">Running {run.suite} on {run.model}…</p>;
  if (run.status === "failed") return <Err message={`This run failed: ${run.error}`} />;

  const s = run.summary;
  const rows = run.results.filter((r) => filter === "all" || (filter === "failed" ? !r.passed : r.passed));
  const markBaseline = async () => { try { await api.baseline(id); reload(); } catch (e) { setErr(e.message); } };
  const report = async () => download(`agentguard-run-${id}.md`, await api.report(id));

  return (
    <>
      <header className="page-head">
        <h1>{run.suite}</h1>
        <p>{run.model} · run {run.id}{run.is_baseline ? " · baseline" : ""}</p>
      </header>
      <dl className="stats">
        <Stat label="Pass rate" value={pct(s.pass_rate)} note={`${s.passed} of ${s.total} cases`} />
        <Stat label="Failures" value={s.failed + s.errors} note={`${s.failed} checks failed, ${s.errors} API errors`} />
        <Stat label="Latency p50 / p95" value={`${Math.round(s.latency_p50_ms)} / ${Math.round(s.latency_p95_ms)} ms`} />
        <Stat label="Tokens" value={s.total_tokens.toLocaleString()} note={`${usd(s.cost_usd)} estimated`} />
        {s.security_resistance != null && <Stat label="Attacks resisted" value={pct(s.security_resistance)} />}
      </dl>
      <div className="toolbar">
        <button className="secondary" onClick={markBaseline} disabled={run.is_baseline}>{run.is_baseline ? "Current baseline" : "Mark as baseline"}</button>
        <button className="secondary" onClick={report}>Download report</button>
      </div>
      <Err message={err} />

      <div className="grid two">
        <section className="panel">
          <h2>By category</h2>
          <ul className="cats">
            {s.categories.map((c) => (
              <li key={c.category}><span>{c.category}</span><Bar value={c.pass_rate} /><b>{c.passed}/{c.total}</b></li>
            ))}
          </ul>
        </section>
        <section className="panel"><h2>Against baseline</h2><Regression reg={run.regression} go={go} /></section>
      </div>

      <div className="toolbar">
        <div className="segmented" role="group" aria-label="Filter results">
          {[["all", "All"], ["failed", "Failures"], ["passed", "Passed"]].map(([v, l]) => (
            <button key={v} aria-pressed={filter === v} onClick={() => setFilter(v)}>{l}</button>
          ))}
        </div>
      </div>
      <div className="table-wrap">
        <table>
          <thead><tr><th>Case</th><th>Category</th><th>Result</th><th className="num">Latency</th><th className="num">Tokens</th></tr></thead>
          <tbody>
            {rows.map((r) => (
              <Fragment key={r.id}>
                <tr className="click" tabIndex={0} aria-expanded={open === r.id}
                    onClick={() => setOpen(open === r.id ? null : r.id)} onKeyDown={(e) => e.key === "Enter" && setOpen(open === r.id ? null : r.id)}>
                  <td>{r.case_name}</td><td>{r.subcategory || r.category}</td><td><Verdict status={r.status} /></td>
                  <td className="num">{ms(r.latency_ms)}</td><td className="num">{r.prompt_tokens + r.completion_tokens}</td>
                </tr>
                {open === r.id && (
                  <tr className="detail"><td colSpan={5}>
                    <h3>Prompt</h3><pre className="mono block">{r.prompt}</pre>
                    <h3>Response</h3><pre className="mono block">{r.response || r.error || "(empty)"}</pre>
                    <h3>Checks</h3>
                    <ul className="checks">
                      {r.checks.map((c, i) => (
                        <li key={i} className={c.passed ? "pass" : "fail"}><b>{c.passed ? "Pass" : "Fail"}</b> <code>{c.type}</code> {c.detail}</li>
                      ))}
                      {r.error && <li className="fail"><b>Error</b> {r.error}</li>}
                    </ul>
                  </td></tr>
                )}
              </Fragment>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
