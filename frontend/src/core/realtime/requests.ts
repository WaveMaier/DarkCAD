import { create, fromBinary, toBinary } from "@bufbuild/protobuf";
import {
  CommandRejectReason,
  CommandRequestSchema,
  CommandResponseSchema,
  CommandStatus,
} from "../generated/darkbot/control/v1/commands_pb";
import type { ProjectId } from "../generated/darkbot/control/v1/topics_pb";
import { csrfHeader } from "./session";

// What the interface sends beside the one WebSocket: commands, queries and files. Each is one
// request that an operation of the user has caused. Nothing here repeats itself on a timer.

const PROTOBUF = "application/x-protobuf";
const COMMAND_PATH = "/api/v1/command";
const QUERY_PATH = "/api/v1/query";
/** The routes files travel on: the files of a project, and the attachments of a conversation. */
export type FileRoute = "file" | "attachment";

/** The gateway answered, and refused: a session that has ended, a body it does not take. */
class Refused extends Error {
  constructor(readonly status: number) {
    super(`HTTP_${status}`);
  }
}

/** What the core made of a command. `text` is its plain text for the user, in both cases. */
export interface CommandResult {
  accepted: boolean;
  text: string;
  /** What is new after an accepted command: a version or a name. */
  result: string;
  /** Refused because the version the command had seen is old. */
  versionConflict: boolean;
}

async function post(path: string, body: Uint8Array | Blob, contentType: string): Promise<Uint8Array> {
  const response = await fetch(path, {
    method: "POST",
    credentials: "same-origin",
    cache: "no-store",
    headers: { "Content-Type": contentType, ...csrfHeader() },
    body: body instanceof Blob ? body : body.slice().buffer,
  });
  if (!response.ok) throw new Refused(response.status);
  return new Uint8Array(await response.arrayBuffer());
}

// A request whose answer got lost is sent once more, exactly once. The request id makes that
// harmless: the core answers the same request with the same receipt and runs nothing twice.
async function postOnceMore(path: string, body: Uint8Array | Blob, contentType: string): Promise<Uint8Array> {
  try {
    return await post(path, body, contentType);
  } catch (lost) {
    if (lost instanceof Refused) throw lost;
    return post(path, body, contentType);
  }
}

function resultOf(answer: Uint8Array): CommandResult {
  const response = fromBinary(CommandResponseSchema, answer);
  return {
    accepted: response.status === CommandStatus.ACCEPTED,
    text: response.detail,
    result: response.persisted?.contentVersion ?? "",
    versionConflict: response.rejectReason === CommandRejectReason.VERSION_CONFLICT,
  };
}

/** One id for one operation of the user. */
function newRequestId(): string {
  return crypto.randomUUID();
}

/** Sends one command and returns what the core made of it. */
export async function sendCommand(project: ProjectId, action: string, params: Uint8Array, expected = ""): Promise<CommandResult> {
  const request = create(CommandRequestSchema, {
    project,
    requestId: newRequestId(),
    action,
    params,
    expected: { contentVersion: expected },
    issuedAtUnixNs: BigInt(Date.now()) * 1_000_000n,
  });
  return resultOf(await postOnceMore(COMMAND_PATH, toBinary(CommandRequestSchema, request), PROTOBUF));
}

/** Sends one query, already encoded, and returns the encoded answer. */
export function sendQuery(query: Uint8Array): Promise<Uint8Array> {
  return post(QUERY_PATH, query, PROTOBUF);
}

/** The address of a file, by where it lies and its name, never by a path. */
export function fileUrl(route: FileRoute, place: Record<string, string>): string {
  return `/api/v1/${route}?${new URLSearchParams(place)}`;
}

/** Sends a file to its place and returns what the core made of it. */
export async function sendFile(route: FileRoute, place: Record<string, string>, content: Blob): Promise<CommandResult> {
  const address = fileUrl(route, { ...place, request_id: newRequestId() });
  return resultOf(await postOnceMore(address, content, "application/octet-stream"));
}
