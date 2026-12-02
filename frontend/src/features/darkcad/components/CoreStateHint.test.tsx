// @vitest-environment happy-dom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { TopicId, type ConnectionStatus, type TopicStatus } from "@/core/realtime";
import { useDarkcadStore, type StorageStateView } from "../store/darkcadStore";
import { CoreStateHint } from "./CoreStateHint";

// The transport is scripted: the test sets what the connection and the topic report. What the
// core reported goes through the store, as the adapter writes it.
const transport = vi.hoisted(() => ({
  connection: "OPEN" as ConnectionStatus,
  topic: "LIVE" as TopicStatus,
  reason: "",
  held: [] as TopicId[],
}));
vi.mock("@/core/realtime/useRealtimeStatus", () => ({ useRealtimeStatus: () => transport.connection }));
vi.mock("@/core/realtime/hooks", () => ({
  useTopic: (topic: TopicId) => { transport.held.push(topic); return transport.topic; },
  useTopicReason: () => transport.reason,
}));

Object.assign(globalThis, { IS_REACT_ACT_ENVIRONMENT: true });

const NO_CONNECTION = "Keine Verbindung zum Kern.";
const SOURCE_DETACHED = "Quelle getrennt.";
const STATE_STALE = "Zustand veraltet.";
const STORAGE_MISSING = "Die Ablage fehlt.";
const STORAGE_UNREADABLE = "Die Ablage ist nicht lesbar.";

let host: HTMLElement;
let root: Root;
const report = (storageState: StorageStateView) => useDarkcadStore.setState({ storageState });
const hint = () => host.querySelector("[role=status]")?.textContent ?? null;

/** The hint for one situation. Left out: an open connection, a fresh state, a storage folder that is there. */
function show(situation: { connection?: ConnectionStatus; topic?: TopicStatus; reason?: string; storage?: StorageStateView }) {
  const { connection = "OPEN", topic = "LIVE", reason = "", storage = "OK" } = situation;
  Object.assign(transport, { connection, topic, reason });
  act(() => {
    report(storage);
    root.render(<CoreStateHint />);
  });
  return hint();
}

beforeEach(() => {
  transport.held = [];
  host = document.body.appendChild(document.createElement("div"));
  root = createRoot(host);
});
afterEach(() => {
  act(() => root.unmount());
  host.remove();
  useDarkcadStore.setState(useDarkcadStore.getInitialState(), true);
});

describe("hint line for the state of the core", () => {
  it("says that the connection is down, whatever the topic and the core last reported", () => {
    expect(show({ connection: "STALE", storage: "MISSING" })).toBe(NO_CONNECTION);
    expect(show({ connection: "CONNECTING", topic: "STALE" })).toBe(NO_CONNECTION);
    expect(show({ connection: "HANDSHAKE", topic: "DETACHED" })).toBe(NO_CONNECTION);
    expect(show({ connection: "BLOCKED", topic: "UNAVAILABLE", reason: "SCHEMA_INVALID:NOT_OFFERED" })).toBe(NO_CONNECTION);
  });
  it("says that the source is detached, whatever it last reported", () => {
    expect(show({ topic: "DETACHED", reason: "SOURCE_DETACHED" })).toBe(SOURCE_DETACHED);
    expect(show({ topic: "DETACHED", reason: "SOURCE_DETACHED", storage: "MISSING" })).toBe(SOURCE_DETACHED);
  });
  it("says that the state is stale, whatever the core last reported", () => {
    expect(show({ topic: "STALE", reason: "SOURCE_STALE" })).toBe(STATE_STALE);
    expect(show({ topic: "STALE", reason: "WATERMARK_AHEAD", storage: "UNREADABLE" })).toBe(STATE_STALE);
  });
  it("shows an open connection as not connected to the core until the first state arrived", () => {
    expect(show({ topic: "IDLE", storage: "UNKNOWN" })).toBe(NO_CONNECTION);
    expect(show({ topic: "SUBSCRIBING", storage: "UNKNOWN" })).toBe(NO_CONNECTION);
    expect(show({ topic: "SUBSCRIBING", storage: "MISSING" })).toBe(NO_CONNECTION);
  });
  it("names a topic that failed on an open connection, with the reason the realtime layer gives", () => {
    expect(show({ topic: "UNAVAILABLE", reason: "SCHEMA_INVALID:PAYLOAD_TYPE_MISMATCH" }))
      .toBe("Zustand nicht verfügbar (SCHEMA_INVALID:PAYLOAD_TYPE_MISMATCH).");
    expect(show({ topic: "UNAVAILABLE", reason: "FRAME_TOO_LARGE state too large", storage: "MISSING" }))
      .toBe("Zustand nicht verfügbar (FRAME_TOO_LARGE state too large).");
    expect(show({ topic: "ERROR", reason: "WATERMARK_AHEAD:RETRY_CAP", storage: "UNREADABLE" }))
      .toBe("Zustand nicht verfügbar (WATERMARK_AHEAD:RETRY_CAP).");
  });
  it("names a failed topic also when the realtime layer gives no reason", () => {
    expect(show({ topic: "UNAVAILABLE" })).toBe("Zustand nicht verfügbar.");
  });
  it("tells what a fresh state says about the storage folder", () => {
    expect(show({ storage: "MISSING" })).toBe(STORAGE_MISSING);
    expect(show({ storage: "UNREADABLE" })).toBe(STORAGE_UNREADABLE);
    expect(show({ storage: "UNKNOWN" })).toBe("Zustand der Ablage unbekannt.");
  });
  it("shows nothing while the state is fresh and the storage folder is there", () => {
    expect(show({ storage: "MISSING" })).toBe(STORAGE_MISSING);
    expect(show({ storage: "OK" })).toBeNull();
    expect(host.textContent).toBe("");
  });
  it("follows every report of the core without being rendered anew", () => {
    expect(show({ storage: "MISSING" })).toBe(STORAGE_MISSING);
    act(() => report("OK"));
    expect(hint()).toBeNull();
    act(() => report("UNREADABLE"));
    expect(hint()).toBe(STORAGE_UNREADABLE);
  });
  it("holds the subscription of the status topic while it is shown", () => {
    show({});
    expect(transport.held).toContain(TopicId.DARKCAD_STATUS);
  });
});
