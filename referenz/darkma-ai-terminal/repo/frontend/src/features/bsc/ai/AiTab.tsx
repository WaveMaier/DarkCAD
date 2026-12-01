import { useEffect, useMemo, useRef, useState, type ClipboardEvent, type DragEvent } from "react";
import { aiAttachmentSrc } from "@/core/realtime/bscQuery";
import { answerOf, timeText } from "../model/training";
import { queryReason, useBscQuery } from "../pages/useBscQuery";
import { useOwnerVersion } from "../pages/useOwnerVersion";
import { useModalKeys } from "../pages/V8";
import { useNowMs } from "../pages/useNowMs";
import { AiAttachmentKind, AiAttachmentState, AiEffort, AiItemKind, AiPermission, AiProvider, AiSessionStatus, AiThinkingDisplay, aiParams, type AiAttachment, type AiSession, type AiSettings } from "../api/bscV8Adapter";
import { aiCommand, useSourceControl } from "@/core/realtime/bscControl";
import { OriginReceipt } from "../pages/OriginReceipt";
import { AiSettingsPanel, ApprovalCards, SignInNote } from "./AiPanels";
import { AI_LOGIN, DASH, EFFORT_LABEL, PERMISSION_LABEL, SERVICE_NOT_RUNNING_NOTE, SESSION_DOT, ageText, attachRefusal, createdSession, promptRefusal, sizeText, slashAction, statusLine } from "./model";
import { useAiStateRead } from "./useAiStateRead";

const OWNER = "the AI service";
const ID = "bsc-ai";
const LINE: Partial<Record<AiItemKind, string>> = {
  [AiItemKind.PROMPT]: "u", [AiItemKind.TEXT]: "ai", [AiItemKind.THINKING_SUMMARY]: "sys", [AiItemKind.TOOL_CALL]: "tool", [AiItemKind.APPROVAL]: "ask",
  [AiItemKind.SUBAGENT]: "tool", [AiItemKind.SYSTEM]: "sys", [AiItemKind.ERROR]: "err",
};

/** An attachment's thumbnail: an image through the gateway's read route (a same-origin <img>, never a link
 *  or a frame), a text file its mark. */
function Thumb({ a }: { a: AiAttachment }) {
  return a.kind === AiAttachmentKind.IMAGE ? <img className="athumb" src={aiAttachmentSrc(a.attachmentId)} alt="" loading="lazy" decoding="async" />
    : <span className="athumb">TXT</span>;
}

/** An attachment large (a click on its thumbnail): the BSC modal layer's keys (Escape, focus, Tab). */
function LargeView({ a, onClose }: { a: AiAttachment; onClose: () => void }) {
  const close = useRef<HTMLButtonElement>(null), layer = useRef<HTMLElement>(null);
  useModalKeys(close, layer, onClose);
  const size = a.widthPx !== undefined && a.heightPx !== undefined ? ` · ${a.widthPx} × ${a.heightPx} px` : "";
  return <>
    <button type="button" className="alight-ov" aria-label="Close" tabIndex={-1} onClick={onClose} />
    <section ref={layer} className="alight" role="dialog" aria-modal="true" aria-label={a.name} data-testid={`${ID}-large`}>
      <div className="alight-h"><h2 className="alight-t">{`${a.name} · ${sizeText(a.sizeBytes)}${size}`}</h2>
        <button ref={close} type="button" className="ib" aria-label="Close" onClick={onClose}>✕</button></div>
      {a.kind === AiAttachmentKind.IMAGE ? <img src={aiAttachmentSrc(a.attachmentId)} alt={a.name} /> : <div className="tiny">Text file</div>}
    </section>
  </>;
}

/** A refused file: the operator's name and size, the reason (dismissed here; never an attachment). */
interface Refused { key: number; name: string; size: number; why: string }

/** AI (sniper_ai_optimizer_v3.md §2.1): the sessions on the left, the terminal, the control bar under
 *  it and the status line. Sessions, transcript and settings are the native AI service's, re-read
 *  when its versions move; the open session, the groups' folding, the filter and the search are this
 *  window's only state. Prompts and settings are its commands (bsc.ai.*) and stay locked until the
 *  service answers (FE-AI-F4). MD v3.2 §7.9: attachments by the paperclip, pasted into the text field
 *  (an image becomes an attachment, text stays text) or dropped on the terminal; the chips are the
 *  session's PENDING attachments (the owner's), a refused file names its reason on its own chip. */
