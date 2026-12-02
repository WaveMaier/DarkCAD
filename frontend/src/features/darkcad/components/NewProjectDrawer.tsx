import { useState } from "react";
import { createProject } from "../api/darkcadAdapter";
import { RUBRIKEN, cleanName, type RevisionRef } from "../model";
import { Drawer, useUi } from "./ui";

interface NewProjectDrawerProps {
  /** The number the project will most likely get. The core decides. */
  nextNumber: number;
  onClose: () => void;
  onCreated: (ref: RevisionRef) => void;
}

/** "Neues Projekt": Rubrik and name. A new project always begins with Rev1.0. */
export function NewProjectDrawer({ nextNumber, onClose, onCreated }: NewProjectDrawerProps) {
  const { say, fresh } = useUi();
  const [rubrik, setRubrik] = useState<string | null>(null);
  const [typed, setTyped] = useState("");
  const [refused, setRefused] = useState("");
  const name = cleanName(typed);
  const missing = !rubrik ? "Rubrik wählen" : !name ? "Projektname fehlt" : "";
  const error = refused || (rubrik || typed ? missing : "");

  const create = async () => {
    if (!rubrik || !name) return;
    try {
      const result = await createProject(rubrik, name);
      if (!result.accepted) return setRefused(result.text);
      // The core names what is new: Projects/<Rubrik>/<Nr>_<Name>.
      const number = Number(/(\d+)_[^/]*$/.exec(result.result)?.[1] ?? nextNumber);
      say(`Angelegt: ${result.result}/`);
      onCreated({ project: number, revision: 0 });
    } catch {
      setRefused("Der Befehl hat den Kern nicht erreicht.");
    }
  };

  return (
    <Drawer
      caps="Projekt"
      title="Neues Projekt"
      onClose={onClose}
      foot={
        <>
          <button className="btn quiet" onClick={onClose}>Abbrechen</button>
          <button className="btn primary" disabled={Boolean(missing) || !fresh} onClick={() => void create()}>Anlegen</button>
        </>
      }
    >
      <div className="field">
        <label id="f-rub-l">Rubrik</label>
        <div className="dc-pick" role="radiogroup" aria-labelledby="f-rub-l">
          {RUBRIKEN.map((one, index) => (
            <button
              key={one}
              role="radio"
              aria-checked={rubrik === one}
              autoFocus={index === 0}
              onClick={() => {
                setRubrik(one);
                setRefused("");
              }}
            >
              {one}
            </button>
          ))}
        </div>
      </div>
      <div className="field mtl">
        <label htmlFor="f-name">Projektname</label>
        <input
          className="input"
          id="f-name"
          autoComplete="off"
          value={typed}
          onChange={(event) => {
            setTyped(event.target.value);
            setRefused("");
          }}
          onKeyDown={(event) => {
            if (event.key === "Enter") void create();
          }}
        />
      </div>
      <div className="detail-line mtl">
        <span>Ordner</span>
        <strong className="mono">Projects/{rubrik ?? "Rubrik"}/{nextNumber}_{name || "Name"}/Rev1.0/</strong>
      </div>
      <p className="dc-err">{error}</p>
    </Drawer>
  );
}
