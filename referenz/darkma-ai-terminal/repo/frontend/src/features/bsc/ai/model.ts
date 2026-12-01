// Sniper AI window (operator 21.11.2026, sniper_ai_optimizer_v3.md, reference
// bsc_sniper_ai_optimizer_v3_approved_20261121.html): what the window shows of the owners' answers.
// Every value is the owner's; a value it does not send is "—"; the browser computes no result.
import {
  AiApprovalDecider, AiApprovalState, AiEffort, AiEndpointStatus, AiHarnessAuth, AiKeyStatus, AiPermission, AiProvider, AiServiceStatus, AiSessionStatus, AiThinkingDisplay, OptimizerItemStatus, OptimizerMethod, OptimizerPart, OptimizerScenario, OptimizerSource,
  TrainingRunMode, type OptimizerRecipe, type AiBudget, type AiKeySlot, type AiKeyState, type AiLimits, type AiSessionSettings, type AiModelSpec, type OptimizerItemSpec, OptimizerTimeBasis,
} from "../api/bscV8Adapter";
import { venueName } from "../model/health";
import { timeText } from "../model/training";

export const DASH = "—";
/** The window's tabs; which is open is the only state it keeps (with menus, groups and search). */
export type WindowTab = "ai" | "opt";
/** Whether the Optimization tab belongs to this context: Sniper Training alone (§13A.6). */
export const optimizerHere = (search: string): boolean => { const q = new URLSearchParams(search); return q.get("program") === "bsc" && q.get("area") === "training"; };
export const tabOf = (search: string): WindowTab => optimizerHere(search) && new URLSearchParams(search).get("tab") === "opt" ? "opt" : "ai";

/** P6-O03 (finding 3): the time basis a candidate was judged on; the owner ranks only within one basis, so the
 *  candidate list shows where each group starts. */
export const TIME_BASIS_LABEL: Partial<Record<OptimizerTimeBasis, string>> = {
  [OptimizerTimeBasis.RECORDED]: "Recorded send times", [OptimizerTimeBasis.OWN]: "REPLAY's own 0 ms",
  [OptimizerTimeBasis.MIXED]: "Mixed time basis", [OptimizerTimeBasis.NONE]: "No BUY", [OptimizerTimeBasis.SCENARIO]: "T0 scenario (chain import)",
};

/** The run modes of the reference, by the owner's TrainingRunMode. */
export const RUN_ON: readonly { mode: TrainingRunMode; label: string; cls: string }[] = [
  { mode: TrainingRunMode.REPLAY, label: "REPLAY", cls: "replay" },
  { mode: TrainingRunMode.PAPER, label: "LIVE PAPER", cls: "paper" },
  { mode: TrainingRunMode.MICRO_LIVE, label: "MICRO LIVE", cls: "micro" },
];
export const SOURCE_LABEL: Partial<Record<OptimizerSource, string>> = {
  [OptimizerSource.MODULE]: "Module", [OptimizerSource.RUN_REPLAY]: "REPLAY", [OptimizerSource.RUN_PAPER]: "LIVE PAPER",
  [OptimizerSource.RUN_MICRO_LIVE]: "MICRO LIVE", [OptimizerSource.SCENARIO]: "Scenario",
};
export const SOURCE_CLS: Partial<Record<OptimizerSource, string>> = {
  [OptimizerSource.MODULE]: "module", [OptimizerSource.RUN_REPLAY]: "replay", [OptimizerSource.RUN_PAPER]: "paper", [OptimizerSource.RUN_MICRO_LIVE]: "micro",
};
export const METHOD_LABEL: Partial<Record<OptimizerMethod, string>> = {
  [OptimizerMethod.AUTO]: "Auto", [OptimizerMethod.GRID]: "Grid", [OptimizerMethod.RANDOM]: "Random", [OptimizerMethod.TPE]: "TPE",
  [OptimizerMethod.CMA_ES]: "CMA-ES", [OptimizerMethod.DIFFERENTIAL_EVOLUTION]: "Differential evolution", [OptimizerMethod.GENETIC]: "Genetic",
  [OptimizerMethod.PARTICLE_SWARM]: "Particle swarm", [OptimizerMethod.NEURAL]: "Neural", [OptimizerMethod.RECIPE]: "Recipe",
};
export const SCENARIO_LABEL: Partial<Record<OptimizerScenario, string>> = {
  [OptimizerScenario.PLACE_FIRST]: "Place 1 · first buyer", [OptimizerScenario.CONTESTED_NO_FILL]: "Contested · no fill", [OptimizerScenario.CONTESTED_BEHIND]: "Contested · behind",
};
export const EFFORT_LABEL: Partial<Record<AiEffort, string>> = {
  [AiEffort.LOW]: "low", [AiEffort.MEDIUM]: "medium", [AiEffort.HIGH]: "high", [AiEffort.XHIGH]: "xhigh", [AiEffort.MAX]: "max",
};
export const PERMISSION_LABEL: Partial<Record<AiPermission, string>> = {
  [AiPermission.READ_ONLY]: "Read only", [AiPermission.ASK_BEFORE_WRITES]: "Ask before writes", [AiPermission.AUTO_WITHIN_LIMITS]: "Auto within limits",
};
export const SESSION_DOT: Partial<Record<AiSessionStatus, { cls: string; title: string }>> = {
  [AiSessionStatus.WORKING]: { cls: "work", title: "working" }, [AiSessionStatus.WAITING_FOR_OPERATOR]: { cls: "wait", title: "waiting for you" },
  [AiSessionStatus.IDLE]: { cls: "", title: "idle" }, [AiSessionStatus.FAILED]: { cls: "fail", title: "failed" },
};

