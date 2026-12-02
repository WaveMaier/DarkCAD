import { create, fromBinary, toBinary, type MessageInitShape } from "@bufbuild/protobuf";
import {
  AiAttachmentKind as WireAttachmentKind,
  AiChatCreateParamsSchema,
  AiChatParamsSchema,
  AiChatSetParamsSchema,
  AiChatStatus as WireChatStatus,
  AiItemKind as WireItemKind,
  AiLoginState as WireLoginState,
  AiPromptParamsSchema,
  AiStateSchema,
  ClientParamsSchema,
  ClientState as WireClientState,
  ClientsStateSchema,
  ConnectionStateSchema,
  CreateProjectParamsSchema,
  OutputsState as WireOutputsState,
  ProjectsStateSchema,
  QueryRequestSchema,
  QueryResponseSchema,
  ReportState as WireReportState,
  RevisionParamsSchema,
  Role,
  RuleParamsSchema,
  RuleScopeSchema,
  RulesStateSchema,
  UnlockParamsSchema,
  type AiAttachment as WireAttachment,
  type QueryResponse,
  type RuleList as WireRuleList,
} from "@/core/generated/darkcad/v1/app_pb";
import { CoreStatusSchema, StorageState } from "@/core/generated/darkcad/v1/status_pb";
import { ProjectId, TopicId, fileUrl, sendCommand, sendFile, sendQuery, type CommandResult } from "@/core/realtime";
import type { TopicSubscriptions } from "@/core/realtime/TopicSubscriptions";
import type {
  AiAttachment,
  AiChat,
  AiTranscript,
  ClientState,
  FileArea,
  HistoryPage,
  LoginState,
  OutputsState,
  ProjectList,
  ReportState,
  RevisionDetail,
  RevisionRef,
  RuleList,
  RuleScope,
} from "../model";
import { useDarkcadStore, type StorageStateView } from "../store/darkcadStore";

// The only place that imports generated DarkCAD types: it decodes the topics into the store,
// asks the queries and sends the commands. Everything it hands out is a plain value.

const STORAGE_STATE: Record<StorageState, StorageStateView> = {
  [StorageState.UNSPECIFIED]: "UNKNOWN",
  [StorageState.OK]: "OK",
  [StorageState.MISSING]: "MISSING",
  [StorageState.UNREADABLE]: "UNREADABLE",
};
const CLIENT_STATE: Record<WireClientState, ClientState> = {
  [WireClientState.UNSPECIFIED]: "MISSING",
  [WireClientState.NOT_INSTALLED]: "NOT_INSTALLED",
  [WireClientState.MISSING]: "MISSING",
  [WireClientState.ENTERED]: "ENTERED",
};
const REPORT_STATE: Record<WireReportState, ReportState> = {
  [WireReportState.UNSPECIFIED]: "NONE",
  [WireReportState.NONE]: "NONE",
  [WireReportState.VALID]: "VALID",
  [WireReportState.OUTDATED]: "OUTDATED",
};
const OUTPUTS_STATE: Record<WireOutputsState, OutputsState> = {
  [WireOutputsState.UNSPECIFIED]: "NONE",
  [WireOutputsState.NONE]: "NONE",
  [WireOutputsState.CURRENT]: "CURRENT",
  [WireOutputsState.OUTDATED]: "OUTDATED",
  [WireOutputsState.CHANGED]: "CHANGED",
};

const LOGIN_STATE: Record<WireLoginState, LoginState> = {
  [WireLoginState.UNSPECIFIED]: "UNKNOWN",
  [WireLoginState.SIGNED_IN]: "SIGNED_IN",
  [WireLoginState.NOT_SIGNED_IN]: "NOT_SIGNED_IN",
  [WireLoginState.NOT_SUBSCRIPTION]: "NOT_SUBSCRIPTION",
  [WireLoginState.NOT_INSTALLED]: "NOT_INSTALLED",
  [WireLoginState.UNKNOWN]: "UNKNOWN",
};
const CHAT_STATUS: Record<WireChatStatus, AiChat["status"]> = {
  [WireChatStatus.UNSPECIFIED]: "IDLE",
  [WireChatStatus.IDLE]: "IDLE",
  [WireChatStatus.WORKING]: "WORKING",
  [WireChatStatus.FAILED]: "FAILED",
};
const ATTACHMENT_KIND: Record<WireAttachmentKind, AiAttachment["kind"]> = {
  [WireAttachmentKind.UNSPECIFIED]: "FILE",
  [WireAttachmentKind.IMAGE]: "IMAGE",
  [WireAttachmentKind.TEXT]: "TEXT",
  [WireAttachmentKind.FILE]: "FILE",
};
// The class of a line in the terminal, by its kind (the classes of the window's stylesheet).
const ITEM_LINE: Record<WireItemKind, string> = {
  [WireItemKind.UNSPECIFIED]: "sys",
  [WireItemKind.PROMPT]: "u",
  [WireItemKind.TEXT]: "ai",
  [WireItemKind.TOOL]: "tool",
  [WireItemKind.NOTE]: "sys",
  [WireItemKind.ERROR]: "err",
};

