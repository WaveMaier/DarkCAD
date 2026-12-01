import { useEffect, useState, type ReactNode } from "react";
import { useLocation } from "react-router-dom";
import { ensureBscAdapter } from "../api/bscAdapter";
import { answerOf } from "../model/training";
import { queryReason, useBscQuery } from "../pages/useBscQuery";
import { useOwnerVersion } from "../pages/useOwnerVersion";
import { useAiStateRead } from "./useAiStateRead";
import { AiTab } from "./AiTab";
import { OptimizationTab } from "./OptimizationTab";
import { AI_SETTINGS_ORIGINS, creditText, optimizerHere, tabOf, type WindowTab } from "./model";
import "@/shared/ui/graphite/tokens.css";
import "./sniperAi.css";

/** The "✦ Darkma" window (operator 21.11.2026 §13A.4; one agent for every program, operator 23.11.2026
 *  §13A.6): a route of the same app outside the program pages, opened by the "✦ AI" button of every page
 *  with window.open (no iframe, no second app). The opening names its context (`program`, `area`,
 *  `where`, a Sniper `module`, `tab=opt`); everything else is the owners'. The Optimization tab is Sniper
 *  Training's, or the one another program's route hands in (`optimization`: DarkNode's Training and Builder). */
export default function DarkmaWindow({ optimization }: { optimization?: ReactNode }) {
  useEffect(() => { ensureBscAdapter(); }, []);
  const { search } = useLocation();
  const params = new URLSearchParams(search);
  const profileId = params.get("module") ?? "", moduleName = params.get("name") ?? profileId;
  const optimizer = optimization !== undefined || optimizerHere(search);
  const place = [params.get("where") ?? "", moduleName].filter(Boolean).join(" · ");
  const [tab, setTab] = useState<WindowTab>(optimization !== undefined && params.get("tab") === "opt" ? "opt" : tabOf(search));
  // The settings at their generation; the harness and the service in them also after a sign-in or service request, and
  // the settings again once their own change is decided (the next status names the new generation only later).
  // AI-K13: and when the AI service's own state moves (its owner version).
  const generation = useOwnerVersion("aiSettingsGeneration"), service = useOwnerVersion("aiServiceVersion"), stateRead = useAiStateRead(AI_SETTINGS_ORIGINS);
  const settingsQ = useBscQuery("ai-settings", { case: "aiSettings", value: {} }, generation === null ? null : `${generation}:${service ?? ""}:${stateRead}`);
  const settings = answerOf(settingsQ, "aiSettings");
  const reason = settings.ok ? "" : settings.reason ? `Unavailable: ${settings.reason}` : queryReason(settingsQ, "the AI service");
  return <div className="sniper-ai" data-testid="bsc-ai-window"><div className="win">
    <header className="whead"><b className="wtitle">✦ Darkma</b>
      <div className="wtabs" role="tablist" aria-label="Darkma">
        {(optimizer ? ["ai", "opt"] as const : ["ai"] as const).map(t => <button key={t} type="button" role="tab" id={`wt-${t}`} aria-controls={`pane-${t}`} aria-selected={tab === t} onClick={() => setTab(t)} data-testid={`bsc-ai-tab-${t}`}>{t === "ai" ? "AI" : "Optimization"}</button>)}</div>
      <span className="spacer" /><span className="credit" title="API key · monthly cap" data-testid="bsc-ai-credit">{creditText(settings.ok ? settings.value.budget : undefined)}</span>
      <button type="button" className="button quiet smallbtn" onClick={() => window.close()}>Close</button></header>
    {tab === "ai" ? <AiTab settings={settings.ok ? settings.value : undefined} settingsReason={reason} place={place} />
      : <section className="pane opt" id="pane-opt" role="tabpanel" aria-labelledby="wt-opt">{optimization ?? <OptimizationTab profileId={profileId} moduleName={moduleName} />}</section>}
  </div></div>;
}
