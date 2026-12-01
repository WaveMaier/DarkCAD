import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { aiCommand, useSourceControl, type AiAction } from "@/core/realtime/bscControl";
import { SecretField } from "@/shared/ui/SecretField";
import { AiApprovalState, AiHarnessAuth, AiKeyStatus, AiProvider, aiKeySetParams, aiParams, type AiApproval, type AiKeySlot, type AiSettings } from "../api/bscV8Adapter";
import { answerOf, timeText } from "../model/training";
import { OriginReceipt } from "../pages/OriginReceipt";
import { queryReason, useBscQuery } from "../pages/useBscQuery";
import { useOwnerVersion } from "../pages/useOwnerVersion";
import { useModalKeys } from "../pages/V8";
import { AI_SETTINGS, AI_SETTINGS_LOGIN, DASH, DOT_TONE, HARNESS_AUTH, capShare, connectionOf, keyRowState, keyTestText, signInNote, usdOk } from "./model";
import { useAiStateRead } from "./useAiStateRead";

// AI round (30.11.2026, AI-K07 and FE-AI-F4; AI-K13 01.12.2026): a session's open approvals and the AI settings as the
// operator's draft lays them out (Claude Code's connection, what it runs on, the API keys, the monthly cap). Every value
// is the owner's; a write is one bsc.ai.* request with the owner's own compare-and-swap; a key goes once over the
// gateway's secret route and is emptied here then.

const OWNER = "the AI service";
export const APPROVALS = "bsc-ai-approvals";
const SETTINGS = AI_SETTINGS;

/** An approval's lines: the question, the tool and the exact call it would run (plain text, never markup). */
function ApprovalText({ a }: { a: AiApproval }) {
  return <>
    <div className="tl ask">{a.question}</div>
    <div className="tiny">{a.tool}{a.expiresUnixMs !== undefined ? ` · expires ${timeText(a.expiresUnixMs)} UTC` : ""}</div>
    <pre className="tiny">{a.call}</pre>
  </>;
}

/** AI-K07: the open approvals of a session, each answered here (only GUI and terminal, never the model): Approve after
 *  the exact call is confirmed, Deny at once; the reply names the call's arguments digest. */
export function ApprovalCards({ sessionId }: { sessionId: string }) {
  const { busy } = useSourceControl();
  const q = useBscQuery(`ai-approvals:${sessionId}`, { case: "aiApprovals", value: { sessionId, pendingOnly: true } }, useOwnerVersion("aiSessionsVersion"));
  const a = answerOf(q, "aiApprovals");
  const [ask, setAsk] = useState<string | null>(null);
  const open = a.ok ? a.value.approvals.filter(x => x.state === AiApprovalState.PENDING) : [];
  const reply = (x: AiApproval, approve: boolean) => {
    void aiCommand(APPROVALS, "bsc.ai.approval.reply", x.approvalId, aiParams("approval_reply", { approve, argumentsSha256: x.argumentsSha256 }), null,
      `${approve ? "approve" : "deny"} ${x.approvalId}`);
    setAsk(null);
  };
  if (!a.ok) return a.reason || q.kind !== "IDLE" ? <div className="tiny" data-testid={`${APPROVALS}-why`}>{a.reason ? `Approvals unavailable: ${a.reason}` : null}</div> : null;
  if (!open.length) return <OriginReceipt origin={APPROVALS} />;
  return <div className="achips" data-testid={APPROVALS}>
    {open.map(x => <div key={x.approvalId} className="card cardpad" data-testid={`${APPROVALS}-${x.approvalId}`}>
      <ApprovalText a={x} />
      {ask === x.approvalId ? <div className="row">
        <span className="tiny">Run this call?</span>
        <button type="button" className="button" disabled={busy} onClick={() => reply(x, true)} data-testid={`${APPROVALS}-${x.approvalId}-confirm`}>Approve</button>
        <button type="button" className="button quiet" onClick={() => setAsk(null)}>Cancel</button></div>
        : <div className="row">
          <button type="button" className="button" disabled={busy} onClick={() => setAsk(x.approvalId)} data-testid={`${APPROVALS}-${x.approvalId}-approve`}>Approve…</button>
          <button type="button" className="button quiet" disabled={busy} onClick={() => reply(x, false)} data-testid={`${APPROVALS}-${x.approvalId}-deny`}>Deny</button></div>}
    </div>)}
    <OriginReceipt origin={APPROVALS} />
  </div>;
}