/** Feeds the topics of DarkCAD into the store. Called once at startup, before the connection opens. */
export function startDarkcadAdapter(topics: TopicSubscriptions): void {
  // A payload that cannot be decoded throws here, before the store changes: the realtime layer
  // then reports the topic as failed.
  topics.onState(TopicId.DARKCAD_STATUS, (bytes) => {
    const { storageState } = fromBinary(CoreStatusSchema, bytes);
    // A value only a newer core knows reads as unknown.
    useDarkcadStore.setState({ storageState: STORAGE_STATE[storageState] ?? "UNKNOWN" });
  });
  topics.onState(TopicId.DARKCAD_PROJECTS, (bytes) => {
    useDarkcadStore.setState({ projectsVersion: fromBinary(ProjectsStateSchema, bytes).version });
  });
  topics.onState(TopicId.DARKCAD_RULES, (bytes) => {
    useDarkcadStore.setState({ rulesVersion: fromBinary(RulesStateSchema, bytes).version });
  });
  topics.onState(TopicId.DARKCAD_CONNECTION, (bytes) => {
    const state = fromBinary(ConnectionStateSchema, bytes);
    useDarkcadStore.setState({
      connection: {
        freecadConnected: state.freecadConnected,
        sessions: state.sessions.map((s) => ({
          who: s.who,
          checker: s.role === Role.CHECKER,
          since: Number(s.sinceUnixS),
          project: s.project,
          revision: s.revision,
        })),
        parts: state.parts.map((p) => ({ name: p.name, place: p.place, present: p.present })),
        bridgeAddress: state.bridgeAddress,
        active: state.activeProject > 0 ? { project: state.activeProject, revision: state.activeRevision } : null,
      },
    });
  });
  topics.onState(TopicId.DARKCAD_AI, (bytes) => {
    const state = fromBinary(AiStateSchema, bytes);
    useDarkcadStore.setState({
      ai: {
        login: LOGIN_STATE[state.login] ?? "UNKNOWN",
        loginDetail: state.loginDetail,
        programVersion: state.programVersion,
        running: state.runs.map((run) => run.chatId),
        chatsVersion: state.chatsVersion,
      },
    });
  });
  topics.onState(TopicId.DARKCAD_CLIENTS, (bytes) => {
    const { clients } = fromBinary(ClientsStateSchema, bytes);
    useDarkcadStore.setState({
      clients: clients.map((c) => ({
        key: c.key,
        label: c.label,
        state: CLIENT_STATE[c.state] ?? "MISSING",
        connectedSince: Number(c.connectedSinceUnixS),
      })),
    });
  });
}

// --- queries -------------------------------------------------------------------------------

type Query = MessageInitShape<typeof QueryRequestSchema>["query"];
type Result = QueryResponse["result"];

const NO_ANSWER = "Der Kern hat nicht geantwortet.";

/** Asks one query. Rejects with the plain text of the core if it refuses. */
async function ask(query: Query): Promise<Result> {
  const request = toBinary(QueryRequestSchema, create(QueryRequestSchema, { query }));
  const response = fromBinary(QueryResponseSchema, await sendQuery(request));
  if (response.rejected) throw new Error(response.rejected);
  return response.result;
}

const ruleList = (list: WireRuleList | undefined): RuleList => ({
  rules: list?.rules ?? [],
  version: list?.version ?? "",
  free: list?.free ?? false,
});

function wireScope(scope: RuleScope): MessageInitShape<typeof RuleScopeSchema> {
  if ("rubrik" in scope) return { scope: { case: "rubrik", value: scope.rubrik } };
  if ("drawings" in scope) return { scope: { case: "drawings", value: true } };
  return { scope: { case: "project", value: scope.project } };
}

