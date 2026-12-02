import { create } from "@bufbuild/protobuf";
import { describe, expect, it } from "vitest";
import { ProjectId, TopicClass, TopicDescriptorSchema, TopicId } from "../generated/darkbot/control/v1/topics_pb";
import { bindingOf, checkDescriptor, TOPIC_TABLE, wireNameOf } from "./topicTable";

const binding = TOPIC_TABLE[0]!;

// What the gateway announces for a topic when its table says the same as this one.
const announced = {
  topic: binding.topic,
  class: binding.cls,
  project: binding.project,
  wireName: binding.wireName,
  payloadType: binding.payloadType,
  available: true,
};

const check = (differing: Partial<typeof announced>) => checkDescriptor(create(TopicDescriptorSchema, { ...announced, ...differing }));

describe("topic table", () => {
  it("accepts a descriptor that says what the table says", () => {
    expect(check({})).toEqual({ ok: true });
    // The wire name is for display only; it never decides.
    expect(check({ wireName: "another.name" })).toEqual({ ok: true });
  });

  it.each([
    [{ topic: TopicId.UNSPECIFIED }, "UNKNOWN_TOPIC"],
    [{ class: TopicClass.UNSPECIFIED }, "CLASS_MISMATCH"],
    [{ project: ProjectId.UNSPECIFIED }, "PROJECT_MISMATCH"],
    [{ available: false }, "SERVER_UNAVAILABLE"],
    [{ payloadType: `${binding.payloadType}.Other` }, "PAYLOAD_TYPE_MISMATCH"],
  ])("refuses a descriptor that differs: %j", (differing, reason) => {
    expect(check(differing)).toEqual({ ok: false, reason });
  });

  it("names every topic it binds", () => {
    for (const bound of TOPIC_TABLE) {
      expect(bindingOf(bound.topic)).toBe(bound);
      expect(wireNameOf(bound.topic)).toBe(bound.wireName);
    }
    expect(bindingOf(TopicId.UNSPECIFIED)).toBeUndefined();
    expect(wireNameOf(TopicId.UNSPECIFIED)).toBe("topic#0");
  });
});
