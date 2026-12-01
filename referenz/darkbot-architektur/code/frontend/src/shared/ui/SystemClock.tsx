import { ClockReason, ClockVerdict, useSystemClock, type ClockState } from "@/core/realtime/systemClock";
import "./system-clock.css";

// The one display of the global time measurement (operator 23.11.2026, FRONTEND_PHASENPLAN §13C): PTB − computer with
// its uncertainty, the verdict and why, the server and the age of the last measurement, as the publisher sends them.
// A missing value is UNKNOWN, never 0; an offset never without its uncertainty. Built once: the dashboard's top bar
// (compact), the Health windows and DarkNode › Settings › Time.

const UNKNOWN = "UNKNOWN";
const VERDICT: Record<ClockVerdict, { label: string; tone: "good" | "warn" | "bad" | "" }> = {
  [ClockVerdict.UNSPECIFIED]: { label: UNKNOWN, tone: "" }, [ClockVerdict.UNMEASURED]: { label: "Not measured", tone: "warn" },
  [ClockVerdict.VERIFIED]: { label: "Verified", tone: "good" }, [ClockVerdict.STALE]: { label: "Stale", tone: "warn" },
  [ClockVerdict.OFFSET_HIGH]: { label: "Offset high", tone: "bad" },
};
const REASON: Record<ClockReason, string> = {
  [ClockReason.UNSPECIFIED]: "", [ClockReason.NO_RECORD]: "No record", [ClockReason.RECORD_REFUSED]: "Record refused",
  [ClockReason.NO_MEASUREMENT]: "No measurement yet", [ClockReason.AGED]: "Measurement too old", [ClockReason.OTHER_BOOT]: "Other boot session",
  [ClockReason.SLEPT]: "Slept since", [ClockReason.STEPPED]: "Clock stepped", [ClockReason.REGRESSED]: "Clocks regressed",
  [ClockReason.NO_READINGS]: "Clocks unreadable", [ClockReason.OFFSET_HIGH]: "Above bound",
};

/** µs below 1 ms as µs, else as ms with one place; with its sign. */
function us(v: bigint): string {
  const neg = v < 0n, a = neg ? -v : v, s = neg ? "-" : "";
  return a < 1000n ? `${s}${a} µs` : `${s}${a / 1000n}.${(a % 1000n) / 100n} ms`;
}
function age(ms: bigint): string {
  return ms < 60_000n ? `${ms / 1000n} s` : ms < 3_600_000n ? `${ms / 60_000n} min` : `${ms / 3_600_000n} h`;
}
/** PTB − computer ± its uncertainty now (the measurement's own when the publisher sends no aged one); both or UNKNOWN. */
function offsetText(c: ClockState): string {
  const off = c.last?.offsetUs, unc = c.uncertaintyNowUs ?? c.last?.uncertaintyUs;
  return off !== undefined && unc !== undefined ? `${us(off)} ± ${us(unc)}` : UNKNOWN;
}
function whyText(c: ClockState): string {
  return [REASON[c.reasonCode] ?? "", c.reason].filter(Boolean).join(" · ");
}

export function SystemClock({ compact = false, testId }: { compact?: boolean; testId: string }) {
  const { state, status, reason } = useSystemClock();
  if (!state) {
    const why = status === "IDLE" || status === "SUBSCRIBING" ? "Not synchronized" : `Not available${reason ? ` · ${reason}` : ""}`;
    return compact
      ? <span className="sysclock compact" data-testid={testId}><i className="sysclock-dot" /><span className="sysclock-label">PTB</span><span data-testid={`${testId}-verdict`}>{why}</span></span>
      : <div className="sysclock full" data-testid={testId}><span>PTB clock</span><b data-testid={`${testId}-verdict`}>{why}</b></div>;
  }
  const v = VERDICT[state.verdict] ?? VERDICT[ClockVerdict.UNSPECIFIED];
  const server = state.last?.server || UNKNOWN, ago = state.ageMs !== undefined ? `${age(state.ageMs)} ago` : UNKNOWN, why = whyText(state);
  const dot = <i className={`sysclock-dot ${v.tone}`} />;
  if (compact) return <span className="sysclock compact" title={`PTB − Computer · ${server} · ${ago}${why ? ` · ${why}` : ""}`} data-testid={testId}>
    {dot}<span className="sysclock-label">PTB</span><b className="mono" data-testid={`${testId}-offset`}>{offsetText(state)}</b>
    <span data-testid={`${testId}-verdict`}>{v.label}</span></span>;
  return <div className="sysclock full" data-testid={testId}>
    <span>PTB − Computer</span><b className="mono" data-testid={`${testId}-offset`}>{offsetText(state)}</b>
    <span>Verdict</span><b>{dot}<span data-testid={`${testId}-verdict`}>{v.label}</span>{why ? ` · ${why}` : ""}</b>
    <span>Server</span><b className="mono" data-testid={`${testId}-server`}>{server}</b>
    <span>Measured</span><b data-testid={`${testId}-age`}>{ago}</b>
  </div>;
}
