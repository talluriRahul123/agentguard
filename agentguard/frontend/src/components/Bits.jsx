import { pct } from "../api.js";

export function ErrorNote({ message }) {
  return message ? <p className="error" role="alert">{message}</p> : null;
}

export function Verdict({ status }) {
  const label = { passed: "Passed", failed: "Failed", error: "Error", running: "Running", done: "Done" }[status] ?? status;
  return <span className={`verdict v-${status}`}>{label}</span>;
}

export function Rate({ value }) {
  const tone = value == null ? "" : value >= 0.9 ? "good" : value >= 0.7 ? "warn" : "bad";
  return <span className={`rate ${tone}`}>{pct(value)}</span>;
}

export function Stat({ label, value, note }) {
  return (
    <div className="stat">
      <dt>{label}</dt>
      <dd>{value}</dd>
      {note && <span>{note}</span>}
    </div>
  );
}

export function Bar({ value }) {
  const tone = value >= 0.9 ? "good" : value >= 0.7 ? "warn" : "bad";
  return (
    <span className="meter" role="img" aria-label={pct(value)}>
      <i className={tone} style={{ width: `${Math.round(value * 100)}%` }} />
    </span>
  );
}

export function ModelPicker({ models, selected, onChange }) {
  const toggle = (id) => onChange(selected.includes(id) ? selected.filter((x) => x !== id) : [...selected, id]);
  if (!models?.length) return <p className="hint">No models yet. Add one on the Models page, or load the demo data from the Dashboard.</p>;
  return (
    <fieldset className="picker">
      <legend>Run on</legend>
      {models.map((m) => (
        <label key={m.id} className="check">
          <input type="checkbox" checked={selected.includes(m.id)} onChange={() => toggle(m.id)} /> {m.name}
        </label>
      ))}
    </fieldset>
  );
}
