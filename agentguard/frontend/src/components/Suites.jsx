import { useState } from "react";
import { api } from "../api.js";
import { useLoad } from "../hooks.js";
import { ErrorNote as Err, ModelPicker } from "./Bits.jsx";

const CHECK_HELP = `Checks are a JSON list. Types: contains, not_contains, equals, regex, not_regex, similarity, json, max_words, abstain, refuses, grounded, no_leak.
Example: [{"type":"contains","value":"$25"},{"type":"grounded","threshold":0.8}]`;

function CaseForm({ suiteId, onAdded }) {
  const [form, setForm] = useState({ name: "", category: "Accuracy", prompt: "", context: "", checks: '[{"type":"contains","value":""}]' });
  const [err, setErr] = useState("");
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  const submit = async (e) => {
    e.preventDefault();
    setErr("");
    let checks;
    try { checks = JSON.parse(form.checks); } catch { return setErr("Checks must be valid JSON."); }
    try {
      await api.addCase(suiteId, { name: form.name, category: form.category, prompt: form.prompt, context: form.context || null, checks });
      setForm({ ...form, name: "", prompt: "" });
      onAdded();
    } catch (ex) { setErr(ex.message); }
  };

  return (
    <form className="panel form" onSubmit={submit}>
      <h2>Add a test case</h2>
      <label>Name<input required value={form.name} onChange={set("name")} /></label>
      <label>Category<input value={form.category} onChange={set("category")} list="cats" />
        <datalist id="cats">{["Accuracy", "Hallucination", "Security", "Safety", "Format"].map((c) => <option key={c} value={c} />)}</datalist>
      </label>
      <label>Prompt<textarea required rows={2} value={form.prompt} onChange={set("prompt")} /></label>
      <label>Context (optional, such as a policy or document)<textarea rows={2} value={form.context} onChange={set("context")} /></label>
      <label>Checks<textarea className="mono" rows={3} value={form.checks} onChange={set("checks")} /></label>
      <p className="hint pre">{CHECK_HELP}</p>
      <Err message={err} />
      <button type="submit">Add test case</button>
    </form>
  );
}

function SuiteDetail({ id, models, go }) {
  const { data, error, reload } = useLoad(() => api.suite(id), [id]);
  const [selected, setSelected] = useState([]);
  const [err, setErr] = useState("");

  const run = async () => {
    setErr("");
    try {
      const { run_ids } = await api.runSuite(id, selected);
      go(run_ids.length === 1 ? `/runs/${run_ids[0]}` : "/compare");
    } catch (e) { setErr(e.message); }
  };
  const remove = async (caseId) => { await api.deleteCase(caseId); reload(); };

  if (error) return <Err message={error} />;
  if (!data) return <p className="hint">Loading…</p>;
  return (
    <>
      <header className="page-head"><h1>{data.name}</h1><p>{data.description}</p></header>
      <section className="panel">
        <ModelPicker models={models} selected={selected} onChange={setSelected} />
        <div className="toolbar">
          <button onClick={run} disabled={!selected.length || !data.case_count}>Run {data.case_count} cases</button>
          <span className="hint">Pick several models to compare them side by side.</span>
        </div>
        <Err message={err} />
      </section>
      <details className="panel"><summary>System prompt</summary><pre className="mono block">{data.system_prompt || "(none)"}</pre></details>
      <div className="table-wrap">
        <table>
          <thead><tr><th>Case</th><th>Category</th><th>Prompt</th><th>Checks</th><th /></tr></thead>
          <tbody>
            {data.cases.map((c) => (
              <tr key={c.id}>
                <td>{c.name}</td><td>{c.subcategory || c.category}</td>
                <td className="clip" title={c.prompt}>{c.prompt}</td>
                <td>{c.checks.map((k) => k.type).join(", ")}</td>
                <td><button className="ghost" onClick={() => remove(c.id)} aria-label={`Delete ${c.name}`}>Delete</button></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <CaseForm suiteId={id} onAdded={reload} />
    </>
  );
}

export default function Suites({ id, go }) {
  const suites = useLoad(api.suites, []);
  const models = useLoad(api.models, []);
  const [name, setName] = useState("");
  const [sys, setSys] = useState("");
  const [err, setErr] = useState("");

  const create = async (e) => {
    e.preventDefault();
    setErr("");
    try { const s = await api.addSuite({ name, system_prompt: sys }); go(`/suites/${s.id}`); suites.reload(); setName(""); }
    catch (ex) { setErr(ex.message); }
  };

  return (
    <div className="split">
      <aside>
        <h2>Suites</h2>
        <ul className="nav-list">
          {(suites.data || []).map((s) => (
            <li key={s.id}>
              <button className={String(s.id) === String(id) ? "active" : ""} onClick={() => go(`/suites/${s.id}`)}>
                {s.name}<span>{s.case_count} cases</span>
              </button>
            </li>
          ))}
        </ul>
        <form className="form" onSubmit={create}>
          <label>New suite<input required value={name} onChange={(e) => setName(e.target.value)} /></label>
          <label>System prompt<textarea rows={3} value={sys} onChange={(e) => setSys(e.target.value)} /></label>
          <Err message={err} />
          <button type="submit" className="secondary">Create suite</button>
        </form>
      </aside>
      <section>{id ? <SuiteDetail key={id} id={id} models={models.data} go={go} /> : <p className="hint">Select a suite, or create one.</p>}</section>
    </div>
  );
}
