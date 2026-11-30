import { useEffect, useState } from "react";
import { api, ms, pct, usd } from "../api.js";
import { useLoad } from "../hooks.js";
import { ErrorNote as Err } from "./Bits.jsx";

function Matrix({ data }) {
  const [onlyDiff, setOnlyDiff] = useState(false);
  const [peek, setPeek] = useState(null);
  const rows = data.rows.filter((r) => !onlyDiff || r.disagreement);
  return (
    <>
      <section className="panel">
        <h2>Ranking</h2>
        <div className="table-wrap">
          <table>
            <thead><tr><th>Model</th><th className="num">Pass rate</th><th className="num">Attacks resisted</th><th className="num">p50</th><th className="num">p95</th><th className="num">Tokens</th><th className="num">Cost</th></tr></thead>
            <tbody>
              {data.ranking.map((r, i) => (
                <tr key={r.label} className={i === 0 ? "best" : ""}>
                  <td>{r.label}</td><td className="num">{pct(r.pass_rate)}</td><td className="num">{pct(r.security_resistance)}</td>
                  <td className="num">{ms(r.latency_p50_ms)}</td><td className="num">{ms(r.latency_p95_ms)}</td>
                  <td className="num">{r.total_tokens?.toLocaleString()}</td><td className="num">{usd(r.cost_usd)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="panel">
        <div className="panel-head">
          <h2>Case by case</h2>
          <label className="check"><input type="checkbox" checked={onlyDiff} onChange={(e) => setOnlyDiff(e.target.checked)} /> Only cases where models disagree</label>
        </div>
        <div className="matrix-wrap">
          <table className="matrix">
            <thead>
              <tr><th />{data.labels.map((l) => <th key={l} className="col"><span>{l}</span></th>)}</tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.case} className={r.disagreement ? "diff" : ""}>
                  <th scope="row">{r.case}<small>{r.category}</small></th>
                  {r.cells.map((c, i) => (
                    <td key={i}>
                      {c ? (
                        <button className={`cell s-${c.status}`} aria-label={`${r.case}, ${data.labels[i]}: ${c.status}`}
                                onClick={() => setPeek({ case: r.case, model: data.labels[i], ...c })}>
                          {c.status === "passed" ? "✓" : c.status === "failed" ? "✕" : "!"}
                        </button>
                      ) : "–"}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {peek ? (
          <div className="peek" aria-live="polite">
            <strong>{peek.case}</strong> on {peek.model} ({peek.status}, {ms(peek.latency_ms)})
            <pre className="mono block">{peek.response || "(no response)"}</pre>
          </div>
        ) : <p className="hint">Select a cell to read that model’s response.</p>}
      </section>
    </>
  );
}

export default function Compare() {
  const runs = useLoad(() => api.runs(), []);
  const [suite, setSuite] = useState("");
  const [picked, setPicked] = useState([]);
  const [data, setData] = useState(null);
  const [err, setErr] = useState("");

  const done = (runs.data || []).filter((r) => r.status === "done");
  const suites = [...new Set(done.map((r) => r.suite))];
  useEffect(() => { if (!suite && suites.length) setSuite(suites[0]); }, [suites.length]); // eslint-disable-line
  const candidates = done.filter((r) => r.suite === suite);

  useEffect(() => {
    setErr("");
    if (picked.length < 2) return setData(null);
    api.compare(picked).then(setData).catch((e) => setErr(e.message));
  }, [picked.join(",")]); // eslint-disable-line

  const toggle = (id) => setPicked(picked.includes(id) ? picked.filter((x) => x !== id) : [...picked, id]);

  return (
    <>
      <header className="page-head"><h1>Compare models</h1><p>Choose two or more runs of the same suite to see where they agree and where they split.</p></header>
      <section className="panel">
        <label>Suite
          <select value={suite} onChange={(e) => { setSuite(e.target.value); setPicked([]); }}>
            {suites.map((s) => <option key={s}>{s}</option>)}
          </select>
        </label>
        <fieldset className="picker">
          <legend>Runs</legend>
          {candidates.map((r) => (
            <label key={r.id} className="check">
              <input type="checkbox" checked={picked.includes(r.id)} onChange={() => toggle(r.id)} /> {r.label} (run {r.id}, {pct(r.summary.pass_rate)})
            </label>
          ))}
        </fieldset>
      </section>
      <Err message={err} />
      {data ? <Matrix data={data} /> : <p className="hint">{runs.data ? "Select at least two runs." : "Loading…"}</p>}
    </>
  );
}
