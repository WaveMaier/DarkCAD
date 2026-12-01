import { useEffect, useState } from "react";
import { useSourceControl } from "@/core/realtime/bscControl";
import { AI_STATE_ORIGINS } from "./model";

/** The harness's and the AI service's state moves no owner version (the AI service writes it): a read of it is asked
 *  again after this window's own sign-in or service request is decided, and when the window has the focus again (the
 *  operator back from Anthropic's page). Never a timer. The returned text is part of the read's version. The settings
 *  name their own changes among `origins` as well (AI_SETTINGS_ORIGINS). */
export function useAiStateRead(origins: readonly string[] = AI_STATE_ORIGINS): string {
  const mine = useSourceControl(s => s.receipt && origins.includes(s.receipt.origin) ? `${s.receipt.id}:${s.receipt.phase}` : "");
  const [focus, setFocus] = useState(0);
  useEffect(() => {
    const on = () => setFocus(n => n + 1);
    window.addEventListener("focus", on);
    return () => window.removeEventListener("focus", on);
  }, []);
  return `${mine}:${focus}`;
}
