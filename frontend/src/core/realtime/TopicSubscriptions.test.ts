import { describe, it, expect } from "vitest";
import { ErrorCode } from "../generated/darkbot/control/v1/stream_pb";
import { subscriptionHarness } from "./testHarness";
import { TOPIC_TABLE } from "./topicTable";

const TOPIC = TOPIC_TABLE[0]!.topic;
const harness = () => subscriptionHarness(TOPIC);

describe("FRAME_TOO_LARGE recovery on the shared subscription (Wire V1.3 §2)", () => {
  it("is never LIVE while too large, keeps the subscription and recovers with the next valid state", () => {
    const h = harness();
    const applied: number[] = [];
    let seen: [string, string] = ["", ""];
    h.topics.onState(TOPIC, (bytes) => applied.push(bytes[0]!));
    h.topics.onTopicStatus(TOPIC, (s, r) => { seen = [s, r]; });
    h.topics.acquire(TOPIC);
    h.open();
    h.ack();
    h.state(1n);
    expect(seen[0]).toBe("LIVE");
    const before = h.subscribes().length;
    h.tooLarge();
    expect(seen).toEqual(["UNAVAILABLE", "FRAME_TOO_LARGE state too large"]);
    h.tooLarge(); // a repeated notice changes nothing and triggers no retry
    expect(h.subscribes().length).toBe(before);
    h.state(3n);
    expect(seen[0]).toBe("LIVE");
    expect(applied).toEqual([1, 3]);
    expect(h.subscribes().length).toBe(before);
  });
  it("re-subscribes a too-large topic once after a reconnect, unlike a fatal topic error", () => {
    const h = harness();
    h.topics.onState(TOPIC, () => {});
    h.topics.acquire(TOPIC);
    h.open();
    h.ack();
    h.tooLarge();
    h.down();
    const before = h.subscribes().length;
    h.open();
    expect(h.subscribes().length).toBe(before + 1);
    h.ack();
    h.state(4n);
    // A fatal topic error stays UNAVAILABLE across a reconnect: no resubscribe loop.
    let seen = "";
    h.topics.onTopicStatus(TOPIC, (s) => { seen = s; });
    expect(seen).toBe("LIVE");
    h.push({ case: "error", value: { topic: TOPIC, code: ErrorCode.TOPIC_UNAVAILABLE, retryable: false, message: "" } });
    h.down();
    const fatal = h.subscribes().length;
    h.open();
    expect(h.subscribes().length).toBe(fatal);
    expect(seen).toBe("UNAVAILABLE");
  });
});