export function AiTab({ settings, settingsReason, place }: { settings: AiSettings | undefined; settingsReason: string; place: string }) {
  const { busy } = useSourceControl();
  const [panel, setPanel] = useState(false);
  const [naming, setNaming] = useState<{ what: "session" | "group"; text: string } | null>(null);
  // The sessions at their owner version, and again once this window's own request is decided (a prompt that opened a
  // session, a session renamed, moved or deleted: the reporter's next status names the version only later).
  const ownerSessions = useOwnerVersion("aiSessionsVersion"), mine = useAiStateRead([ID]);
  const sessionsVersion = ownerSessions === null ? null : `${ownerSessions}:${mine}`;
  const sessionsQ = useBscQuery("ai-sessions", { case: "aiSessions", value: { search: "", archived: false, cursor: "", limit: 0 } }, sessionsVersion);
  const page = answerOf(sessionsQ, "aiSessions");
  const [current, setCurrent] = useState("");
  // Operator 01.12.2026 ("as is the normal flow"): "+ Session" opens an empty chat; its first prompt opens the session.
  const [draft, setDraft] = useState(false);
  // The session row's menu (a right click; operator 01.12.2026: "as in the picture, only with less choice") and a rename.
  const [menu, setMenu] = useState<{ id: string; x: number; y: number; sub: boolean } | null>(null);
  const [renaming, setRenaming] = useState<{ id: string; text: string } | null>(null);
  const menuRef = useRef<HTMLDivElement>(null);
  useEffect(() => { menuRef.current?.focus(); }, [menu?.id]);
  const [activeOnly, setActiveOnly] = useState(false);
  const [search, setSearch] = useState<string | null>(null);
  const [folded, setFolded] = useState<ReadonlySet<string>>(new Set());
  const nowMs = useNowMs();
  const sessions = page.ok ? page.value.sessions : [];
  // The chosen session (none while its first answer is not read yet), an empty chat after "+ Session", else the newest.
  const session = current ? sessions.find(x => x.sessionId === current) : draft ? undefined : sessions[0];
  const open = (id: string) => { setCurrent(id); setDraft(false); };
  const transcriptQ = useBscQuery(`ai-transcript:${session?.sessionId ?? ""}`, session ? { case: "aiTranscript", value: { sessionId: session.sessionId, cursor: "", limit: 0 } } : null, sessionsVersion);
  const transcript = answerOf(transcriptQ, "aiTranscript");
  const locked = settings ? "" : settingsReason;
  const active = sessions.filter(x => x.status === AiSessionStatus.WORKING || x.status === AiSessionStatus.WAITING_FOR_OPERATOR).length;
  const groups = useMemo(() => {
    const q = (search ?? "").trim().toLowerCase();
    const shown = sessions.filter(x => (!activeOnly || x.status !== AiSessionStatus.IDLE) && (!q || x.title.toLowerCase().includes(q)));
    const list = page.ok ? [...page.value.groups].sort((a, b) => a.position - b.position) : [];
    return [...list.map(g => ({ id: g.groupId, name: g.name, all: sessions.filter(x => x.groupId === g.groupId).length, shown: shown.filter(x => x.groupId === g.groupId) })),
      ...(shown.some(x => !x.groupId) ? [{ id: "", name: "Sessions", all: sessions.filter(x => !x.groupId).length, shown: shown.filter(x => !x.groupId) }] : [])];
  }, [sessions, page, activeOnly, search]);
  const s = session?.settings ?? settings?.defaults;
  const models = settings?.models ?? [];
  const model = models.find(m => m.modelId === s?.modelId);
  const local = s?.provider === AiProvider.OLLAMA;
  // A write's reason: the service's absence, an open request; an attachment also needs the open session.
  const write = locked || (busy ? "A request is open" : "");
  const attachLock = write || (!session ? "No session" : "");
  // One setting of the open session at its own version, or the defaults at the settings generation (AI round 30.11.).
  const setSetting = (change: Parameters<typeof aiParams<"settings_set">>[1]["change"], what: string) => {
    if (write || !settings) return;
    void aiCommand(ID, "bsc.ai.settings.set", session?.sessionId ?? "", aiParams("settings_set", { sessionId: session?.sessionId ?? "", change }),
      session ? { case: "planVersion", value: session.version } : { case: "configVersion", value: settings.generation }, what);
  };
  const create = () => {
    if (!naming?.text.trim() || write) return;
    void aiCommand(ID, "bsc.ai.group.create", "", aiParams("group_create", { name: naming.text.trim() }), null, `new group ${naming.text.trim()}`);
    setNaming(null);
  };
  // A session renamed, moved into a group or out of it, or deleted (archived): one bsc.ai.session.set at its version.
  const setSession = (x: AiSession, change: Parameters<typeof aiParams<"session_set">>[1]["change"], what: string) => {
    setMenu(null);
    if (write) return;
    void aiCommand(ID, "bsc.ai.session.set", x.sessionId, aiParams("session_set", { change }), { case: "planVersion", value: x.version }, what);
  };
  const rename = () => {
    const x = renaming && sessions.find(y => y.sessionId === renaming.id);
    const title = renaming?.text.trim() ?? "";
    setRenaming(null);
    if (x && title && title !== x.title) setSession(x, { case: "title", value: title }, `rename ${x.title} to ${title}`);
  };
  const menuSession = menu ? sessions.find(x => x.sessionId === menu.id) : undefined;
  const otherGroups = menuSession && page.ok ? [...page.value.groups].sort((a, b) => a.position - b.position).filter(g => g.groupId !== menuSession.groupId) : [];
  const limits = settings?.limits;
  const pending = (session?.pendingAttachments ?? []).filter(a => a.state === AiAttachmentState.PENDING);
  const images = pending.filter(a => a.kind === AiAttachmentKind.IMAGE).length
    + (transcript.ok ? transcript.value.items.flatMap(i => i.attachments).filter(a => a.kind === AiAttachmentKind.IMAGE).length : 0);
  const [refused, setRefused] = useState<Refused[]>([]);
  const [large, setLarge] = useState<AiAttachment | null>(null);
  const [text, setText] = useState("");
  const [dropping, setDropping] = useState(false);
  const picker = useRef<HTMLInputElement>(null);
  const nextKey = useRef(0);
  // /login and /logout are the sign-in commands (operator 01.12.2026, as in Claude Code): they need no session.
  const slash = slashAction(text);
  const textWhy = slash ? "" : promptRefusal(text, limits);
  const promptWhy = write || textWhy;
  // The session's PENDING attachments go with the prompt (AI-K12: bound natively to its transcript item).
  const sendPrompt = () => {
    if (slash && !write) {
      void aiCommand(AI_LOGIN, slash, "", new Uint8Array(), null, slash === "bsc.ai.login" ? "sign in" : "sign out");
      setText("");
      return;
    }
    if (promptWhy || !text.trim()) return;
    if (!session) {
      // Operator 01.12.2026: a prompt without a session opens one (no group, titled by the owner with its first words);
      // the window opens it from the applied receipt's resource.
      void aiCommand(ID, "bsc.ai.prompt", "", aiParams("prompt", { text, attachmentIds: [] }), null, "prompt into a new session").then(() => {
        const r = useSourceControl.getState().receipt;
        const id = r?.origin === ID && r.phase === "COMPLETED" ? createdSession(r.detail) : undefined;
        if (id) open(id);
      });
      setText("");
      return;
    }
    void aiCommand(ID, "bsc.ai.prompt", session.sessionId, aiParams("prompt", { text, attachmentIds: pending.map(a => a.attachmentId) }), null, `prompt ${session.title}`);
    setText("");
  };
  const refuse = (f: File, why: string) => setRefused(r => [...r, { key: nextKey.current++, name: f.name, size: f.size, why }]);
  // AI-K12: one bsc.ai.attachment.add per file on the gateway's content entrance, one after another (one request at a
  // time: a file whose turn comes while another request is open is refused with that reason); the owner checks the bytes.
  const upload = async (sessionId: string, files: readonly File[]) => {
    for (const f of files) {
      if (useSourceControl.getState().busy) { refuse(f, "A request is open"); continue; }
      let data: Uint8Array;
      try { data = new Uint8Array(await f.arrayBuffer()); } catch { refuse(f, "Not readable"); continue; }
      await aiCommand(ID, "bsc.ai.attachment.add", sessionId, aiParams("attachment_add", { name: f.name, mediaType: f.type.toLowerCase(), data }), null, `attach ${f.name}`);
    }
  };
  // A file is refused with its reason (the write lock first, then the owner's bounds); the rest is uploaded.
  const offer = (files: readonly File[]) => {
    let n = pending.length, imgs = images;
    const out = files.map(f => {
      const why = attachLock || attachRefusal({ name: f.name, type: f.type, size: f.size }, limits, model, n, imgs);
      if (!why) { n++; if (f.type.startsWith("image/")) imgs++; }
      return { f, why };
    });
    out.filter(x => x.why).forEach(x => refuse(x.f, x.why));
    const ok = out.filter(x => !x.why).map(x => x.f);
    if (session && ok.length) void upload(session.sessionId, ok);
  };
  // AI-K04: the open turn's stop (the gateway's bsc.ai.turn.stop), while it runs or waits for an approval of the
  // operator; the owner refuses it when no turn waits or runs.
  const turnOpen = session?.status === AiSessionStatus.WORKING || session?.status === AiSessionStatus.WAITING_FOR_OPERATOR;
  const stopTurn = () => { if (session) void aiCommand(ID, "bsc.ai.turn.stop", session.sessionId, aiParams("turn_stop", {}), null, `stop ${session.title}`); };
  const onPaste = (e: ClipboardEvent<HTMLTextAreaElement>) => {
    const files = [...e.clipboardData.files];
    if (!files.length) return;
    if (!e.clipboardData.getData("text/plain")) e.preventDefault();
    offer(files);
  };
  const hasFiles = (e: DragEvent) => [...e.dataTransfer.types].includes("Files");
  const onDrop = (e: DragEvent) => { setDropping(false); if (!e.dataTransfer.files.length) return; e.preventDefault(); offer([...e.dataTransfer.files]); };

  return <section className="pane ai" id="pane-ai" role="tabpanel" aria-labelledby="wt-ai" data-testid={ID}>
    <aside className="sess" id="sess" aria-label="Sessions">
      <div className="sesstop">
        <button type="button" className="ib" aria-pressed={activeOnly} title="Active only" aria-label="Show active only" onClick={() => setActiveOnly(!activeOnly)}>
          <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true"><path d="M2 3h12l-4.6 5.3V13l-2.8 1.3V8.3z" fill="currentColor" /></svg></button>
        <span className="actv" data-testid={`${ID}-active`}>Active · {page.ok ? active : DASH}</span>
        <button type="button" className="ib" aria-pressed={search !== null} aria-label="Search sessions" onClick={() => setSearch(search === null ? "" : null)}>
          <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true"><circle cx="7" cy="7" r="4.6" fill="none" stroke="currentColor" strokeWidth="1.6" /><path d="m10.6 10.6 3.6 3.6" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" /></svg></button>
        <button type="button" className="ib" onClick={() => { setDraft(true); setCurrent(""); setNaming(null); }} data-testid={`${ID}-new-session`}>+ Session</button>
        <button type="button" className="ib" disabled={!!write} title={write || undefined} onClick={() => setNaming({ what: "group", text: "" })} data-testid={`${ID}-new-group`}>+ New group</button><span className="spacer" />
      </div>
      {naming ? <div className="ssearch"><input className="input" autoFocus value={naming.text} placeholder="Group name" aria-label="Group name"
        onChange={e => setNaming({ ...naming, text: e.target.value })} onKeyDown={e => { if (e.key === "Enter") create(); if (e.key === "Escape") setNaming(null); }} data-testid={`${ID}-name`} /></div> : null}
      {search !== null ? <div className="ssearch"><input className="input" value={search} onChange={e => setSearch(e.target.value)} placeholder="Search" aria-label="Search sessions" /></div> : null}
      <div className="sgroups" data-testid={`${ID}-sessions`}>
        {!page.ok ? <div className="tiny" style={{ padding: 10 }}>{page.reason ? `Unavailable: ${page.reason}` : queryReason(sessionsQ, OWNER)}</div>
          : groups.length ? groups.map(g => { const unfolded = !folded.has(g.id) || activeOnly || !!search;
            return <div key={g.id || "-"} className="sgroup"><div className="ghead">
              <button type="button" className="gbtn" aria-expanded={unfolded} onClick={() => setFolded(f => { const n = new Set(f); if (n.has(g.id)) n.delete(g.id); else n.add(g.id); return n; })}>
                <svg className="chev" viewBox="0 0 16 16" width="11" height="11" aria-hidden="true"><path d="m5 3 5 5-5 5" fill="none" stroke="currentColor" strokeWidth="1.8" /></svg>
                <span className="gname">{g.name}</span><span className="badge">{g.all}</span></button></div>
              {unfolded ? g.shown.map(x => { const dot = SESSION_DOT[x.status];
                return renaming?.id === x.sessionId ? <div key={x.sessionId} className="ssearch"><input className="input" autoFocus value={renaming.text} aria-label="Session name"
                    onChange={e => setRenaming({ ...renaming, text: e.target.value })} onBlur={() => setRenaming(null)}
                    onKeyDown={e => { if (e.key === "Enter") rename(); if (e.key === "Escape") setRenaming(null); }} data-testid={`${ID}-rename`} /></div>
                  : <button key={x.sessionId} type="button" className={`srow${x.sessionId === session?.sessionId ? " cur" : ""}`} aria-current={x.sessionId === session?.sessionId ? "true" : undefined} onClick={() => open(x.sessionId)}
                    onContextMenu={e => { e.preventDefault(); setMenu({ id: x.sessionId, x: Math.min(e.clientX, window.innerWidth - 200), y: Math.min(e.clientY, window.innerHeight - 160), sub: false }); }}
                    data-testid={`${ID}-session-${x.sessionId}`}>
                  <span className={`dot ${dot?.cls ?? ""}`} title={dot?.title} /><span className="sname">{x.title}</span><span className="sage">{ageText(x.updatedUnixMs, nowMs)}</span></button>; }) : null}</div>; })
          : <div className="tiny" style={{ padding: 10 }}>No sessions</div>}
      </div>
    </aside>
    <div className={`term${dropping ? " drop" : ""}`} onDragOver={e => { if (hasFiles(e)) { e.preventDefault(); setDropping(true); } }} onDragLeave={() => setDropping(false)} onDrop={onDrop} data-testid={`${ID}-term`}>
      <div className="termlog" aria-live="polite" data-testid={`${ID}-log`}>
        {!session ? <div className="tl sys" data-testid={`${ID}-new`}>{locked || (!page.ok ? DASH : current ? "Opening the session…" : "New session")}</div>
          : transcript.ok ? transcript.value.items.map(i => <div key={i.seq.toString()} className={`tl ${LINE[i.kind] ?? "sys"}`}>
            {i.kind === AiItemKind.PROMPT ? `› ${i.text}` : i.kind === AiItemKind.TOOL_CALL && i.toolCall ? `  ${i.toolCall.tool} ${i.toolCall.arguments}${i.toolCall.result ? ` → ${i.toolCall.result}` : ""}` : i.text}
            {i.attachments.length ? <div className="athumbs">{i.attachments.map(a => <button key={a.attachmentId} type="button" className="athumbbtn" title={`${a.name} · ${sizeText(a.sizeBytes)}`}
              aria-label={`Show ${a.name}`} onClick={() => setLarge(a)} data-testid={`${ID}-thumb`}><Thumb a={a} /></button>)}</div> : null}</div>)
          : <div className="tl sys">{transcript.reason ? `Unavailable: ${transcript.reason}` : queryReason(transcriptQ, OWNER)}</div>}
      </div>
      {session ? <ApprovalCards sessionId={session.sessionId} /> : null}
      {pending.length || refused.length ? <div className="achips" data-testid={`${ID}-chips`}>
        {pending.map(a => <span key={a.attachmentId} className="achip" title={a.expiresUnixMs !== undefined ? `Expires ${timeText(a.expiresUnixMs)} UTC` : undefined} data-testid={`${ID}-chip`}><Thumb a={a} /><span className="an">{a.name}</span><span className="as">{sizeText(a.sizeBytes)}</span>
          <button type="button" className="ax" disabled={!!write} title={write || undefined} aria-label={`Remove ${a.name}`}
            onClick={() => void aiCommand(ID, "bsc.ai.attachment.remove", a.attachmentId, aiParams("attachment_remove", {}), null, `remove ${a.name}`)}>✕</button></span>)}
        {refused.map(r => <span key={r.key} className="achip bad" data-testid={`${ID}-chip`}><span className="athumb">!</span><span className="an">{r.name}</span><span className="as">{sizeText(r.size)}</span>
          <span className="aw">{r.why}</span><button type="button" className="ax" aria-label={`Dismiss ${r.name}`} onClick={() => setRefused(x => x.filter(y => y.key !== r.key))}>✕</button></span>)}
      </div> : <div />}
      <div className="termin"><span className="pr">›</span><textarea rows={1} placeholder="Ask anything · /help" aria-label="Message" disabled={!!write} title={write || undefined} value={text} onChange={e => setText(e.target.value)} onPaste={onPaste}
          onKeyDown={e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendPrompt(); } }} data-testid={`${ID}-input`} />
        {turnOpen ? <button type="button" className="ib" onClick={stopTurn} data-testid={`${ID}-stop`}>Stop</button> : null}
        <button type="button" className="ib clip" aria-label="Attach files" disabled={!!attachLock} title={attachLock || undefined} onClick={() => picker.current?.click()} data-testid={`${ID}-attach`}>
          <svg viewBox="0 0 16 16" width="15" height="15" aria-hidden="true"><path d="M10.5 4.5 5.6 9.4a1.4 1.4 0 0 0 2 2l5-5a2.8 2.8 0 0 0-4-4l-5 5a4.2 4.2 0 0 0 6 6l4.4-4.4" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" /></svg></button>
        <input ref={picker} type="file" multiple className="hide" hidden aria-hidden="true" tabIndex={-1} accept={limits?.attachmentMediaTypes.join(",") || undefined}
          onChange={e => { offer([...(e.target.files ?? [])]); e.target.value = ""; }} data-testid={`${ID}-file`} /></div>
      {textWhy ? <div className="termwhy" data-testid={`${ID}-input-why`}>{textWhy}</div> : null}
      {settings?.harness?.state === "SERVICE_NOT_RUNNING" ? <div className="termwhy" data-testid={`${ID}-service-why`}>{SERVICE_NOT_RUNNING_NOTE}</div> : null}
      <SignInNote origin={AI_LOGIN} />
      <div className="tbar" data-testid={`${ID}-bar`}>
        {/* AI round 30.11.: each choice is one setting of the open session (at its version) or the defaults (at the settings generation). */}
        <label className="tlab"><span className={`pdot${local ? " ol" : ""}`} /><select aria-label="Model" disabled={!!write || !models.length} title={write || undefined} value={s ? `${s.provider}:${s.modelId}` : ""}
          onChange={e => { const m = models.find(x => `${x.provider}:${x.modelId}` === e.target.value); if (m) setSetting({ case: "model", value: { provider: m.provider, modelId: m.modelId } }, `model ${m.modelId}`); }} data-testid={`${ID}-model`}>
          {s && !model ? <option value={`${s.provider}:${s.modelId}`}>{s.modelId || DASH}</option> : null}
          {models.map(m => <option key={`${m.provider}:${m.modelId}`} value={`${m.provider}:${m.modelId}`} disabled={!m.available}>{m.displayName || m.modelId}</option>)}</select></label>
        {local ? <label className="tlab"><span>Thinking</span><select disabled={!!write || !s} value={s?.thinking ? "on" : "off"} onChange={e => setSetting({ case: "thinking", value: e.target.value === "on" }, `thinking ${e.target.value}`)} data-testid={`${ID}-thinking`}>
          <option value="on">On</option><option value="off">Off</option></select></label>
          : <label className="tlab"><span>Effort</span><select disabled={!!write || !s} value={s ? String(s.effort) : ""} onChange={e => setSetting({ case: "effort", value: Number(e.target.value) as AiEffort }, `effort ${EFFORT_LABEL[Number(e.target.value) as AiEffort] ?? ""}`)} data-testid={`${ID}-effort`}>
            {s && EFFORT_LABEL[s.effort] === undefined ? <option value={String(s.effort)}>{DASH}</option> : null}
            {(Object.entries(EFFORT_LABEL) as [string, string][]).map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></label>}
        <label className="tlab"><span>Show thinking</span><select disabled={!!write || !s} value={s?.thinkingDisplay === AiThinkingDisplay.OFF ? "off" : "summary"}
          onChange={e => setSetting({ case: "thinkingDisplay", value: e.target.value === "off" ? AiThinkingDisplay.OFF : AiThinkingDisplay.SUMMARY }, `show thinking ${e.target.value}`)} data-testid={`${ID}-show-thinking`}>
          <option value="summary">Summary</option><option value="off">Off</option></select></label>
        <button type="button" className="switch" aria-pressed={!!s?.ultracode && !local} disabled={!!write || !s || local} title={local ? "Not for a local model" : write || undefined}
          onClick={() => setSetting({ case: "ultracode", value: !s?.ultracode }, `ultracode ${s?.ultracode ? "off" : "on"}`)} data-testid={`${ID}-ultracode`}><i />Ultracode</button>
        <label className="tlab"><span>Permission</span><select disabled={!!write || !s} value={s ? String(s.permission) : ""}
          onChange={e => setSetting({ case: "permission", value: Number(e.target.value) as AiPermission }, `permission ${PERMISSION_LABEL[Number(e.target.value) as AiPermission] ?? ""}`)} data-testid={`${ID}-permission`}>
          {s && PERMISSION_LABEL[s.permission] === undefined ? <option value={String(s.permission)}>{DASH}</option> : null}
          {(Object.entries(PERMISSION_LABEL) as [string, string][]).map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></label>
        <span className="spacer" /><button type="button" className="ib" aria-label="Settings" onClick={() => setPanel(true)} data-testid={`${ID}-settings`}>
          <svg viewBox="0 0 16 16" width="15" height="15" aria-hidden="true"><path d="M2 4h7M12 4h2M2 8h2M7 8h7M2 12h8M13 12h1" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" /></svg></button>
      </div>
      <OriginReceipt origin={ID} />
      <div className="termstatus" data-testid={`${ID}-status`}>{statusLine(s, models, settings?.budget, place)}</div>
    </div>
    {menu && menuSession ? <>
      <button type="button" className="smenu-ov" aria-label="Close the menu" tabIndex={-1} onClick={() => setMenu(null)} onContextMenu={e => { e.preventDefault(); setMenu(null); }} />
      <div ref={menuRef} tabIndex={-1} className="smenu" role="menu" aria-label={menuSession.title} style={{ left: menu.x, top: menu.y }} onKeyDown={e => { if (e.key === "Escape") setMenu(null); }} data-testid={`${ID}-menu`}>
        <button type="button" role="menuitem" aria-haspopup="menu" aria-expanded={menu.sub} disabled={!!write || !otherGroups.length} onClick={() => setMenu({ ...menu, sub: !menu.sub })}
          data-testid={`${ID}-menu-move`}><span>Move to group</span><span aria-hidden="true">›</span></button>
        {menu.sub ? <div className="smenu sub" role="menu" aria-label="Groups" data-testid={`${ID}-menu-groups`}>
          {otherGroups.map(g => <button key={g.groupId} type="button" role="menuitem" onClick={() => setSession(menuSession, { case: "groupId", value: g.groupId }, `move ${menuSession.title} to ${g.name}`)}
            data-testid={`${ID}-menu-group-${g.groupId}`}>{g.name}</button>)}</div> : null}
        {menuSession.groupId ? <button type="button" role="menuitem" disabled={!!write} onClick={() => setSession(menuSession, { case: "groupId", value: "" }, `take ${menuSession.title} out of its group`)}
          data-testid={`${ID}-menu-ungroup`}>Remove from group</button> : null}
        <button type="button" role="menuitem" disabled={!!write} onClick={() => { setRenaming({ id: menuSession.sessionId, text: menuSession.title }); setMenu(null); }} data-testid={`${ID}-menu-rename`}>Rename</button>
        <button type="button" role="menuitem" className="neg" disabled={!!write} onClick={() => setSession(menuSession, { case: "archived", value: true }, `delete ${menuSession.title}`)}
          data-testid={`${ID}-menu-delete`}>Delete</button>
      </div></> : null}
    {large ? <LargeView a={large} onClose={() => setLarge(null)} /> : null}
    {panel ? <AiSettingsPanel settings={settings} reason={settingsReason} onClose={() => setPanel(false)} /> : null}
  </section>;
}
