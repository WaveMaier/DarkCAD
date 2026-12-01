import { useState } from "react";
import "./secret-field.css";

// A secret's input (operator 23.11.2026, DN-D38; the same input as Project 0's key setup): hidden unless
// "Show", never autocompleted or spell-checked. The caller holds the value only until its one command and
// empties it then; it never goes into a store, a receipt or browser storage.

/** One hidden input with its label and a Show/Hide toggle. */
export function SecretField({ id, label, value, onChange, disabled = false, title }: {
  id: string; label: string; value: string; onChange: (v: string) => void; disabled?: boolean; title?: string;
}) {
  const [shown, setShown] = useState(false);
  return <div className="field secret-field">
    <label htmlFor={id}>{label}</label>
    <span className="secret-row">
      <input id={id} className="input" type={shown ? "text" : "password"} autoComplete="off" spellCheck={false} value={value}
        onChange={e => onChange(e.target.value)} disabled={disabled} title={title} data-testid={id} />
      <button type="button" className="btn sm quiet" disabled={disabled} title={title} aria-pressed={shown} onClick={() => setShown(!shown)} data-testid={`${id}-show`}>{shown ? "Hide" : "Show"}</button>
    </span>
  </div>;
}
