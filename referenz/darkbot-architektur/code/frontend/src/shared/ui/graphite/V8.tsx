import { useEffect, useRef, type ReactNode } from "react";
import type React from "react";

// The unified DarkBot design's building blocks (FRONTEND_PHASENPLAN "Verbindliches einheitliches
// DarkBot-Design", 20.11.2026) after the approved BSC V8 reference: its icon sprite, badges,
// headings, detail lines and drawers with the reference's own class names (styled in v8.css under
// .v8-app). No values here; every caller passes its native owner's or an explicit "—".

const SYMBOLS = {
  home: <><path d="m3 10 9-7 9 7v10H3z" /><path d="M9 20v-7h6v7" /></>,
  training: <><path d="M4 4h16v16H4zM4 11h16M11 4v16" /><path d="m14 15 2 2 4-4" /></>,
  live: <path d="M3 12h4l3-7 4 14 3-7h4" />,
  wallet: <><rect x="3" y="5" width="18" height="15" rx="2.5" /><path d="M3 9h18M16 14h2" /></>,
  chevron: <path d="m9 5 7 7-7 7" />,
  x: <path d="M5 5 19 19M19 5 5 19" />,
  download: <path d="M12 3v12m-5-5 5 5 5-5M4 17v4h16v-4" />,
  settings: <><path d="M4 7h16M4 17h16" /><circle cx="9" cy="7" r="3" className="v8-icon-knob" /><circle cx="16" cy="17" r="3" className="v8-icon-knob" /></>,
  scan: <><circle cx="11" cy="11" r="7" /><path d="m20 20-3.5-3.5M11 8v6M8 11h6" /></>,
} satisfies Record<string, ReactNode>;
export type IconName = keyof typeof SYMBOLS;

/** The reference's sprite, once per page (its <symbol> ids). */
export function IconSprite() {
  return <svg xmlns="http://www.w3.org/2000/svg" style={{ display: "none" }} aria-hidden="true"><defs>
    {Object.entries(SYMBOLS).map(([id, body]) => <symbol key={id} id={`i-${id}`} viewBox="0 0 24 24">{body}</symbol>)}
  </defs></svg>;
}
export function Icon({ name, size }: { name: IconName; size?: "s" | "l" }) {
  return <svg className={`icon${size ? ` ${size}` : ""}`} aria-hidden="true"><use href={`#i-${name}`} /></svg>;
}

export type BadgeTone = "" | "good" | "bad" | "warn" | "blue";
export function Badge({ label, tone = "", testId }: { label: ReactNode; tone?: BadgeTone; testId?: string }) {
  return <span className={`badge${tone ? ` ${tone}` : ""}`} data-testid={testId}>{label}</span>;
}

export function TopHeading({ title, actions }: { title: string; actions?: ReactNode }) {
  return <div className="heading"><div><h1>{title}</h1></div>{actions ? <div className="actions">{actions}</div> : null}</div>;
}
export function DetailLine({ label, value, testId }: { label: ReactNode; value: ReactNode; testId?: string }) {
  return <div className="detail-line" data-testid={testId}><span className="muted">{label}</span><strong>{value}</strong></div>;
}
/** One figure of a system strip: its value or the caller's "—", with its unit. */
export function SystemMetric({ label, value, unit, testId }: { label: string; value: ReactNode; unit?: string; testId?: string }) {
  return <div className="system-metric" data-testid={testId}><span className="name">{label}</span><strong className="mono">{value} <span className="unit">{unit ?? ""}</span></strong></div>;
}

/** The open layers, innermost last: only the top one answers Escape and keeps Tab (a drawer opened
 *  from a drawer closes alone). */
const LAYERS: object[] = [];
/** A modal layer's keyboard: focus to `first` once on open and back on close, Escape closes (not
 *  while a confirmation dialog above it takes the key), Tab stays inside. Runs once per opening. */
