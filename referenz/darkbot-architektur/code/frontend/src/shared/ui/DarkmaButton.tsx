import type { ProjectKey } from "@/app/projectRegistry";
import "./darkma.css";

// Darkma (operator 23.11.2026, FRONTEND_PHASENPLAN §13A.6): one AI agent for every program. Its button
// "✦ AI" sits top right on every page at the same place; it opens the one Darkma window with the page's
// context (program, area, module). What Darkma may do there is decided by that context (§13A.6).

/** Where Darkma is opened from: the program, its area (id), the place in words, and a Sniper module. */
export interface DarkmaContext {
  program: ProjectKey;
  area: string;
  /** The place as the page names it, e.g. "Sniper · Training". */
  where: string;
  module?: string;
  name?: string;
  /** DarkNode (DN-D138): one module of the strategy `module`, by its block id. */
  block?: string;
  /** The Optimization tab (Sniper Training with a module). */
  tab?: "opt";
}

/** The window's address with its context (the window reads nothing else from the opener). */
export function darkmaUrl(c: DarkmaContext): string {
  const q = new URLSearchParams({ program: c.program, area: c.area, where: c.where });
  if (c.module) q.set("module", c.module);
  if (c.name) q.set("name", c.name);
  if (c.block) q.set("block", c.block);
  if (c.tab) q.set("tab", c.tab);
  return `/ai?${q.toString()}`;
}

/** Opens (or brings forward) the one named Darkma window at this context. */
export function openDarkma(c: DarkmaContext) {
  window.open(darkmaUrl(c), "darkma", "width=1300,height=900");
}

/** The "✦ AI" button at the right end of a page's top bar: the bar's round control with its label. */
export function DarkmaButton({ context, testId }: { context: DarkmaContext; testId: string }) {
  return <button type="button" className="round darkma-open" title="Darkma" aria-label="Darkma AI" onClick={() => openDarkma(context)} data-testid={testId}>✦ AI</button>;
}
