import { useState, type KeyboardEvent } from "react";
import { Icon } from "@/shared/ui/graphite/Icon";
import { editRule, type RuleEdit } from "../api/darkcadAdapter";
import type { RuleList as Rules, RuleScope } from "../model";
import { useUi } from "./ui";

interface RuleListProps {
  scope: RuleScope;
  list: Rules;
  canEdit: boolean;
  /** Called after an accepted change, so the list is asked for anew at once. */
  onChanged: () => void;
}

const onEnter = (action: () => void) => (event: KeyboardEvent) => {
  if (event.key === "Enter") action();
};

/** The rules of one rule file: numbered, each to change and delete, with a line to add one. */
export function RuleList({ scope, list, canEdit, onChanged }: RuleListProps) {
  const { run, fresh } = useUi();
  const [editing, setEditing] = useState<{ number: number; text: string } | null>(null);
  const [added, setAdded] = useState("");

  // Every change names the version of the list it has seen. If the list has changed since,
  // the core refuses, and the list is asked for anew.
  const change = async (edit: RuleEdit) => {
    await run(() => editRule(scope, edit, list.version), "");
    setEditing(null);
    onChanged();
  };
  const add = () => {
    const text = added.trim();
    if (!text) return;
    setAdded("");
    void change({ kind: "add", text });
  };
  const save = () => {
    const text = editing?.text.trim();
    if (editing && text) void change({ kind: "change", number: editing.number, text });
    else setEditing(null);
  };

  return (
    <>
      {list.rules.length === 0 && <div className="dc-none">Keine Regeln.</div>}
      {list.rules.map((rule, index) => {
        const number = index + 1;
        return editing?.number === number ? (
          <div className="dc-rule" key={number}>
            <span className="n">{number}</span>
            <input
              className="input"
              value={editing.text}
              autoFocus
              aria-label={`Regel ${number}`}
              onChange={(event) => setEditing({ number, text: event.target.value })}
              onKeyDown={(event) => {
                if (event.key === "Enter") save();
                if (event.key !== "Escape") return;
                // Escape gives up the change, not the drawer the rule stands in.
                event.stopPropagation();
                setEditing(null);
              }}
            />
            <button className="btn sm" onClick={save} disabled={!fresh}>Speichern</button>
            <button className="btn sm quiet" onClick={() => setEditing(null)}>Abbrechen</button>
          </div>
        ) : (
          <div className="dc-rule" key={number}>
            <span className="n">{number}</span>
            <span className="grow">{rule}</span>
            {canEdit && (
              <>
                <button className="round" onClick={() => setEditing({ number, text: rule })} aria-label={`Regel ${number} ändern`}>
                  <Icon name="edit" small />
                </button>
                <button className="round" onClick={() => void change({ kind: "delete", number })} disabled={!fresh} aria-label={`Regel ${number} löschen`}>
                  <Icon name="trash" small />
                </button>
              </>
            )}
          </div>
        );
      })}
      {canEdit && (
        <div className="dc-add">
          <input
            className="input"
            value={added}
            placeholder="Neue Regel"
            aria-label="Neue Regel"
            onChange={(event) => setAdded(event.target.value)}
            onKeyDown={onEnter(add)}
          />
          <button className="btn" onClick={add} disabled={!fresh}><Icon name="plus" small />Hinzufügen</button>
        </div>
      )}
    </>
  );
}
