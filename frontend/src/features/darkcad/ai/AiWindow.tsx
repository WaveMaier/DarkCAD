import { useRef, useState, type ClipboardEvent, type DragEvent, type MouseEvent } from "react";
import { TopicId } from "@/core/realtime";
import { useTopic } from "@/core/realtime/hooks";
import {
  addAttachment,
  attachmentAddress,
  createChat,
  loadChats,
  loadTranscript,
  removeAttachment,
  sendPrompt,
  setChat,
  sign,
  stopRun,
} from "../api/darkcadAdapter";
import { UiProvider, useLoaded, useUi } from "../components/ui";
import type { AiAttachment, AiChat, AiState, AiTranscript, LoginState, RevisionRef } from "../model";
import { useDarkcadStore } from "../store/darkcadStore";
import "@/shared/ui/graphite/v8.css";
import "../components/darkcad.css";
import "./aiWindow.css";

// The AI window after the Darkma AI terminal: the sessions of the active revision on the left,
// the terminal with its input beside them. English, as its template.

/** The address of the window inside the app. */
export const AI_WINDOW_PATH = "/ai";
const MODELS = ["sonnet", "opus", "haiku"];
const LINES_PER_QUERY = 200;
const LOGIN_LABEL: Record<LoginState, string> = {
  SIGNED_IN: "Connected",
  NOT_SIGNED_IN: "Not signed in",
  NOT_SUBSCRIPTION: "Not a subscription login",
  NOT_INSTALLED: "Claude Code not installed",
  UNKNOWN: "—",
};

/** "now", "5m", "3h", "2d" */
function ageText(unixSeconds: number): string {
  const s = Math.max(0, Math.floor(Date.now() / 1000 - unixSeconds));
  if (s < 60) return "now";
  if (s < 3600) return `${Math.floor(s / 60)}m`;
  return s < 86_400 ? `${Math.floor(s / 3600)}h` : `${Math.floor(s / 86_400)}d`;
}

function sizeText(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  return bytes < 1024 * 1024 ? `${(bytes / 1024).toFixed(0)} KB` : `${(bytes / 1048576).toFixed(1)} MB`;
}

/** `/login` and `/logout` typed in the terminal start the sign-in of Claude Code itself, never a message. */
function slashOf(text: string): "login" | "logout" | null {
  const typed = text.trim();
  if (typed === "/login") return "login";
  return typed === "/logout" ? "logout" : null;
}

const Thumb = ({ chatId, attachment }: { chatId: string; attachment: AiAttachment }) =>
  attachment.kind === "IMAGE" ? (
    <img className="athumb" src={attachmentAddress(chatId, attachment.name)} alt="" loading="lazy" decoding="async" />
  ) : (
    <span className="athumb">{attachment.kind === "TEXT" ? "TXT" : "FILE"}</span>
  );

interface SessionsProps {
  chats: AiChat[];
  current: string;
  onOpen: (id: string) => void;
  onCreate: (checker: boolean) => void;
  onChanged: () => void;
}