export function useModalKeys(first: React.RefObject<HTMLElement | null>, layer: React.RefObject<HTMLElement | null>, onClose: () => void) {
  const close = useRef(onClose);
  close.current = onClose;
  useEffect(() => {
    const before = document.activeElement as HTMLElement | null;
    const self = {};
    LAYERS.push(self);
    first.current?.focus();
    const key = (e: KeyboardEvent) => {
      if (LAYERS[LAYERS.length - 1] !== self) return;
      if (e.key === "Escape") {
        if (e.defaultPrevented || document.querySelector("[role=alertdialog]")) return;
        close.current();
      } else if (e.key === "Tab" && layer.current) {
        const items = [...layer.current.querySelectorAll<HTMLElement>("button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex='-1'])")];
        const a = items[0], z = items[items.length - 1];
        if (!a || !z) return;
        if (e.shiftKey && document.activeElement === a) { e.preventDefault(); z.focus(); }
        else if (!e.shiftKey && document.activeElement === z) { e.preventDefault(); a.focus(); }
      }
    };
    document.addEventListener("keydown", key);
    return () => { document.removeEventListener("keydown", key); LAYERS.splice(LAYERS.indexOf(self), 1); before?.focus?.(); };
  }, [first, layer]);
}

/** A side drawer of the reference: backdrop, header with kicker and title, content, footer.
 *  Escape and the backdrop close it; focus moves to its close button and returns on close. */
export function Drawer({ title, kicker, wide, footer, onClose, children, testId }: { title: string; kicker: string; wide?: boolean; footer?: ReactNode; onClose: () => void; children: ReactNode; testId?: string }) {
  const close = useRef<HTMLButtonElement>(null);
  const layer = useRef<HTMLElement>(null);
  useModalKeys(close, layer, onClose);
  return <div className="drawer-area" data-testid={testId}>
    {/* The backdrop closes on a click; the X and Escape are the controls (one "Close" per layer). */}
    <div className="backdrop" aria-hidden="true" onClick={onClose} />
    <section ref={layer} className={`drawer${wide ? " wide" : ""}`} role="dialog" aria-modal="true" aria-label={title}>
      <header className="drawer-head"><div><span className="caps">{kicker}</span><h2>{title}</h2></div>
        <button ref={close} type="button" className="round" aria-label="Close" onClick={onClose}><Icon name="x" size="s" /></button></header>
      <div className="drawer-content">{children}</div>
      {footer ? <footer className="drawer-foot">{footer}</footer> : null}
    </section>
  </div>;
}

export type HealthSeverity = "ok" | "warn" | "critical";
/** The small Health pill top right, opening the separate Health window. */
export function HealthPill({ caption, value, severity, onOpen, testId }: { caption: string; value: string; severity: HealthSeverity; onOpen: () => void; testId: string }) {
  return <button type="button" className={`health-pill ${severity}`} title="View system health" data-testid={testId} onClick={onOpen}>
    <i className="status-lamp" /><span className="health-caption">{caption}</span><strong>{value}</strong><Icon name="chevron" size="s" />
  </button>;
}

/** The Health window: every value at once, no submenus; its body is the caller's. */
export function HealthWindow({ kicker, badge, onClose, testId, children }: { kicker: string; badge: { label: string; tone: BadgeTone }; onClose: () => void; testId: string; children: ReactNode }) {
  const close = useRef<HTMLButtonElement>(null);
  const layer = useRef<HTMLElement>(null);
  useModalKeys(close, layer, onClose);
  return <div className="drawer-area health-overlay" data-testid={testId}>
    {/* The backdrop closes on a click; the X and Escape are the controls (one "Close" per layer). */}
    <div className="backdrop" aria-hidden="true" onClick={onClose} />
    <section ref={layer} className="health-window" role="dialog" aria-modal="true" aria-labelledby="health-window-title">
      <header className="health-window-head"><div><div className="caps">{kicker}</div><h2 id="health-window-title">Health</h2></div>
        <div className="health-window-actions"><Badge label={badge.label} tone={badge.tone} />
          <button ref={close} type="button" className="round" aria-label="Close health window" onClick={onClose}><Icon name="x" size="s" /></button></div>
      </header>
      <div className="health-window-body">{children}</div>
      <footer className="health-window-foot"><span /><button type="button" className="btn quiet sm" onClick={onClose}>Close</button></footer>
    </section>
  </div>;
}