/** The AI settings layer (the bar's settings button), AI-K13 as the operator's draft of 01.12.2026 lays it out, in the
 *  window's style sheet: Claude Code's connection, what it runs on, the API keys, the monthly cap. The BSC modal layer's
 *  keys (Escape, focus, Tab). */
export function AiSettingsPanel({ settings, reason, onClose }: { settings: AiSettings | undefined; reason: string; onClose: () => void }) {
  const close = useRef<HTMLButtonElement>(null), layer = useRef<HTMLElement>(null);
  useModalKeys(close, layer, onClose);
  return <>
    <button type="button" className="alight-ov" aria-label="Close" tabIndex={-1} onClick={onClose} />
    <section ref={layer} className="akd" role="dialog" aria-modal="true" aria-label="AI settings" data-testid={SETTINGS}>
      <div className="akd-top"><h2>AI settings</h2>
        <button ref={close} type="button" className="ib" aria-label="Close" onClick={onClose}>✕</button></div>
      <div className="akd-body">
        <Connection />
        {settings ? <ProviderSettings s={settings} /> : <section className="akd-sec"><div className="akd-note" data-testid={`${SETTINGS}-why`}>{reason}</div></section>}
      </div>
    </section>
  </>;
}

/** A sign-in request's note (Anthropic's page opened, or a sign-in already waiting there) and its receipt (operator
 *  01.12.2026: as in Claude Code). */
export function SignInNote({ origin }: { origin: string }) {
  const receipt = useSourceControl(s => s.receipt);
  const note = receipt?.origin === origin ? signInNote(receipt.phase, receipt.detail) : "";
  return <>{note ? <div className="tiny" role="status" data-testid={`${origin}-note`}>{note}</div> : null}<OriginReceipt origin={origin} /></>;
}

/** AI-K13 (the operator 01.12.2026: "when I authorize, the AI is connected and runnable"): Claude Code's connection on
 *  the operator's subscription as the harness's state names it — Connected with Log out, or Sign in (the official binary's
 *  own sign-in at Anthropic's page); no start, stop or refresh of its own. Read when the settings open, when the AI
 *  service's state moves (its owner version), after an own sign-in or log-out and when the window has the focus again. */
function Connection() {
  const { busy } = useSourceControl();
  const [opened] = useState(() => Date.now());
  const serviceVersion = useOwnerVersion("aiServiceVersion") ?? "";
  const q = useBscQuery(`ai-harness:${opened}`, { case: "aiSettings", value: {} }, `${opened}:${serviceVersion}:${useAiStateRead()}`);
  const a = answerOf(q, "aiSettings");
  const h = a.ok ? a.value.harness : undefined;
  const [tone, label, action] = connectionOf(h?.state);
  const send = (what: "bsc.ai.login" | "bsc.ai.logout") => void aiCommand(AI_SETTINGS_LOGIN, what, "", new Uint8Array(), null, what === "bsc.ai.login" ? "sign in" : "log out");
  return <section className="akd-sec" data-testid={`${SETTINGS}-svc`}>
    <div className="akd-svc">
      <div className="akd-line"><span className={`akd-dot ${tone}`} /><b data-testid={`${SETTINGS}-svc-harness`}>{h ? `${h.name || DASH} ${h.version}`.trim() : "Claude Code"}</b>
        <span className="akd-note" data-testid={`${SETTINGS}-svc-harness-state`}>{a.ok ? label : a.reason ? `Unavailable: ${a.reason}` : queryReason(q, OWNER)}</span></div>
      {action === "logout" ? <button type="button" className="button smallbtn" disabled={busy} onClick={() => send("bsc.ai.logout")} data-testid={`${SETTINGS}-logout`}>Log out</button>
        : action === "login" ? <button type="button" className="button smallbtn" disabled={busy} onClick={() => send("bsc.ai.login")} data-testid={`${SETTINGS}-signin`}>Sign in</button> : null}
    </div>
    <SignInNote origin={AI_SETTINGS_LOGIN} />
  </section>;
}

