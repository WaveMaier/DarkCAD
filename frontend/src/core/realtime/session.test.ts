// @vitest-environment happy-dom
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { create, fromBinary, toBinary, type MessageInitShape } from "@bufbuild/protobuf";
import { ClientMessageSchema, ServerMessageSchema, WelcomeStatus } from "../generated/darkbot/control/v1/stream_pb";

const fetchMock = vi.fn<typeof fetch>();

/** A WebSocket the test drives by hand: it records what the client sends. */
class ScriptedSocket {
  static readonly OPEN = 1;
  static opened: ScriptedSocket[] = [];
  readyState = 0;
  binaryType = "";
  sent: Uint8Array[] = [];
  onopen: (() => void) | null = null;
  onmessage: ((ev: { data: unknown }) => void) | null = null;
  onclose: (() => void) | null = null;
  constructor(readonly url: string) { ScriptedSocket.opened.push(this); }
  send(bytes: Uint8Array) { this.sent.push(bytes); }
  close() { this.readyState = 3; this.onclose?.(); }
  open() { this.readyState = ScriptedSocket.OPEN; this.onopen?.(); }
  receive(msg: MessageInitShape<typeof ServerMessageSchema>["msg"]) {
    this.onmessage?.({ data: toBinary(ServerMessageSchema, create(ServerMessageSchema, { msg })).buffer });
  }
}

/** Loads the modules afresh as a window opened at `url` would. */
function openWindowAt(url: string) {
  window.history.replaceState(null, "", url);
  vi.resetModules();
}

beforeEach(() => {
  ScriptedSocket.opened = [];
  fetchMock.mockReset().mockImplementation(async () => new Response(null, { status: 204 }));
  vi.stubGlobal("fetch", fetchMock);
  vi.stubGlobal("WebSocket", ScriptedSocket);
});
afterEach(() => vi.unstubAllGlobals());

describe("session bootstrap with the app secret", () => {
  it("takes the secret from the URL fragment, removes it from the address bar and sends it on the session request", async () => {
    openWindowAt("/?view=1#secret=s3cr3t-Value_1");
    const { openSession } = await import("./session");
    expect(window.location.hash).toBe("");
    expect(window.location.pathname + window.location.search).toBe("/?view=1");
    await openSession();
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(fetchMock).toHaveBeenCalledWith("/api/v1/session", {
      method: "GET",
      credentials: "same-origin",
      cache: "no-store",
      headers: { "X-App-Secret": "s3cr3t-Value_1" },
    });
  });
  it("keeps the secret in memory only, also after it was sent", async () => {
    openWindowAt("/#secret=s3cr3t-Value_2");
    // Imported by name: a bare import("./session") counts for knip as a use of every export.
    const { openSession } = await import("./session");
    await openSession();
    expect(window.location.href).not.toContain("s3cr3t-Value_2");
    expect([window.sessionStorage.length, window.localStorage.length, document.cookie]).toEqual([0, 0, ""]);
  });
  it("sends no secret header from a window opened without one, and leaves its fragment alone", async () => {
    openWindowAt("/#other");
    const { openSession } = await import("./session");
    expect(window.location.hash).toBe("#other");
    await openSession();
    expect(fetchMock.mock.calls[0]?.[1]?.headers).toBeUndefined();
  });
  it("rejects when the gateway refuses the session", async () => {
    openWindowAt("/");
    fetchMock.mockImplementation(async () => new Response(null, { status: 401 }));
    const { openSession } = await import("./session");
    await expect(openSession()).rejects.toThrow("SESSION_HTTP_401");
  });
});

describe("connection startup", () => {
  it("asks for the session first, then opens the one WebSocket and says Hello", async () => {
    openWindowAt("/#secret=s3cr3t-Value_3");
    const { GatewayConnection } = await import("./GatewayConnection");
    const { PROTOCOL_MAJOR, SCHEMA_ID } = await import("./schemaId");
    const conn = new GatewayConnection();
    conn.connect();
    expect(ScriptedSocket.opened).toHaveLength(0);
    await vi.waitFor(() => expect(ScriptedSocket.opened).toHaveLength(1));
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const socket = ScriptedSocket.opened[0]!;
    expect(socket.url).toBe(`ws://${window.location.host}/ws/v1/gateway`);
    expect(socket.sent).toHaveLength(0);

    socket.open();
    expect(socket.sent).toHaveLength(1);
    const hello = fromBinary(ClientMessageSchema, socket.sent[0]!).msg;
    expect(hello.case).toBe("hello");
    expect(hello.value).toMatchObject({ protocolMajor: PROTOCOL_MAJOR, schemaId: SCHEMA_ID });
    expect(SCHEMA_ID).toMatch(/^[0-9a-f]{64}$/);
    expect(conn.getInfo().status).toBe("HANDSHAKE");

    socket.receive({ case: "welcome", value: { status: WelcomeStatus.ACCEPTED, protocolMajor: PROTOCOL_MAJOR, connectionId: "c-1" } });
    expect(conn.getInfo()).toMatchObject({ status: "OPEN", connectionId: "c-1" });
    conn.close();
  });
  it("opens no WebSocket while the gateway refuses the session", async () => {
    openWindowAt("/");
    fetchMock.mockImplementation(async () => new Response(null, { status: 403 }));
    const { GatewayConnection } = await import("./GatewayConnection");
    const conn = new GatewayConnection();
    conn.connect();
    await vi.waitFor(() => expect(conn.getInfo()).toMatchObject({ status: "STALE", reason: "SESSION_BOOTSTRAP_FAILED" }));
    expect(ScriptedSocket.opened).toHaveLength(0);
    conn.close();
  });
});
