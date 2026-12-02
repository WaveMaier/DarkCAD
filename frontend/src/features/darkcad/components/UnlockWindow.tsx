import { useRef, useState, type KeyboardEvent } from "react";
import { unlockRevision } from "../api/darkcadAdapter";
import type { RevisionDetail } from "../model";
import { Window, useUi } from "./ui";

/** Unlocking needs the user and the password. Neither is kept, and neither is shown again. */
export function UnlockWindow({ detail, onClose }: { detail: RevisionDetail; onClose: () => void }) {
  const { say, fresh } = useUi();
  const [user, setUser] = useState("");
  const [password, setPassword] = useState("");
  const [refused, setRefused] = useState("");
  const passwordField = useRef<HTMLInputElement>(null);

  const unlock = async () => {
    try {
      const result = await unlockRevision(detail.ref, user, password, detail.version);
      if (result.accepted) {
        say("Entsperrt – CAD und Regeln sind wieder änderbar");
        return onClose();
      }
      setRefused(result.text);
    } catch {
      setRefused("Der Befehl hat den Kern nicht erreicht.");
    }
    setPassword("");
    passwordField.current?.focus();
  };
  const onEnter = (event: KeyboardEvent) => {
    if (event.key === "Enter") void unlock();
  };

  return (
    <Window caps="CAD Lock" title="Entsperren" small onClose={onClose}>
      <div className="dc-win-pad">
        <div className="field">
          <label htmlFor="u-user">Benutzer</label>
          <input className="input" id="u-user" autoComplete="username" autoFocus value={user} onChange={(e) => setUser(e.target.value)} onKeyDown={onEnter} />
        </div>
        <div className="field mt">
          <label htmlFor="u-pass">Passwort</label>
          <input
            className="input"
            id="u-pass"
            type="password"
            autoComplete="current-password"
            ref={passwordField}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            onKeyDown={onEnter}
          />
        </div>
        <p className="dc-err">{refused}</p>
      </div>
      <div className="dc-win-foot">
        <button className="btn quiet" onClick={onClose}>Abbrechen</button>
        <button className="btn primary" disabled={!fresh} onClick={() => void unlock()}>Entsperren</button>
      </div>
    </Window>
  );
}
