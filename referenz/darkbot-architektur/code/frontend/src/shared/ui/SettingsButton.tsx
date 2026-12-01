import { Icon } from "./graphite/V8";

// The top bar's round Settings control, one component for every program's pages (operator 23.11.2026:
// an element used in several places is one component). DarkNode uses it now; Sniper and Project 0 switch
// to it on the operator's word.

/** "⚙" at the right end of a page's top bar, opening that program's Settings. */
export function SettingsButton({ onOpen, testId }: { onOpen: () => void; testId: string }) {
  return <button type="button" className="round" title="Settings" aria-label="Settings" onClick={onOpen} data-testid={testId}><Icon name="settings" size="s" /></button>;
}
