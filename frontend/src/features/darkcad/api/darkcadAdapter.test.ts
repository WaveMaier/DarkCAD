import { beforeEach, describe, expect, it } from "vitest";
import { TopicId } from "@/core/realtime";
import { subscriptionHarness } from "@/core/realtime/testHarness";
import golden from "../../../../../protocol/golden/golden.json";
import { useDarkcadStore } from "../store/darkcadStore";
import { startDarkcadAdapter } from "./darkcadAdapter";

// darkcad.v1.CoreStatus as bytes on the wire. The first is the golden payload of the contract
// (protocol/golden/golden.json, core_status): core_version "0.1.0", storage_state OK.
const VERSION_1_OK = Uint8Array.from(golden.core_status.bytes_hex.match(/../g) ?? [], (pair) => parseInt(pair, 16));
// core_version "0.2.0", storage_state MISSING.
const VERSION_2_MISSING = Uint8Array.of(0x0a, 0x05, 0x30, 0x2e, 0x32, 0x2e, 0x30, 0x10, 0x02);

const section = () => useDarkcadStore.getState().coreStatus;

/** The adapter on a subscribed topic, as after startup: connected, subscription accepted. */
function subscribed() {
  const h = subscriptionHarness(TopicId.DARKCAD_STATUS);
  startDarkcadAdapter(h.topics);
  h.topics.acquire(TopicId.DARKCAD_STATUS);
  h.open();
  h.ack();
  return h;
}

beforeEach(() => useDarkcadStore.setState(useDarkcadStore.getInitialState(), true));

describe("the topic darkcad.status in the store", () => {
  it("has no projection before the first state", () => {
    subscribed();
    expect(section()).toEqual({ projection: null, meta: null, status: "SUBSCRIBING", reason: "" });
  });
  it("decodes a CoreStatus payload into the store, with its transport metadata", () => {
    const h = subscribed();
    h.state(3n, { generation: 7n, payload: VERSION_1_OK });
    expect(section().projection).toEqual({ coreVersion: golden.core_status.core_version, storageState: "OK" });
    expect(section().meta).toMatchObject({ generation: 7n, seq: 3n, sourceId: "source-1" });
    expect(section().status).toBe("LIVE");
  });
  it("ignores an older (generation, seq) and applies a newer one", () => {
    const h = subscribed();
    h.state(3n, { generation: 7n, payload: VERSION_1_OK });
    h.state(2n, { generation: 7n, payload: VERSION_2_MISSING });
    h.state(9n, { generation: 6n, payload: VERSION_2_MISSING });
    expect(section().projection).toEqual({ coreVersion: "0.1.0", storageState: "OK" });
    expect(section().meta).toMatchObject({ generation: 7n, seq: 3n });
    h.state(1n, { generation: 8n, payload: VERSION_2_MISSING });
    expect(section().projection).toEqual({ coreVersion: "0.2.0", storageState: "MISSING" });
    expect(section().meta).toMatchObject({ generation: 8n, seq: 1n });
  });
  it("keeps the last state and marks it stale when the connection is lost", () => {
    const h = subscribed();
    h.state(3n, { generation: 7n, payload: VERSION_1_OK });
    h.down();
    expect(section()).toMatchObject({ status: "STALE", reason: "CONNECTION_LOST", projection: { coreVersion: "0.1.0" } });
  });
  it("reports a payload it cannot decode and applies nothing", () => {
    const h = subscribed();
    h.state(1n, { payload: Uint8Array.of(0x0a, 0x05) });
    expect(section()).toMatchObject({ projection: null, status: "UNAVAILABLE", reason: "STATE_SCHEMA_INVALID_OR_ADAPTER_FAILED" });
  });
});
