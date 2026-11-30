import { useState } from "react";
import { api } from "../api.js";
import { useLoad } from "../hooks.js";
import { ErrorNote as Err } from "./Bits.jsx";

const EMPTY = { name: "", provider: "openai_compatible", model: "", base_url: "https://api.openai.com/v1", api_key_env: "LLM_API_KEY", price_in: 0, price_out: 0 };

export default function Models() {
  const { data, error, reload } = useLoad(api.models, []);
  const [form, setForm] = useState(EMPTY);
  const [err, setErr] = useState("");
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  const add = async (e) => {
    e.preventDefault(); setErr("");
    try {
      await api.addModel({ ...form, price_in: Number(form.price_in), price_out: Number(form.price_out), base_url: form.provider === "mock" ? null : form.base_url });
      setForm(EMPTY); reload();
    } catch (ex) { setErr(ex.message); }
  };
  const remove = async (id) => { try { await api.deleteModel(id); reload(); } catch (ex) { setErr(ex.message); } };

  return (
    <>
      <header className="page-head">
        <h1>Models</h1>
        <p>Any OpenAI-compatible chat endpoint works: OpenAI, Groq, Together, OpenRouter, Ollama, vLLM and others. API keys are read from a server environment variable and never stored.</p>
      </header>
      <Err message={error || err} />
      <div className="table-wrap">
        <table>
          <thead><tr><th>Name</th><th>Provider</th><th>Model</th><th className="num">$ / 1M in</th><th className="num">$ / 1M out</th><th /></tr></thead>
          <tbody>
            {(data || []).map((m) => (
              <tr key={m.id}><td>{m.name}</td><td>{m.provider}</td><td className="mono">{m.model}</td>
                <td className="num">{m.price_in}</td><td className="num">{m.price_out}</td>
                <td><button className="ghost" onClick={() => remove(m.id)} aria-label={`Delete ${m.name}`}>Delete</button></td></tr>
            ))}
          </tbody>
        </table>
      </div>
      <form className="panel form" onSubmit={add}>
        <h2>Add a model</h2>
        <label>Name<input required value={form.name} onChange={set("name")} placeholder="GPT-4o mini" /></label>
        <label>Provider
          <select value={form.provider} onChange={set("provider")}>
            <option value="openai_compatible">OpenAI-compatible API</option>
            <option value="mock">Mock (offline)</option>
          </select>
        </label>
        <label>Model ID<input required value={form.model} onChange={set("model")} placeholder={form.provider === "mock" ? "mock-reliable" : "gpt-4o-mini"} /></label>
        {form.provider !== "mock" && (
          <>
            <label>Base URL<input required value={form.base_url} onChange={set("base_url")} /></label>
            <label>API key environment variable<input value={form.api_key_env} onChange={set("api_key_env")} /></label>
          </>
        )}
        <div className="row">
          <label>USD per 1M input tokens<input type="number" min="0" step="any" value={form.price_in} onChange={set("price_in")} /></label>
          <label>USD per 1M output tokens<input type="number" min="0" step="any" value={form.price_out} onChange={set("price_out")} /></label>
        </div>
        <p className="hint">Enter current prices from your provider so cost estimates are meaningful.</p>
        <button type="submit">Add model</button>
      </form>
    </>
  );
}