export async function loadProjects(limit: number): Promise<ProjectList> {
  const answer = await ask({ case: "projects", value: { offset: 0, limit } });
  if (answer.case !== "projects") throw new Error(NO_ANSWER);
  const list = answer.value;
  return {
    total: list.total,
    projects: list.projects.map((p) => ({
      number: p.number,
      rubrik: p.rubrik,
      name: p.name,
      revisions: p.revisions.map((r) => ({
        number: r.number,
        identifier: r.identifier,
        locked: r.locked,
        changed: Number(r.changedUnixS),
      })),
    })),
  };
}

export async function loadRevision(ref: RevisionRef): Promise<RevisionDetail> {
  const answer = await ask({ case: "revision", value: ref });
  if (answer.case !== "revision") throw new Error(NO_ANSWER);
  const d = answer.value;
  const file = (f: { name: string; size: bigint }) => ({ name: f.name, size: Number(f.size) });
  return {
    ref: { project: d.revision?.project ?? ref.project, revision: d.revision?.revision ?? ref.revision },
    identifier: d.identifier,
    rubrik: d.rubrik,
    folder: d.folder,
    locked: d.locked,
    version: d.version,
    report: REPORT_STATE[d.report] ?? "NONE",
    outputsState: OUTPUTS_STATE[d.outputsState] ?? "NONE",
    inputs: d.inputs.map(file),
    model: d.model?.name ? file(d.model) : null,
    outputs: d.outputs.map(file),
    rules: ruleList(d.rules),
    openPoints: d.openPoints.map((p) => ({ ...p })),
    historyEntries: d.historyEntries,
  };
}

export async function loadHistory(ref: RevisionRef, limit: number): Promise<HistoryPage> {
  const answer = await ask({ case: "history", value: { revision: ref, offset: 0, limit } });
  if (answer.case !== "history") throw new Error(NO_ANSWER);
  const page = answer.value;
  return {
    total: page.total,
    entries: page.entries.map((e) => ({ who: e.who, time: Number(e.timeUnixS), kind: e.kind, text: e.text })),
  };
}

export async function loadRules(scope: RuleScope): Promise<RuleList> {
  const answer = await ask({ case: "rules", value: wireScope(scope) });
  if (answer.case !== "rules") throw new Error(NO_ANSWER);
  return ruleList(answer.value);
}

const attachment = (a: WireAttachment): AiAttachment => ({ name: a.name, kind: ATTACHMENT_KIND[a.kind] ?? "FILE", size: Number(a.size) });

/** The sessions of the AI window that belong to a revision, the one changed last first. */
export async function loadChats(ref: RevisionRef): Promise<AiChat[]> {
  const answer = await ask({ case: "aiChats", value: { revision: ref } });
  if (answer.case !== "aiChats") throw new Error(NO_ANSWER);
  return answer.value.chats.map((c) => ({
    id: c.chatId,
    title: c.title,
    checker: c.role === Role.CHECKER,
    status: CHAT_STATUS[c.status] ?? "IDLE",
    updated: Number(c.updatedUnixS),
    model: c.model,
  }));
}

export async function loadTranscript(chatId: string, limit: number): Promise<AiTranscript> {
  const answer = await ask({ case: "aiTranscript", value: { chatId, offset: 0, limit } });
  if (answer.case !== "aiTranscript") throw new Error(NO_ANSWER);
  return {
    total: answer.value.total,
    pending: answer.value.pending.map(attachment),
    items: answer.value.items.map((i) => ({
      line: ITEM_LINE[i.kind] ?? "sys",
      text: i.text,
      attachments: i.attachments.map(attachment),
    })),
  };
}

// --- commands ------------------------------------------------------------------------------

const command = (action: string, params: Uint8Array, expected = "") => sendCommand(ProjectId.DARKCAD, action, params, expected);
const revisionParams = (ref: RevisionRef | null) =>
  toBinary(RevisionParamsSchema, create(RevisionParamsSchema, ref === null ? {} : { revision: ref }));

export function createProject(rubrik: string, name: string): Promise<CommandResult> {
  return command("darkcad.project.create", toBinary(CreateProjectParamsSchema, create(CreateProjectParamsSchema, { rubrik, name })));
}

export function createRevision(from: RevisionRef): Promise<CommandResult> {
  return command("darkcad.revision.create", revisionParams(from));
}

/** One change of a rule file: add a rule, change one or delete one. */
export type RuleEdit = { kind: "add"; text: string } | { kind: "change"; number: number; text: string } | { kind: "delete"; number: number };