const APPLIED = /(^|\s)outcome=APPLIED(\s|$)/;
type SettingsSend = (from: string, action: AiAction, resourceId: string, params: Uint8Array, what: string, carriesKey?: boolean) => void;
/** The settings' writes: whether every settings control is locked, the one send and the receipt line at the control
 *  that sent the last change. */
interface SettingsWrite { locked: boolean; send: SettingsSend; receiptAt: (from: string) => ReactNode }

/** AI-K10 (BSC_v2's finding 01.12.2026, the operator: "enable/disable does not work"): every settings change goes at the
 *  generation shown. Once the owner applied it the settings are past that generation, so every settings control stays
 *  locked until a read shows a later one (was: free again at the receipt; a quick second change went at the old
 *  generation and was refused as stale, its line at the panel's end, overwritten by the next click). A change refused
 *  or failed moves nothing and locks nothing. The receipt line stands at the control that sent the change. */
function useSettingsWrite(generation: bigint): SettingsWrite {
  const busy = useSourceControl(c => c.busy), receipt = useSourceControl(c => c.receipt);
  const [wrote, setWrote] = useState<{ at: bigint; from: string; id: string; applied?: boolean } | null>(null);
  useEffect(() => {
    // Decided once the shared lock is free: applied only by its own receipt (a later request's receipt stands for none).
    if (!wrote || wrote.applied !== undefined || busy) return;
    const mine = receipt?.id === wrote.id;
    if (mine && receipt.phase === "SENDING") return;
    setWrote({ ...wrote, applied: mine && receipt.phase === "COMPLETED" && APPLIED.test(receipt.detail) });
  }, [busy, receipt, wrote]);
  const locked = busy || (wrote !== null && wrote.applied !== false && generation <= wrote.at);
  const send: SettingsSend = (from, action, resourceId, params, what, carriesKey = false) => {
    if (locked) return;
    void aiCommand(SETTINGS, action, resourceId, params, { case: "configVersion", value: generation }, what, carriesKey);
    const r = useSourceControl.getState().receipt;
    if (r?.origin === SETTINGS && r.phase === "SENDING") setWrote({ at: generation, from, id: r.id });
  };
  const receiptAt = (from: string) => (wrote?.from ?? "") === from ? <OriginReceipt origin={SETTINGS} /> : null;
  return { locked, send, receiptAt };
}

/** AI-K13: a key's row as the owner names it (AiKeySlot), or place 1 from `key` while it names no places (an owner before
 *  AI-K10: no switch, no spend then). */
type KeyRowView = Pick<AiKeySlot, "slot" | "state" | "exhaustedUnixMs" | "exhaustedReason" | "inUse" | "position" | "name" | "spentUsd"> & { enabled?: boolean };

/** AI-K13 (the operator's draft of 01.12.2026): one key in the order of use — its number there, its name, its state
 *  (switched off, used up since when with the owner's reason, not usable, in use, ready) with its last test, Test ·
 *  Replace · Remove (asked once more) under it, its spend this month and the operator's switch at its end (a key switched
 *  off is never used). Each by its place at the settings generation. */
