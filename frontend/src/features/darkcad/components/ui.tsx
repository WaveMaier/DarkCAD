import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { TopicId, type CommandResult } from "@/core/realtime";
import { useTopicStatus } from "@/core/realtime/hooks";
import { useRealtimeStatus } from "@/core/realtime/useRealtimeStatus";
import { Icon } from "@/shared/ui/graphite/Icon";
import { useDarkcadStore } from "../store/darkcadStore";

// What every page of the feature shares: the message at the top, whether commands may be sent,
// and the shells of drawer and window.

interface Ui {
  /** Shows a short message that fades by itself. */
  say: (text: string) => void;
  /** A fresh state of the core is there, and it reaches its storage. Without that no command
   *  and no query is sent (plan 5.6). */
  fresh: boolean;
  /**
   * Runs a command and tells its outcome: a refusal always, in the words of the core. What is
   * told after it was accepted is `done`; without it the text of the core, with "" nothing,
   * where the page itself shows what has changed.
   */
  run: (command: () => Promise<CommandResult>, done?: string) => Promise<boolean>;
}

const UiContext = createContext<Ui | null>(null);
const UNREACHED = "Der Befehl hat den Kern nicht erreicht.";

export function useUi(): Ui {
  const ui = useContext(UiContext);
  if (ui === null) throw new Error("useUi outside of UiProvider");
  return ui;
}

export function UiProvider({ children }: { children: ReactNode }) {
  const [message, setMessage] = useState<{ text: string; shown: number } | null>(null);
  // Every hook is called on every render, whatever the others say.
  const connection = useRealtimeStatus();
  const status = useTopicStatus(TopicId.DARKCAD_STATUS);
  const storage = useDarkcadStore((s) => s.storageState);
  const fresh = connection === "OPEN" && status === "LIVE" && storage === "OK";
  const say = (text: string) => setMessage((before) => ({ text, shown: (before?.shown ?? 0) + 1 }));
  const run: Ui["run"] = async (command, done) => {
    try {
      const result = await command();
      const text = result.accepted ? (done ?? result.text) : result.text;
      if (text) say(text);
      return result.accepted;
    } catch {
      say(UNREACHED);
      return false;
    }
  };
  return (
    <UiContext.Provider value={{ say, fresh, run }}>
      {children}
      <div id="toast" aria-live="polite">
        {message && (
          <div className="dc-toast" key={message.shown} onAnimationEnd={() => setMessage(null)}>
            {message.text}
          </div>
        )}
      </div>
    </UiContext.Provider>
  );
}

/**
 * What a query has answered; null until the first answer. It is asked anew whenever `when`
 * changes, and only while a fresh state of the core is there: what was answered before stays.
 */
export function useLoaded<T>(load: () => Promise<T>, when: readonly unknown[]): T | null {
  const [loaded, setLoaded] = useState<T | null>(null);
  const { say, fresh } = useUi();
  useEffect(() => {
    if (!fresh) return;
    let current = true;
    load().then(
      (answer) => {
        if (current) setLoaded(answer);
      },
      (refused: unknown) => {
        if (current) say(refused instanceof Error ? refused.message : String(refused));
      },
    );
    return () => {
      current = false;
    };
  }, [fresh, ...when]);
  return loaded;
}

// What closes each overlay that is open, the one opened last at the end.
const overlays: Array<() => void> = [];

function closeTopmost(event: KeyboardEvent) {
  if (event.key === "Escape") overlays.at(-1)?.();
}

/** Escape closes the overlay that was opened last: a window before the drawer below it. */
function useEscape(onClose: () => void) {
  const latest = useRef(onClose);
  latest.current = onClose;
  useEffect(() => {
    const close = () => latest.current();
    overlays.push(close);
    // Not capturing: a field that handles Escape itself, a rule being changed, comes first.
    if (overlays.length === 1) window.addEventListener("keydown", closeTopmost);
    return () => {
      overlays.splice(overlays.indexOf(close), 1);
      if (overlays.length === 0) window.removeEventListener("keydown", closeTopmost);
    };
  }, []);
}

const CloseButton = ({ onClose }: { onClose: () => void }) => (
  <button className="round" onClick={onClose} aria-label="Schließen">
    <Icon name="x" small />
  </button>
);

interface DrawerProps {
  caps: string;
  title: string;
  /** Stands beside the caps line, a badge for example. */
  extra?: ReactNode;
  foot?: ReactNode;
  onClose: () => void;
  children: ReactNode;
}

/** The drawer of the template: slides in from the right, over the page. */
export function Drawer({ caps, title, extra, foot, onClose, children }: DrawerProps) {
  useEscape(onClose);
  return (
    <div className="drawer-area">
      <button className="backdrop" onClick={onClose} aria-label="Schließen" />
      <aside className="drawer" role="dialog" aria-modal="true" aria-labelledby="dh">
        <div className="drawer-head">
          <div>
            <div className="dc-capsrow"><span className="caps">{caps}</span>{extra}</div>
            <h2 id="dh">{title}</h2>
          </div>
          <CloseButton onClose={onClose} />
        </div>
        <div className="drawer-content">{children}</div>
        {foot && <div className="drawer-foot">{foot}</div>}
      </aside>
    </div>
  );
}

interface WindowProps {
  caps: string;
  title: string;
  small?: boolean;
  onClose: () => void;
  children: ReactNode;
}

/** The window of the template: preview, login, confirmation. It lies over a drawer. */
export function Window({ caps, title, small = false, onClose, children }: WindowProps) {
  useEscape(onClose);
  return (
    <div className="dc-win-area">
      <button className="backdrop" onClick={onClose} aria-label="Schließen" />
      <div className={small ? "dc-win small" : "dc-win"} role="dialog" aria-modal="true" aria-labelledby="wh">
        <div className="dc-win-head">
          <div><span className="caps">{caps}</span><h2 id="wh">{title}</h2></div>
          <CloseButton onClose={onClose} />
        </div>
        {children}
      </div>
    </div>
  );
}