/** The sessions of the revision. A new one gets its role when it is made and keeps it. */
function Sessions({ chats, current, onOpen, onCreate, onChanged }: SessionsProps) {
  const { run, fresh } = useUi();
  const [choosing, setChoosing] = useState(false);
  const [menu, setMenu] = useState<{ id: string; x: number; y: number } | null>(null);
  const [renaming, setRenaming] = useState<{ id: string; text: string } | null>(null);
  const active = chats.filter((chat) => chat.status === "WORKING").length;
  const change = async (id: string, what: Parameters<typeof setChat>[1]) => {
    setMenu(null);
    setRenaming(null);
    await run(() => setChat(id, what), "");
    onChanged();
  };
  const openMenu = (event: MouseEvent, id: string) => {
    event.preventDefault();
    setMenu({ id, x: Math.min(event.clientX, window.innerWidth - 200), y: Math.min(event.clientY, window.innerHeight - 120) });
  };
  const pick = (checker: boolean) => {
    setChoosing(false);
    onCreate(checker);
  };
  return (
    <aside className="sess" aria-label="Sessions">
      <div className="sesstop">
        <span className="actv">Active · {active}</span>
        <span className="spacer" />
        <button type="button" className="ib" disabled={!fresh} onClick={() => setChoosing(!choosing)}>+ Session</button>
      </div>
      {choosing && (
        <div className="ssearch" role="group" aria-label="Role of the new session">
          <button type="button" className="ib" autoFocus onClick={() => pick(false)}>Konstrukteur</button>
          <button type="button" className="ib" onClick={() => pick(true)}>Prüfer</button>
        </div>
      )}
      <div className="sgroups">
        {chats.length === 0 && <div className="tiny" style={{ padding: 10 }}>No sessions</div>}
        {chats.map((chat) =>
          renaming?.id === chat.id ? (
            <div key={chat.id} className="ssearch">
              <input
                className="input"
                autoFocus
                value={renaming.text}
                aria-label="Session name"
                onChange={(event) => setRenaming({ id: chat.id, text: event.target.value })}
                onBlur={() => setRenaming(null)}
                onKeyDown={(event) => {
                  if (event.key === "Enter" && renaming.text.trim()) void change(chat.id, { case: "title", value: renaming.text });
                  if (event.key === "Escape") setRenaming(null);
                }}
              />
            </div>
          ) : (
            <button
              key={chat.id}
              type="button"
              className={chat.id === current ? "srow cur" : "srow"}
              aria-current={chat.id === current ? "true" : undefined}
              onClick={() => onOpen(chat.id)}
              onContextMenu={(event) => openMenu(event, chat.id)}
            >
              <span className={`dot ${chat.status === "WORKING" ? "work" : chat.status === "FAILED" ? "fail" : ""}`} title={chat.status.toLowerCase()} />
              <span className="sname">{chat.title}</span>
              <span className="sage">{chat.checker ? "Prüfer" : "Konstrukteur"} · {ageText(chat.updated)}</span>
            </button>
          ),
        )}
      </div>
      {menu && (
        <>
          <button type="button" className="smenu-ov" aria-label="Close the menu" tabIndex={-1} onClick={() => setMenu(null)} />
          <div className="smenu" role="menu" style={{ left: menu.x, top: menu.y }}>
            <button
              type="button"
              role="menuitem"
              onClick={() => {
                setRenaming({ id: menu.id, text: chats.find((chat) => chat.id === menu.id)?.title ?? "" });
                setMenu(null);
              }}
            >
              Rename
            </button>
            <button type="button" role="menuitem" className="neg" onClick={() => void change(menu.id, { case: "archived", value: true })}>Delete</button>
          </div>
        </>
      )}
    </aside>
  );
}

/** A file the window or the core refused: its name and the reason, until it is dismissed. */
interface Refused {
  key: number;
  name: string;
  size: number;
  why: string;
}

interface ChipsProps {
  chatId: string;
  pending: AiAttachment[];
  refused: Refused[];
  onRemove: (name: string) => void;
  onDismiss: (key: number) => void;
}

/** The attachments that go with the next message, and the files that were refused. */
function Chips({ chatId, pending, refused, onRemove, onDismiss }: ChipsProps) {
  if (pending.length + refused.length === 0) return <div />;
  return (
    <div className="achips">
      {pending.map((attachment) => (
        <span key={attachment.name} className="achip">
          <Thumb chatId={chatId} attachment={attachment} />
          <span className="an">{attachment.name}</span>
          <span className="as">{sizeText(attachment.size)}</span>
          <button type="button" className="ax" aria-label={`Remove ${attachment.name}`} onClick={() => onRemove(attachment.name)}>✕</button>
        </span>
      ))}
      {refused.map((file) => (
        <span key={file.key} className="achip bad">
          <span className="athumb">!</span>
          <span className="an">{file.name}</span>
          <span className="as">{sizeText(file.size)}</span>
          <span className="aw">{file.why}</span>
          <button type="button" className="ax" aria-label={`Dismiss ${file.name}`} onClick={() => onDismiss(file.key)}>✕</button>
        </span>
      ))}
    </div>
  );
}

function Log({ chat, transcript }: { chat: AiChat | undefined; transcript: AiTranscript | null }) {
  if (!chat) return <div className="termlog" aria-live="polite"><div className="tl sys">New session: choose its role with “+ Session”.</div></div>;
  return (
    <div className="termlog" aria-live="polite">
      {(transcript?.items ?? []).map((item, index) => (
        <div key={index} className={`tl ${item.line}`}>
          {item.line === "u" ? `› ${item.text}` : item.text}
          {item.attachments.length > 0 && (
            <div className="athumbs">
              {item.attachments.map((attachment) => (
                <span key={attachment.name} className="athumbbtn" title={`${attachment.name} · ${sizeText(attachment.size)}`}>
                  <Thumb chatId={chat.id} attachment={attachment} />
                </span>
              ))}
            </div>
          )}
        </div>
      ))}
      {chat.status === "WORKING" && <div className="tl sys">Claude is working …</div>}
    </div>
  );
}

/** The files offered to a session: each goes to the core, which checks its bytes. A file that is
 *  refused stays visible with the reason until it is dismissed. */