function KeyRow({ k, w, onReplace }: { k: KeyRowView; w: SettingsWrite; onReplace: () => void }) {
  const [ask, setAsk] = useState(false);
  const n = k.slot || 1, id = `${SETTINGS}-key-${n}`, from = `key-${n}`, busy = w.locked;
  const [dot, state] = keyRowState(k);
  const name = k.name || `Key ${k.position}`;
  return <div className={`akd-key${k.enabled === false ? " off" : ""}`} data-testid={id}>
    <span className="akd-n" data-testid={`${id}-position`}>{k.position}</span>
    <div>
      <div className="akd-name" data-testid={`${id}-name`}>{name}</div>
      <div className="akd-state"><span className={`akd-dot ${DOT_TONE[dot]}`} /><span data-testid={`${id}-state`}>{state}</span><span data-testid={`${id}-tested`}>· {keyTestText(k.state)}</span></div>
      <div className="akd-acts">
        <button type="button" className="aklink" disabled={busy}
          onClick={() => w.send(from, "bsc.ai.provider.test", "ANTHROPIC", aiParams("provider_test", { provider: AiProvider.ANTHROPIC, slot: n }), `test the Anthropic key ${n}`)}
          data-testid={`${id}-test`}>Test</button>
        <button type="button" className="aklink" disabled={busy} onClick={onReplace} data-testid={`${id}-replace`}>Replace</button>
        <button type="button" className="aklink neg" disabled={busy} onClick={() => setAsk(true)} data-testid={`${id}-clear`}>Remove</button></div>
    </div>
    <div className="akd-spend"><b data-testid={`${id}-spent`}>{k.spentUsd !== undefined ? `$${k.spentUsd}` : DASH}</b><span>this month</span></div>
    {k.enabled !== undefined ? <button type="button" className="akd-sw" role="switch" aria-checked={k.enabled} disabled={busy} aria-label={`Key ${k.position} on`}
      onClick={() => w.send(from, "bsc.ai.key.enable", "ANTHROPIC", aiParams("key_enable", { slot: n, enabled: !k.enabled }), `${k.enabled ? "disable" : "enable"} the Anthropic key ${n}`)}
      data-testid={`${id}-enabled`} /> : <span />}
    {ask ? <div className="akd-confirm" data-testid={`${id}-confirm`}><span>Remove {name}? The key file is deleted.</span>
      <button type="button" className="button smallbtn" disabled={busy} onClick={() => {
        setAsk(false);
        w.send(from, "bsc.ai.key.clear", "ANTHROPIC", aiParams("key_clear", { provider: AiProvider.ANTHROPIC, slot: n }), `remove the Anthropic key ${n}`);
      }} data-testid={`${id}-clear-confirm`}>Remove</button>
      <button type="button" className="button quiet smallbtn" onClick={() => setAsk(false)}>Cancel</button></div> : null}
    {w.receiptAt(from) ? <div className="akd-confirm">{w.receiptAt(from)}</div> : null}
  </div>;
}

/** AI-K13: a key into its place, once over the secret route (emptied then), with the operator's optional name: a new
 *  key into the first place without one (the owner puts it at the end of the order), or a key replaced in its place (it
 *  keeps its name when none is given). */
function KeyForm({ slot, name: named, replace, w, onDone }: { slot: number; name: string; replace: boolean; w: SettingsWrite; onDone: () => void }) {
  const [name, setName] = useState(named), [key, setKey] = useState("");
  const id = `${SETTINGS}-key-form`;
  const save = (e: FormEvent) => {
    e.preventDefault();
    if (!key.trim() || w.locked) return;
    w.send(replace ? `key-${slot}` : "add", "bsc.ai.key.set", "ANTHROPIC", aiKeySetParams(AiProvider.ANTHROPIC, key.trim(), slot, name.trim()),
      `${replace ? "replace" : "set"} the Anthropic key ${slot}`, true);
    setKey("");
    onDone();
  };
  return <form className="akd-new" onSubmit={save} data-testid={id}>
    <label>Name (optional)<input className="input" value={name} onChange={e => setName(e.target.value)} placeholder="e.g. backup" autoComplete="off" data-testid={`${id}-name`} /></label>
    <SecretField id={`${id}-key`} label="API key" value={key} onChange={setKey} disabled={w.locked} />
    <div className="akd-formacts">
      <button type="button" className="button quiet smallbtn" onClick={() => { setKey(""); onDone(); }} data-testid={`${id}-cancel`}>Cancel</button>
      <button type="submit" className="button primary smallbtn" disabled={w.locked || !key.trim()} data-testid={`${id}-save`}>Save key</button></div>
  </form>;
}

/** AI-K13 (the operator's draft of 01.12.2026, in the window's style sheet): what the harness runs on as three choices
 *  with its line; the API keys as a list in their order of use (only the places with a key), "+ Add API key" into the
 *  first place without one; the monthly cap with its period's end, its bar and its field. Each change at the settings
 *  generation (config_version). The places are the owner's (`keys`); without them `key` is place 1. */
