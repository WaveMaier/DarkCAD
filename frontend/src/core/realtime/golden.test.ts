import { fromBinary } from "@bufbuild/protobuf";
import { describe, expect, it } from "vitest";
import golden from "../../../../protocol/golden/golden.json";
import { CommandRequestSchema } from "../generated/darkbot/control/v1/commands_pb";
import { EngineFrameSchema } from "../generated/darkbot/control/v1/engine_feed_pb";

// The golden bytes of the contract read the same in every language. This is the transport's side
// in TypeScript; the payload of the topic is read in its feature's adapter test.
const bytes = (hex: string) => Uint8Array.from(hex.match(/../g) ?? [], (pair) => parseInt(pair, 16));
const hex = (data: Uint8Array) => Array.from(data, (b) => b.toString(16).padStart(2, "0")).join("");

describe("golden bytes of the contract", () => {
  it("reads the engine hello", () => {
    const want = golden.engine_hello;
    const frame = fromBinary(EngineFrameSchema, bytes(want.bytes_hex));
    if (frame.msg.case !== "hello") throw new Error(`expected a hello, got ${frame.msg.case}`);
    expect(frame.msg.value.project).toBe(want.project);
    expect(frame.msg.value.schemaId).toBe(want.schema_id);
    expect(frame.msg.value.sourceId).toBe(want.source_id);
    expect(frame.msg.value.generation).toBe(BigInt(want.generation));
    expect(frame.msg.value.topics).toEqual(want.topics);
  });

  it("reads the full state", () => {
    const want = golden.state_full;
    const frame = fromBinary(EngineFrameSchema, bytes(want.bytes_hex));
    if (frame.msg.case !== "state") throw new Error(`expected a state, got ${frame.msg.case}`);
    const state = frame.msg.value;
    expect(state.topic).toBe(want.topic);
    expect(state.generation).toBe(BigInt(want.generation));
    expect(state.seq).toBe(BigInt(want.seq));
    expect(state.sourceTimestampUnixNs).toBe(BigInt(want.source_timestamp_unix_ns));
    expect(state.quality).toBe(want.quality);
    expect(state.sourceId).toBe(want.source_id);
    expect(hex(state.payload)).toBe(golden.core_status.bytes_hex);
  });

  it("reads the command request", () => {
    const want = golden.command_request;
    const request = fromBinary(CommandRequestSchema, bytes(want.bytes_hex));
    expect(request.project).toBe(want.project);
    expect(request.requestId).toBe(want.request_id);
    expect(request.action).toBe(want.action);
    expect(request.resourceId).toBe(want.resource_id);
    expect(request.expected?.contentVersion).toBe(want.expected_content_version);
    expect(hex(request.params)).toBe(want.params_hex);
    expect(request.issuedAtUnixNs).toBe(BigInt(want.issued_at_unix_ns));
  });
});
