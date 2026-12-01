// @vitest-environment happy-dom
import { act } from "react";
import { createRoot, type Root } from "react-dom/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { TopicId, type ConnectionStatus, type TopicStatus } from "@/core/realtime";
import { useDarkcadStore } from "../store/darkcadStore";
import { CoreStateHint } from "./CoreStateHint";

// The transport is scripted: the connection status is set by the test, the topic status through the store.
const transport = vi.hoisted(() => ({ connection: "OPEN" as ConnectionStatus, held: [] as TopicId[] }));
vi.mock("@/core/realtime/useRealtimeStatus", () => ({ useRealtimeStatus: () => transport.connection }));
vi.mock("@/core/realtime/hooks", () => ({ useTopic: (topic: TopicId) => { transport.held.push(topic); } }));

Object.assign(globalThis, { IS_REACT_ACT_ENVIRONMENT: true });

let host: HTMLElement;
let root: Root;
const setTopic = (status: TopicStatus) => useDarkcadStore.getState().setCoreStatusTopic(status, "");
const hint = () => host.querySelector("[role=status]")?.textContent ?? null;

function show(connection: ConnectionStatus, topic: TopicStatus) {
  transport.connection = connection;
  setTopic(topic);
  act(() => root.render(<CoreStateHint />));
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
  it("says that the connection is down, whatever the last topic status was", () => {
    expect(show("STALE", "LIVE")).toBe("Keine Verbindung zum Kern.");
    expect(show("CONNECTING", "STALE")).toBe("Keine Verbindung zum Kern.");
  });
  it("says that the source is detached", () => {
    expect(show("OPEN", "DETACHED")).toBe("Quelle getrennt.");
  });
  it("says that the state is stale", () => {
    expect(show("OPEN", "STALE")).toBe("Zustand veraltet.");
  });
  it("is hidden while a fresh state is there", () => {
    expect(show("OPEN", "LIVE")).toBeNull();
    expect(host.textContent).toBe("");
  });
  it("stays until the first state arrived and follows every pushed change", () => {
    expect(show("OPEN", "SUBSCRIBING")).toBe("Keine Verbindung zum Kern.");
    act(() => setTopic("LIVE"));
    expect(hint()).toBeNull();
    act(() => setTopic("DETACHED"));
    expect(hint()).toBe("Quelle getrennt.");
  });
  it("holds the subscription of the status topic while it is shown", () => {
    show("OPEN", "LIVE");
    expect(transport.held).toContain(TopicId.DARKCAD_STATUS);
  });
});