/** A filter's parts share the feature's label; the part tells them apart. */
const PART_SUFFIX: Partial<Record<OptimizerPart, string>> = { [OptimizerPart.MIN]: " · min", [OptimizerPart.MAX]: " · max", [OptimizerPart.ENABLED]: " · on/off" };
/** An item's name: the owner's label with its part; the key when the catalog lacks it. */
export const itemLabel = (item: OptimizerItemSpec | undefined, key: string): string => item ? `${item.label || item.key}${PART_SUFFIX[item.part] ?? ""}` : key;

/** The markets where the owner reports an item without effect ("" none): "No effect on OpenFour". */
export const noEffectText = (item: OptimizerItemSpec | undefined): string =>
  item?.noEffectVenues.length ? `No effect on ${item.noEffectVenues.map(venueName).join(", ")}` : "";

/** Whether the owner's catalog lets an item be selected for a target mode. */
export function selectable(item: OptimizerItemSpec, mode: TrainingRunMode | undefined): boolean {
  return item.status === OptimizerItemStatus.OPTIMIZABLE && mode !== undefined && item.selectableModes.includes(mode);
}

/** "$used / $cap" of the owner's cost account; "—" for a part it does not know. With `subscription` (the status line,
 *  AI-K04) the owner's part of the runs on the operator's Claude subscription follows: "(subscription $1.20, not billed)". */
export function creditText(b: AiBudget | undefined, subscription = false): string {
  if (!b) return DASH;
  const used = `${b.usedUsd !== undefined ? `$${b.usedUsd}` : DASH} / ${b.capUsd !== undefined ? `$${b.capUsd}` : DASH}`;
  return subscription && b.subscriptionUsd !== undefined ? `${used} (subscription $${b.subscriptionUsd}, not billed)` : used;
}

/** The status line under the terminal: model · effort · thinking · ultracode · permission · $used / $cap · the
 *  place Darkma was opened at (§13A.6, e.g. "Sniper · Training · Flap fast"). */
export function statusLine(s: AiSessionSettings | undefined, models: readonly AiModelSpec[], b: AiBudget | undefined, place: string): string {
  if (!s) return `${DASH} · ${place || DASH}`;
  const local = s.provider === AiProvider.OLLAMA;
  const model = models.find(m => m.modelId === s.modelId)?.modelId ?? (s.modelId || DASH);
  const thinking = local ? (s.thinking === undefined ? "n/a" : s.thinking ? "on" : "off") : s.thinkingDisplay === AiThinkingDisplay.OFF ? "off" : "summary";
  return [local ? `ollama ${model}` : model, ...(local ? [] : [EFFORT_LABEL[s.effort] ?? DASH]), `thinking ${thinking}`,
    `ultracode ${local ? "n/a" : s.ultracode ? "on" : "off"}`, (PERMISSION_LABEL[s.permission] ?? DASH).toLowerCase(),
    local ? "$0 · local" : creditText(b, true), place || DASH].join(" · ");
}