function useOffered(chat: AiChat | undefined, onChanged: () => void) {
  const [refused, setRefused] = useState<Refused[]>([]);
  const nextKey = useRef(0);
  const offer = async (files: File[]) => {
    if (!chat) return;
    for (const file of files) {
      const result = await addAttachment(chat.id, file).catch(() => ({ accepted: false, text: "Not sent" }));
      if (!result.accepted) setRefused((before) => [...before, { key: nextKey.current++, name: file.name, size: file.size, why: result.text }]);
    }
    onChanged();
  };
  const dismiss = (key: number) => setRefused((before) => before.filter((file) => file.key !== key));
  return { refused, offer: (files: File[]) => void offer(files), dismiss };
}

interface InputLineProps {
  chat: AiChat | undefined;
  /** Whether attachments wait: then a message may be empty. */
  hasPending: boolean;
  onOffer: (files: File[]) => void;
  onChanged: () => void;
}

/** The line to write in: Enter sends, a pasted picture becomes an attachment, the paperclip adds files. */
function InputLine({ chat, hasPending, onOffer, onChanged }: InputLineProps) {
  const { run, fresh } = useUi();
  const [text, setText] = useState("");
  const picker = useRef<HTMLInputElement>(null);
  const working = chat?.status === "WORKING";
  const send = async () => {
    const slash = slashOf(text);
    const empty = !text.trim() && !hasPending;
    if (!slash && (!chat || working || empty)) return;
    setText("");
    const taken = slash ? await run(() => sign(slash)) : chat !== undefined && (await run(() => sendPrompt(chat.id, text), ""));
    // A message the core did not take stays in the line, to be sent again.
    if (!taken && !slash) setText(text);
    onChanged();
  };
  const onPaste = (event: ClipboardEvent<HTMLTextAreaElement>) => {
    const files = [...event.clipboardData.files];
    if (files.length === 0) return;
    if (!event.clipboardData.getData("text/plain")) event.preventDefault();
    onOffer(files);
  };
  return (
    <div className="termin">
      <span className="pr">›</span>
      <textarea
        rows={1}
        placeholder="Ask anything · /login · /logout"
        aria-label="Message"
        disabled={!fresh}
        value={text}
        onChange={(event) => setText(event.target.value)}
        onPaste={onPaste}
        onKeyDown={(event) => {
          if (event.key !== "Enter" || event.shiftKey) return;
          event.preventDefault();
          void send();
        }}
      />
      {working && chat && <button type="button" className="ib" onClick={() => void run(() => stopRun(chat.id))}>Stop</button>}
      <button type="button" className="ib clip" aria-label="Attach files" disabled={!fresh || !chat} onClick={() => picker.current?.click()}>
        <svg viewBox="0 0 16 16" width="15" height="15" aria-hidden="true">
          <path d="M10.5 4.5 5.6 9.4a1.4 1.4 0 0 0 2 2l5-5a2.8 2.8 0 0 0-4-4l-5 5a4.2 4.2 0 0 0 6 6l4.4-4.4" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
        </svg>
      </button>
      <input
        ref={picker}
        type="file"
        multiple
        hidden
        aria-hidden="true"
        tabIndex={-1}
        onChange={(event) => {
          onOffer([...(event.target.files ?? [])]);
          event.target.value = "";
        }}
      />
    </div>
  );
}

/** Under the line: the model of the session, and one line that says where things stand. */
function Bar({ chat, ai, place, onChanged }: { chat: AiChat | undefined; ai: AiState; place: string; onChanged: () => void }) {
  const { run, fresh } = useUi();
  const role = chat?.checker ? "Prüfer" : "Konstrukteur";
  const choose = (model: string) => chat && void run(() => setChat(chat.id, { case: "model", value: model }), "").then(onChanged);
  return (
    <>
      <div className="tbar">
        <label className="tlab">
          <span className="pdot" />
          <select aria-label="Model" disabled={!fresh || !chat || chat.status === "WORKING"} value={chat?.model ?? MODELS[0]} onChange={(event) => choose(event.target.value)}>
            {MODELS.map((model) => <option key={model} value={model}>{model}</option>)}
          </select>
        </label>
        <span className="spacer" />
      </div>
      <div className="termstatus">
        {[chat?.model ?? "—", chat ? role : "—", `Claude subscription: ${LOGIN_LABEL[ai.login]}`, place].join(" · ")}
      </div>
    </>
  );
}

interface TerminalProps {
  chat: AiChat | undefined;
  ai: AiState;
  place: string;
  /** Changes with everything a session writes: its own lines and the lines of the door. */
  version: string;
  onChanged: () => void;
}

