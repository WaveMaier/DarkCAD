import { beforeEach, describe, expect, it } from "vitest";
import { TopicId } from "@/core/realtime";
import { subscriptionHarness } from "@/core/realtime/testHarness";
import golden from "../../../../../protocol/golden/golden.json";
import { useDarkcadStore } from "../store/darkcadStore";
import { startDarkcadAdapter } from "./darkcadAdapter";

// darkcad.v1.CoreStatus as bytes on the wire. The first is the golden payload of the contract
// (protocol/golden/golden.json, core_status): core_version "0.1.0", storage_state OK.
const OK = Uint8Array.from(golden.core_status.bytes_hex.match(/../g) ?? [], (pair) => parseInt(pair, 16));
// core_version "0.2.0", storage_state MISSING.
const MISSING = Uint8Array.of(0x0a, 0x05, 0x30, 0x2e, 0x32, 0x2e, 0x30, 0x10, 0x02);
// storage_state UNREADABLE.
const UNREADABLE = Uint8Array.of(0x10, 0x03);
// core_version "0.2.0" and no storage_state.
const NO_STORAGE_STATE = Uint8Array.of(0x0a, 0x05, 0x30, 0x2e, 0x32, 0x2e, 0x30);
// storage_state 9, a number the contract of this interface does not have.
const NEWER_STORAGE_STATE = Uint8Array.of(0x10, 0x09);
// A string field that announces five bytes and ends.
const TRUNCATED = Uint8Array.of(0x0a, 0x05);

const TOPIC = TopicId.DARKCAD_STATUS;
const storage = () => useDarkcadStore.getState().storageState;

/** The adapter on a subscribed topic, as after startup: connected, subscription accepted. */
function subscribed() {
  const h = subscriptionHarness(TOPIC);
  startDarkcadAdapter(h.topics);
  h.topics.acquire(TOPIC);
  h.open();
  h.ack();
  return h;
}

beforeEach(() => useDarkcadStore.setState(useDarkcadStore.getInitialState(), true));

describe("the topic darkcad.status in the store", () => {
  it("knows nothing about the storage folder before the first state", () => {
    const h = subscribed();
    expect(storage()).toBe("UNKNOWN");
    expect(h.topics.statusOf(TOPIC)).toBe("SUBSCRIBING");
  });
  it("decodes the storage state of every CoreStatus payload into the store", () => {
    const h = subscribed();
    h.state(1n, { payload: OK });
    expect(storage()).toBe("OK");
    h.state(2n, { payload: MISSING });
    expect(storage()).toBe("MISSING");
    h.state(3n, { payload: UNREADABLE });
    expect(storage()).toBe("UNREADABLE");
    expect(h.topics.statusOf(TOPIC)).toBe("LIVE");
  });
  it("reads a payload without a storage state, or with one it does not know, as unknown", () => {
    const h = subscribed();
    h.state(1n, { payload: OK });
    h.state(2n, { payload: NO_STORAGE_STATE });
    expect(storage()).toBe("UNKNOWN");
    h.state(3n, { payload: OK });
    h.state(4n, { payload: NEWER_STORAGE_STATE });
    expect(storage()).toBe("UNKNOWN");
    expect(h.topics.statusOf(TOPIC)).toBe("LIVE");
  });
  it("ignores an older (generation, seq) and applies a newer one", () => {
    const h = subscribed();
    h.state(3n, { generation: 7n, payload: OK });
    h.state(2n, { generation: 7n, payload: MISSING });
    h.state(9n, { generation: 6n, payload: MISSING });
    expect(storage()).toBe("OK");
    h.state(1n, { generation: 8n, payload: MISSING });
    expect(storage()).toBe("MISSING");
  });
  it("applies nothing of a payload it cannot decode, and the realtime layer reports the topic as failed", () => {
    const h = subscribed();
    h.state(1n, { payload: MISSING });
    h.state(2n, { payload: TRUNCATED });
    expect(storage()).toBe("MISSING");
    expect([h.topics.statusOf(TOPIC), h.topics.reasonOf(TOPIC)]).toEqual(["UNAVAILABLE", "STATE_SCHEMA_INVALID_OR_ADAPTER_FAILED"]);
  });
});