function ProviderSettings({ s }: { s: AiSettings }) {
  const w = useSettingsWrite(s.generation), busy = w.locked;
  const [cap, setCap] = useState<string | null>(null);
  const [form, setForm] = useState<{ slot: number; name: string; replace: boolean } | null>(null);
  const set = (from: string, change: Parameters<typeof aiParams<"settings_set">>[1]["change"], what: string) =>
    w.send(from, "bsc.ai.settings.set", "", aiParams("settings_set", { sessionId: "", change }), what);
  const held = s.key !== undefined && s.key.status !== AiKeyStatus.NOT_SET && s.key.status !== AiKeyStatus.UNSPECIFIED;
  const places: readonly KeyRowView[] = s.keys.length ? s.keys : [{ slot: 1, state: s.key, exhaustedReason: "", inUse: false, position: held ? 1 : 0, name: "" }];
  const rows = places.filter(k => k.position > 0), free = places.find(k => k.position === 0)?.slot;
  const auth = HARNESS_AUTH.find(([a]) => a === s.harnessAuth);
  const b = s.budget, share = capShare(b);
  const capText = cap ?? b?.capUsd ?? "";
  return <>
    <section className="akd-sec" data-testid={`${SETTINGS}-provider`}>
      <h3>Runs on</h3>
      <div className="akd-seg" role="group" aria-label="Runs on" data-testid={`${SETTINGS}-auth`}>
        {HARNESS_AUTH.map(([a, l]) => <button key={a} type="button" aria-pressed={a === s.harnessAuth} disabled={busy}
          onClick={() => { if (a !== s.harnessAuth) set("auth", { case: "harnessAuth", value: a }, `runs on ${l}`); }} data-testid={`${SETTINGS}-auth-${a}`}>{l}</button>)}</div>
      <div className="akd-hint" data-testid={`${SETTINGS}-auth-note`}>{auth?.[2] ?? DASH}</div>
      {w.receiptAt("auth")}
    </section>
    <section className="akd-sec">
      <h3>API keys {s.harnessAuth === AiHarnessAuth.SUBSCRIPTION_ONLY ? null : <small>Used top to bottom · the next one takes over when one runs out</small>}</h3>
      <div className="akd-keys" data-testid={`${SETTINGS}-keys`}>
        {rows.length ? rows.map(k => <KeyRow key={k.slot || 1} k={k} w={w} onReplace={() => setForm({ slot: k.slot || 1, name: k.name, replace: true })} />)
          : <div className="akd-note" data-testid={`${SETTINGS}-keys-none`}>No API key yet</div>}</div>
      {form ? <KeyForm key={`${form.slot}:${form.replace}`} slot={form.slot} name={form.name} replace={form.replace} w={w} onDone={() => setForm(null)} />
        : <button type="button" className="akd-add" disabled={busy || free === undefined} onClick={() => setForm({ slot: free!, name: "", replace: false })}
          data-testid={`${SETTINGS}-key-add`}>{free === undefined ? `${places.length} of ${places.length} keys` : "+ Add API key"}</button>}
      {w.receiptAt("add")}
    </section>
    <section className="akd-sec">
      <h3>Monthly cap <small>{rows.length} key{rows.length === 1 ? "" : "s"}</small></h3>
      <div className="akd-cap">
        <div className="akd-line"><b data-testid={`${SETTINGS}-cap-used`}>{b?.usedUsd !== undefined ? `$${b.usedUsd}` : DASH} of {b?.capUsd !== undefined ? `$${b.capUsd}` : DASH}</b>
          <span className="akd-note" data-testid={`${SETTINGS}-cap-period`}>{b?.periodEndUnixMs !== undefined ? `resets ${timeText(b.periodEndUnixMs)} UTC` : DASH}</span></div>
        <div className="akd-capin"><span className="akd-note">$</span><input className="input" inputMode="decimal" aria-label="Monthly cap in USD" value={capText} onChange={e => setCap(e.target.value)} data-testid={`${SETTINGS}-cap`} />
          <button type="button" className="button smallbtn" disabled={busy || cap === null || !usdOk(cap.trim())} title={cap !== null && !usdOk(cap.trim()) ? "Dollars, at most 2 places" : undefined}
            onClick={() => { set("cap", { case: "capUsd", value: cap!.trim() }, `set the monthly cap $${cap!.trim()}`); setCap(null); }} data-testid={`${SETTINGS}-cap-save`}>Save</button></div>
        {share !== undefined ? <div className={`bar${b?.capReached ? " amber" : ""}`} data-testid={`${SETTINGS}-cap-bar`}><i style={{ width: `${share}%` }} /></div> : null}
      </div>
      {w.receiptAt("cap")}{w.receiptAt("")}
    </section>
  </>;
}