/** The conversation of the open session, the line to write in, and the bar under it. Files
 *  dropped anywhere on it become attachments. */
function Terminal({ chat, ai, place, version, onChanged }: TerminalProps) {
  const { run } = useUi();
  const [dropping, setDropping] = useState(false);
  const { refused, offer, dismiss } = useOffered(chat, onChanged);
  const transcript = useLoaded(() => (chat ? loadTranscript(chat.id, LINES_PER_QUERY) : Promise.resolve(null)), [chat?.id, version]);
  const pending = transcript?.pending ?? [];
  const onDrop = (event: DragEvent) => {
    setDropping(false);
    if (event.dataTransfer.files.length === 0) return;
    event.preventDefault();
    offer([...event.dataTransfer.files]);
  };
  const onDragOver = (event: DragEvent) => {
    if (![...event.dataTransfer.types].includes("Files")) return;
    event.preventDefault();
    setDropping(true);
  };
  const remove = (name: string) => chat && void run(() => removeAttachment(chat.id, name), "").then(onChanged);
  return (
    <div className={dropping ? "term drop" : "term"} onDragOver={onDragOver} onDragLeave={() => setDropping(false)} onDrop={onDrop}>
      <Log chat={chat} transcript={transcript} />
      <Chips chatId={chat?.id ?? ""} pending={pending} refused={refused} onRemove={remove} onDismiss={dismiss} />
      <InputLine chat={chat} hasPending={pending.length > 0} onOffer={offer} onChanged={onChanged} />
      {ai.login !== "SIGNED_IN" && ai.loginDetail && <div className="termwhy" role="status">{ai.loginDetail}</div>}
      <Bar chat={chat} ai={ai} place={place} onChanged={onChanged} />
    </div>
  );
}

/** The sessions and the terminal for the revision that is active in FreeCAD. */
function AiTab({ revision, ai }: { revision: RevisionRef; ai: AiState }) {
  const { run } = useUi();
  const projectsVersion = useDarkcadStore((s) => s.projectsVersion);
  const [asked, setAsked] = useState(0);
  const [current, setCurrent] = useState("");
  const again = () => setAsked((before) => before + 1);
  const chats = useLoaded(() => loadChats(revision), [revision.project, revision.revision, ai.chatsVersion, asked]) ?? [];
  // The chosen session, else the one changed last.
  const chat = chats.find((one) => one.id === current) ?? chats[0];
  const create = async (checker: boolean) => {
    const made = await createChat(revision, checker).catch(() => null);
    if (made?.accepted) setCurrent(made.result);
    else await run(() => Promise.resolve(made ?? { accepted: false, text: "Not sent", result: "", versionConflict: false }));
    again();
  };
  return (
    <section className="pane ai" role="tabpanel">
      <Sessions chats={chats} current={chat?.id ?? ""} onOpen={setCurrent} onCreate={(checker) => void create(checker)} onChanged={again} />
      <Terminal
        chat={chat}
        ai={ai}
        place={`Project ${revision.project} · Rev${revision.revision}.0`}
        version={`${ai.chatsVersion}/${projectsVersion}/${asked}`}
        onChanged={again}
      />
    </section>
  );
}

function Window() {
  // Held for the whole life of the window: everything it shows follows these topics.
  useTopic(TopicId.DARKCAD_STATUS);
  useTopic(TopicId.DARKCAD_PROJECTS);
  useTopic(TopicId.DARKCAD_CONNECTION);
  useTopic(TopicId.DARKCAD_AI);
  const ai = useDarkcadStore((s) => s.ai);
  const active = useDarkcadStore((s) => s.connection.active);
  return (
    <div className="dc-ai v8-app">
      <div className="win">
        <header className="whead">
          <b className="wtitle">✦ DarkCAD AI</b>
          <span className="spacer" />
          <span className="tiny">Claude Code {ai.programVersion} · {LOGIN_LABEL[ai.login]}</span>
          <button type="button" className="button quiet smallbtn" onClick={() => window.close()}>Close</button>
        </header>
        {active ? (
          <AiTab revision={active} ai={ai} />
        ) : (
          <section className="pane ai" role="tabpanel">
            <div className="term"><div className="termlog"><div className="tl sys">Open a project first: “In FreeCAD öffnen” in DarkCAD.</div></div></div>
          </section>
        )}
      </div>
    </div>
  );
}

/** The window "✦ DarkCAD AI": a page of the same app, opened by the button of the same name. */
export function AiWindow() {
  return (
    <UiProvider>
      <Window />
    </UiProvider>
  );
}