/** Age of a Unix ms reading on the display clock: "now", "5m", "3h", "2d". */
export function ageText(unixMs: bigint, nowMs: number): string {
  const s = Math.max(0, Math.floor((nowMs - Number(unixMs)) / 1000));
  return s < 60 ? "now" : s < 3600 ? `${Math.floor(s / 60)}m` : s < 86_400 ? `${Math.floor(s / 3600)}h` : `${Math.floor(s / 86_400)}d`;
}

// ------------------------------------------------------------ harness (AI-K04) and attachments (MD v3.2 §7.9)
/** AI-K04: the harness's states as the owner names them (AiHarnessState.state). */
const HARNESS_LABEL: ReadonlyMap<string, string> = new Map([
  ["SIGNED_IN", "Signed in"], ["LOGIN_EXPIRES", "Login expires"], ["NOT_SIGNED_IN", "Not signed in"], ["NOT_SUBSCRIPTION", "Not a subscription login"],
  ["NOT_INSTALLED", "Not installed"], ["SERVICE_NOT_RUNNING", "AI service not running"], ["CHECKING", "Checking"], ["UNKNOWN", "Unknown"],
]);
/** A harness state's label; a state this window does not know stays the owner's word, an empty one "—". */
export const harnessStateText = (state: string): string => HARNESS_LABEL.get(state) ?? (state || DASH);
// ------------------------------------------------------------ sign-in and the AI service from the app (operator 01.12.2026)
/** The origins of the requests that move the harness's or the AI service's state (no owner version covers it): the
 *  terminal's /login and /logout, the settings' Sign in, the service's Start and Stop. */
export const AI_LOGIN = "bsc-ai-login";
export const AI_SETTINGS_LOGIN = "bsc-ai-settings-login";
export const AI_SERVICE = "bsc-ai-service";
export const AI_STATE_ORIGINS: readonly string[] = [AI_LOGIN, AI_SETTINGS_LOGIN, AI_SERVICE];
/** The settings' own changes (the AI settings layer): their read is asked again once one is decided, not only when the
 *  monitoring stream's next status names the new generation (BSC_v2's finding 01.12.2026, AI-K10). */
export const AI_SETTINGS = "bsc-ai-settings";
export const AI_SETTINGS_ORIGINS: readonly string[] = [...AI_STATE_ORIGINS, AI_SETTINGS];
/** `/login` and `/logout` typed in the terminal are the sign-in commands (the official binary's own sign-in at
 *  Anthropic's page), never a prompt. */
export function slashAction(text: string): "bsc.ai.login" | "bsc.ai.logout" | undefined {
  const t = text.trim();
  return t === "/login" ? "bsc.ai.login" : t === "/logout" ? "bsc.ai.logout" : undefined;
}
/** The note under a decided sign-in (the controller's receipt names `sign_in=started` or `sign_in=waiting`); "" without. */
export function signInNote(phase: string, detail: string): string {
  const m = phase === "COMPLETED" ? /\bsign_in=(started|waiting)\b/.exec(detail) : null;
  return !m ? "" : m[1] === "started" ? "Browser opened: authorize in Anthropic's page" : "A sign-in waits: authorize in Anthropic's page";
}
/** AI-K10: what the harness runs on, in the owner's order (the operator's choice; nothing billed by default), with its
 *  line under the choice (AI-K13, the operator's draft of 01.12.2026). */
export const HARNESS_AUTH: readonly (readonly [AiHarnessAuth, string, string])[] = [
  [AiHarnessAuth.SUBSCRIPTION_ONLY, "Subscription only", "API keys are never used"],
  [AiHarnessAuth.SUBSCRIPTION_THEN_API, "Subscription, then API", "When the subscription is used up, runs continue on the API keys (billed)"],
  [AiHarnessAuth.API_ONLY, "API keys only", "Every run goes over the API keys and is billed"],
];
/** AI-K13: one key's row as the owner holds it, its dot and its state: switched off, used up since when (with the owner's
 *  reason), not usable (its status and detail), in use, or ready. */
