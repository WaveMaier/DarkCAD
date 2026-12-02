// What the interface shows, as plain values. The adapter turns the contract into these types;
// the store and the components know nothing else.

/** The Rubriken in the order of the template. The name is also the name of the folder. */
export const RUBRIKEN = ["Coverplate", "Blech", "Abschirmkäfig", "Housing", "Others"] as const;

export interface RevisionRef {
  project: number;
  /** 0 means the latest revision of the project. */
  revision: number;
}

interface RevisionRow {
  number: number;
  identifier: string;
  locked: boolean;
  /** Seconds since 1970. */
  changed: number;
}

export interface ProjectRow {
  number: number;
  rubrik: string;
  name: string;
  revisions: RevisionRow[];
}

export interface ProjectList {
  projects: ProjectRow[];
  total: number;
}

export interface FileRow {
  name: string;
  size: number;
}

export type ReportState = "NONE" | "VALID" | "OUTDATED";
export type OutputsState = "NONE" | "CURRENT" | "OUTDATED" | "CHANGED";

/** A point of the report that is not fulfilled or not checkable. */
interface ReportPoint {
  rules: string;
  number: number;
  rule: string;
  result: string;
  reason: string;
  measured: string;
}

export interface RuleList {
  rules: string[];
  version: string;
  /** A Rubrik without rules: open design. */
  free: boolean;
}

export interface RevisionDetail {
  ref: RevisionRef;
  identifier: string;
  rubrik: string;
  folder: string;
  locked: boolean;
  version: string;
  report: ReportState;
  outputsState: OutputsState;
  inputs: FileRow[];
  model: FileRow | null;
  outputs: FileRow[];
  rules: RuleList;
  openPoints: ReportPoint[];
  historyEntries: number;
}

export interface HistoryEntry {
  who: string;
  time: number;
  kind: string;
  text: string;
}

export interface HistoryPage {
  entries: HistoryEntry[];
  total: number;
}

/** Whom a rule file is for: a Rubrik, all projects (drawings) or one revision. */
export type RuleScope = { rubrik: string } | { drawings: true } | { project: RevisionRef };

interface AiSession {
  who: string;
  checker: boolean;
  since: number;
  project: number;
  revision: number;
}

interface McpPart {
  name: string;
  place: string;
  present: boolean;
}

export interface Connection {
  freecadConnected: boolean;
  sessions: AiSession[];
  parts: McpPart[];
  bridgeAddress: string;
  /** The revision that is active in FreeCAD; null without one. */
  active: RevisionRef | null;
}

export type LoginState = "SIGNED_IN" | "NOT_SIGNED_IN" | "NOT_SUBSCRIPTION" | "NOT_INSTALLED" | "UNKNOWN";

/** What is pushed about the AI window. */
export interface AiState {
  login: LoginState;
  loginDetail: string;
  programVersion: string;
  /** The sessions in which a run is under way. */
  running: string[];
  /** Changes whenever a session or its conversation changes. */
  chatsVersion: string;
}

/** A session of the AI window. It belongs to one revision and has one role. */
export interface AiChat {
  id: string;
  title: string;
  checker: boolean;
  status: "IDLE" | "WORKING" | "FAILED";
  updated: number;
  model: string;
}

export interface AiAttachment {
  name: string;
  kind: "IMAGE" | "TEXT" | "FILE";
  size: number;
}

/** One line of a conversation. `line` is its class in the terminal. */
interface AiItem {
  line: string;
  text: string;
  attachments: AiAttachment[];
}

export interface AiTranscript {
  items: AiItem[];
  total: number;
  /** The attachments that go with the next message. */
  pending: AiAttachment[];
}

export type ClientState = "NOT_INSTALLED" | "MISSING" | "ENTERED";

export interface AiClient {
  key: string;
  label: string;
  state: ClientState;
  /** Seconds since 1970; 0 when the AI is not connected. */
  connectedSince: number;
}

/** The areas of a revision a file is shown from. */
export type FileArea = "inputs" | "freecad" | "outputs";

/** The name a project gets: the rule of the template, the same one the core applies. */
export function cleanName(input: string): string {
  return input
    .trim()
    .replace(/[\s_]+/g, "-")
    .replace(/[\\/:*?"<>|]/g, "")
    .replace(/-+/g, "-")
    .replace(/^-|-$/g, "");
}

const pad = (n: number) => String(n).padStart(2, "0");

/** "01.12.2026 10:42" */
export function dateText(unixSeconds: number): string {
  const d = new Date(unixSeconds * 1000);
  return `${pad(d.getDate())}.${pad(d.getMonth() + 1)}.${d.getFullYear()} ${timeText(unixSeconds)}`;
}

/** "10:42" */
export function timeText(unixSeconds: number): string {
  const d = new Date(unixSeconds * 1000);
  return `${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

/** "12 KB" or "1,4 MB" */
export function sizeText(bytes: number): string {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / 1048576).toFixed(1).replace(".", ",")} MB`;
}

export function extensionOf(name: string): string {
  return (/\.([^.]+)$/.exec(name)?.[1] ?? "").toLowerCase();
}

function field(text: string, name: string): string {
  try {
    const value = (JSON.parse(text) as Record<string, unknown>)[name];
    return typeof value === "string" ? value : "";
  } catch {
    return "";
  }
}

// What an entry of the history says in one line, by its kind. An entry in plain text is shown
// as it is; the others carry data for the proof, and the line says what happened.
// The kinds are the words the history files carry.
const HISTORY_LINES: Record<string, (text: string) => string> = {
  Aufruf: (text) => `Werkzeug: ${field(text, "werkzeug")}`,
  Python: (text) => `Python ausgeführt:\n${text}`,
  Ablehnung: (text) => `Abgelehnt: ${text}`,
  Verstoß: (text) => `Verstoß: ${text}`,
  Herkunft: () => "Revision angelegt.",
  Prüfbericht: () => "Prüfbericht abgegeben.",
  "CAD Lock": () => "CAD Lock: Ausgaben erzeugt, Revision gesperrt.",
  Entsperrt: (text) => `Entsperrt von ${field(text, "benutzer")}.`,
  Anhang: (text) => `Anhang: ${field(text, "name")}`,
  Fehler: (text) => `Fehler: ${text}`,
};

export function historyLine(entry: HistoryEntry): string {
  return HISTORY_LINES[entry.kind]?.(entry.text) ?? entry.text;
}
