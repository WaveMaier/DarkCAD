import { useState } from "react";
import { loadRules } from "../api/darkcadAdapter";
import { RUBRIKEN, type RuleList as Rules, type RuleScope } from "../model";
import { useDarkcadStore } from "../store/darkcadStore";
import { RuleList } from "./RuleList";
import { useLoaded } from "./ui";

const DRAWINGS = "Zeichnungen";
const SCOPES = [...RUBRIKEN, DRAWINGS];
const scopeOf = (name: string): RuleScope => (name === DRAWINGS ? { drawings: true } : { rubrik: name });

/** The rules for all projects: one list per Rubrik, and the drawings every CAD Lock makes. */
export function RulesPage() {
  const version = useDarkcadStore((s) => s.rulesVersion);
  const [selected, setSelected] = useState<string>(RUBRIKEN[2]);
  const [asked, setAsked] = useState(0);
  // All lists at once: the side shows how many rules each one has.
  const lists = useLoaded(() => Promise.all(SCOPES.map((name) => loadRules(scopeOf(name)))), [version, asked]);
  const listOf = (name: string): Rules | undefined => lists?.[SCOPES.indexOf(name)];
  const current = listOf(selected);

  const item = (name: string) => (
    <button key={name} className={selected === name ? "selected" : ""} onClick={() => setSelected(name)}>
      {name}
      <span>{listOf(name)?.rules.length || ""}</span>
    </button>
  );
  return (
    <>
      <div className="heading"><div><h1>Regeln</h1><p>Verbindlich für Claude.</p></div></div>
      <div className="grid wideright">
        <div className="card dc-side">
          <span className="caps">Rubriken</span>
          {RUBRIKEN.map(item)}
          <span className="caps">Alle Projekte</span>
          {item(DRAWINGS)}
        </div>
        <div className="card pad">
          <div className="topline"><h2>{selected}</h2></div>
          {selected === DRAWINGS && <p className="small">Bei CAD Lock immer in Outputs des Projekts.</p>}
          {current?.free && <div className="empty">Keine Regeln – offenes Design.</div>}
          {current && !current.free && (
            <RuleList scope={scopeOf(selected)} list={current} canEdit onChanged={() => setAsked(asked + 1)} />
          )}
        </div>
      </div>
    </>
  );
}