export function keyRowState(k: Pick<AiKeySlot, "state" | "exhaustedUnixMs" | "exhaustedReason" | "inUse"> & { enabled?: boolean }): readonly ["off" | "warn" | "fail" | "ok", string] {
  const status = k.state?.status ?? AiKeyStatus.UNSPECIFIED;
  if (k.enabled === false) return ["off", "Off"];
  if (k.exhaustedUnixMs !== undefined) return ["warn", `Used up since ${timeText(k.exhaustedUnixMs)} UTC${k.exhaustedReason ? ` · ${k.exhaustedReason}` : ""}`];
  if (status !== AiKeyStatus.SET) return ["fail", `${KEY_LABEL[status] ?? DASH}${k.state?.detail ? ` · ${k.state.detail}` : ""}`];
  return k.inUse ? ["ok", "In use"] : ["ok", "Ready"];
}
/** AI-K13 (the operator 01.12.2026: "when I authorize, the AI is connected and runnable"): Claude Code's line in the
 *  settings from the harness's state — its dot, its word and the one action it offers: Connected with Log out, Sign in
 *  while it is not signed in (or its state is not known because the AI service is not running), none otherwise. */
export function connectionOf(state: string | undefined): readonly ["g" | "a" | "r" | "", string, "logout" | "login" | ""] {
  switch (state) {
    case "SIGNED_IN": return ["g", "Connected", "logout"];
    case "LOGIN_EXPIRES": return ["a", "Login expires", "login"];
    case "NOT_SIGNED_IN": case "SERVICE_NOT_RUNNING": return ["", "Not connected", "login"];
    case "NOT_SUBSCRIPTION": return ["r", "Not a subscription login", "login"];
    case "NOT_INSTALLED": return ["r", "Not installed", ""];
    case undefined: return ["", DASH, ""];
    default: return ["a", harnessStateText(state), ""];
  }
}
/** A key row's dot (keyRowState) in the settings' dots. */
export const DOT_TONE: Record<"off" | "warn" | "fail" | "ok", "" | "a" | "r" | "g"> = { off: "", warn: "a", fail: "r", ok: "g" };
/** AI-K13: a key's last test by the AI service (whether Anthropic takes it): accepted, or its detail, and when. */
export function keyTestText(k: AiKeyState | undefined): string {
  if (k?.testedUnixMs === undefined) return "Not tested";
  return `${k.testOk ? "✓ accepted" : `✗ ${k.detail || "failed"}`} ${timeText(k.testedUnixMs)} UTC`;
}
/** AI-K13: the share of the monthly cap used (0..100), or undefined without both of the owner's amounts. */
export function capShare(b: AiBudget | undefined): number | undefined {
  const used = Number(b?.usedUsd), cap = Number(b?.capUsd);
  return b?.usedUsd === undefined || b.capUsd === undefined || !Number.isFinite(used) || !(cap > 0) ? undefined : Math.min(100, used / cap * 100);
}
/** The session a prompt written without one opened (operator 01.12.2026: "the first words as the session's name"): the
 *  applied receipt's resource; none for any other line. */