export function editRule(scope: RuleScope, edit: RuleEdit, seenVersion: string): Promise<CommandResult> {
  const params = create(RuleParamsSchema, {
    scope: wireScope(scope),
    number: "number" in edit ? edit.number : 0,
    text: "text" in edit ? edit.text : "",
  });
  return command(`darkcad.rule.${edit.kind}`, toBinary(RuleParamsSchema, params), seenVersion);
}

export function openInFreecad(ref: RevisionRef): Promise<CommandResult> {
  return command("darkcad.freecad.open", revisionParams(ref));
}

/** Starts FreeCAD if needed and checks the connection. With a revision: also that it is open. */
export function connectFreecad(ref: RevisionRef | null): Promise<CommandResult> {
  return command("darkcad.freecad.connect", revisionParams(ref));
}

export function lockRevision(ref: RevisionRef, seenVersion: string): Promise<CommandResult> {
  return command("darkcad.revision.lock", revisionParams(ref), seenVersion);
}

export function unlockRevision(ref: RevisionRef, user: string, password: string, seenVersion: string): Promise<CommandResult> {
  const params = create(UnlockParamsSchema, { revision: ref, user, password });
  return command("darkcad.revision.unlock", toBinary(UnlockParamsSchema, params), seenVersion);
}

export function enterClient(key: string): Promise<CommandResult> {
  return command("darkcad.client.enter", toBinary(ClientParamsSchema, create(ClientParamsSchema, { key })));
}

/** A new session of the AI window for a revision, with the role it keeps. The result is its id. */
export function createChat(ref: RevisionRef, checker: boolean): Promise<CommandResult> {
  const params = create(AiChatCreateParamsSchema, { revision: ref, role: checker ? Role.CHECKER : Role.CONSTRUCTOR });
  return command("darkcad.ai.chat.create", toBinary(AiChatCreateParamsSchema, params));
}

/** One change of a session: its title, its model, or putting it away. */
export type ChatChange = { case: "title"; value: string } | { case: "model"; value: string } | { case: "archived"; value: true };

export function setChat(chatId: string, change: ChatChange): Promise<CommandResult> {
  return command("darkcad.ai.chat.set", toBinary(AiChatSetParamsSchema, create(AiChatSetParamsSchema, { chatId, change })));
}

export function sendPrompt(chatId: string, text: string): Promise<CommandResult> {
  return command("darkcad.ai.prompt", toBinary(AiPromptParamsSchema, create(AiPromptParamsSchema, { chatId, text })));
}

const chatParams = (chatId: string, attachmentName = "") =>
  toBinary(AiChatParamsSchema, create(AiChatParamsSchema, { chatId, attachment: attachmentName }));

export function stopRun(chatId: string): Promise<CommandResult> {
  return command("darkcad.ai.stop", chatParams(chatId));
}

export function removeAttachment(chatId: string, name: string): Promise<CommandResult> {
  return command("darkcad.ai.attachment.remove", chatParams(chatId, name));
}

/** Starts the sign-in or the sign-out of Claude Code itself. DarkCAD has no sign-in window. */
export function sign(direction: "login" | "logout"): Promise<CommandResult> {
  return command(`darkcad.ai.${direction}`, new Uint8Array());
}

// --- files ---------------------------------------------------------------------------------

const place = (ref: RevisionRef) => ({ project: String(ref.project), revision: String(ref.revision) });

/** Where the interface reads a file of a revision from, for the preview. */
export function fileAddress(ref: RevisionRef, area: FileArea, name: string): string {
  return fileUrl("file", { ...place(ref), area, name });
}

// The largest file the interface adds. The gateway and the core hold the same limit.
const MAX_ADDED_BYTES = 20 * 1024 * 1024;

/** Puts a file into Inputs/ of a revision. */
export async function addInput(ref: RevisionRef, file: File): Promise<CommandResult> {
  if (file.size > MAX_ADDED_BYTES) {
    const text = `${file.name} ist größer als 20 MB. Größere Dateien bitte direkt in den Ordner Inputs der Revision legen.`;
    return { accepted: false, text, result: "", versionConflict: false };
  }
  return sendFile("file", { ...place(ref), name: file.name }, file);
}

/** Where the window reads a picture of a conversation from. */
export function attachmentAddress(chatId: string, name: string): string {
  return fileUrl("attachment", { session: chatId, name });
}

/** Takes a file for the next message of a session. */
export async function addAttachment(chatId: string, file: File): Promise<CommandResult> {
  if (file.size > MAX_ADDED_BYTES) return { accepted: false, text: "Größer als 20 MB", result: "", versionConflict: false };
  return sendFile("attachment", { session: chatId, name: file.name }, file);
}