export function createdSession(detail: string): string | undefined {
  if (!/(^|\s)outcome=APPLIED(\s|$)/.test(detail)) return undefined;
  const id = /(?:^|\s)resource=(\S+)/.exec(detail)?.[1];
  return id && id !== "-" ? id : undefined;
}
/** The terminal's note while the harness names SERVICE_NOT_RUNNING. */
export const SERVICE_NOT_RUNNING_NOTE = "Not connected: Sign in in the settings or type /login";
/** A provider's test is a read at the provider the AI service runs as its own job (AI-K02, not yet). */
export const NO_TEST = "Not available: the AI service runs the test (AI-K02)";
export const KEY_LABEL: Partial<Record<AiKeyStatus, string>> = {
  [AiKeyStatus.NOT_SET]: "Not set", [AiKeyStatus.SET]: "Set", [AiKeyStatus.INVALID]: "Invalid", [AiKeyStatus.UNREADABLE]: "Unreadable",
};
export const ENDPOINT_LABEL: Partial<Record<AiEndpointStatus, string>> = {
  [AiEndpointStatus.UNKNOWN]: "Unknown", [AiEndpointStatus.CONNECTED]: "Connected", [AiEndpointStatus.UNREACHABLE]: "Unreachable", [AiEndpointStatus.NO_MODELS]: "No models",
};
export const APPROVAL_LABEL: Partial<Record<AiApprovalState, string>> = {
  [AiApprovalState.PENDING]: "Open", [AiApprovalState.APPROVED]: "Approved", [AiApprovalState.DENIED]: "Denied", [AiApprovalState.EXPIRED]: "Expired",
};
export const DECIDER_LABEL: Partial<Record<AiApprovalDecider, string>> = {
  [AiApprovalDecider.OPERATOR]: "by you", [AiApprovalDecider.AUTO_WITHIN_LIMITS]: "automatically within limits",
};
/** AI-K02: the AI service's process states. */
export const SERVICE_LABEL: Partial<Record<AiServiceStatus, string>> = {
  [AiServiceStatus.RUNNING]: "Running", [AiServiceStatus.STOPPED]: "Stopped", [AiServiceStatus.STALE]: "No heartbeat",
};
/** AI-O07: a recipe's steps as the owner holds them, "Grid 200 evals → TPE 50.0 %" (each budget its own). */
export function recipeSteps(r: OptimizerRecipe): string {
  return r.steps.map(x => `${METHOD_LABEL[x.method] ?? DASH} ${x.budget.case === "evaluations" ? `${x.budget.value.toString()} evals`
    : x.budget.case === "sharePpm" ? `${(x.budget.value / 10_000).toFixed(1)} %` : DASH}`).join(" → ") || DASH;
}
/** AI-K08: a commit the memory builds from, 7–64 lower-case hex (the owner's rule). */
export const commitOk = (c: string) => /^[0-9a-f]{7,64}$/.test(c);
/** The monthly cap as the owner takes it: dollars, at most 2 places. */
export const usdOk = (t: string) => /^(0|[1-9][0-9]{0,8})(\.[0-9]{1,2})?$/.test(t);

/** A byte count for a chip: B, KB, MB (1024). */
export function sizeText(bytes: bigint | number): string {
  const n = Number(bytes);
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(n < 10 * 1024 ? 1 : 0)} KB`;
  return `${(n / (1024 * 1024)).toFixed(1)} MB`;
}

/** What an upload offers: a file as the browser names it. */
export interface Offered { name: string; type: string; size: number }

/** Why the owner's bounds refuse a file before any upload ("" none: the native check still decides).
 *  Every bound is the owner's (AiLimits, AiModelSpec.image_input); an absent one is not checked here. */
export function attachRefusal(f: Offered, limits: AiLimits | undefined, model: AiModelSpec | undefined, pending: number, images: number): string {
  const image = f.type.startsWith("image/");
  if (limits?.attachmentMediaTypes.length && !limits.attachmentMediaTypes.includes(f.type)) return `${f.type || "Unknown type"} is not admitted`;
  if (image && model?.imageInput !== true) return model?.imageInput === false ? `${model.displayName || model.modelId} reads no images` : "Image input not reported for this model";
  if (limits?.attachmentMaxBytes !== undefined && BigInt(f.size) > limits.attachmentMaxBytes) return `Larger than ${sizeText(limits.attachmentMaxBytes)}`;
  if (limits?.attachmentsPerPromptMax !== undefined && pending >= limits.attachmentsPerPromptMax) return `At most ${limits.attachmentsPerPromptMax} attachments per prompt`;
  if (image && limits?.imagesPerSessionMax !== undefined && images >= limits.imagesPerSessionMax) return `At most ${limits.imagesPerSessionMax} images per session`;
  return "";
}

/** Why a prompt's text is refused ("" none): above the owner's prompt bound it goes as a text file. */
export function promptRefusal(text: string, limits: AiLimits | undefined): string {
  const max = limits?.promptMaxBytes;
  return max !== undefined && new TextEncoder().encode(text).length > max ? `Text above ${sizeText(max)} · attach it as a text file` : "";
}
