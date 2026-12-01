import { create, type MessageInitShape } from "@bufbuild/protobuf";
import {
  AckReason, AckStatus, ErrorCode, ServerMessageSchema, StateQuality, WelcomeStatus,
  type ClientMessage, type ServerMessage, type Welcome,
} from "../generated/darkbot/control/v1/stream_pb";
import type { TopicId } from "../generated/darkbot/control/v1/topics_pb";
import { DEFAULT_LIMITS, type ConnectionInfo, type GatewayConnection } from "./GatewayConnection";
import { TopicSubscriptions } from "./TopicSubscriptions";
import { bindingOf } from "./topicTable";

// Test support, imported by tests only (the import boundaries enforce it).

/** The shared subscription layer over a scripted connection: real frames, no socket. */
export function subscriptionHarness(topic: TopicId) {
  let frame: (m: ServerMessage) => void = () => {};
  let welcome: (w: Welcome) => void = () => {};
  let status: (i: ConnectionInfo) => void = () => {};
  const sent: ClientMessage["msg"][] = [];
  let id = 0;
  let isOpen = false; // like GatewayConnection: OPEN only from the Welcome on
  const conn = {
    onFrame: (fn: typeof frame) => { frame = fn; return () => {}; },
    onWelcome: (fn: typeof welcome) => { welcome = fn; return () => {}; },
    onStatus: (fn: typeof status) => { status = fn; return () => {}; },
    get isOpen() { return isOpen; },
    limits: DEFAULT_LIMITS,
    nextRequestId: () => ++id,
    send: (m: { msg: ClientMessage["msg"] }) => { sent.push(m.msg); return true; },
    blockProtocol: () => { throw Error("connection must not be blocked"); },
    forceReconnect: () => { throw Error("no reconnect expected"); },
  } as unknown as GatewayConnection;
  const topics = new TopicSubscriptions(conn);
  const b = bindingOf(topic)!;
  const open = () => { isOpen = true; welcome(create(ServerMessageSchema, { msg: { case: "welcome", value: {
    status: WelcomeStatus.ACCEPTED, protocolMajor: 1,
    topics: [{ topic, class: b.cls, project: b.project, wireName: b.wireName, payloadType: b.payloadType, available: true }],
  } } }).msg.value as Welcome); };
  const push = (msg: MessageInitShape<typeof ServerMessageSchema>["msg"]) => frame(create(ServerMessageSchema, { msg }));
  const subscribes = () => sent.filter(m => m.case === "subscribe" || m.case === "unsubscribe");
  const ack = () => {
    const s = sent.filter(m => m.case === "subscribe").at(-1)!;
    push({ case: "controlAck", value: { requestId: s.value.requestId, topic, status: AckStatus.ACCEPTED, reason: AckReason.UNSPECIFIED } });
  };
  /** One state frame; without a payload it carries its seq as one byte. */
  const state = (seq: bigint, { generation = 5n, payload = new Uint8Array([seq > 255n ? 255 : Number(seq)]) } = {}) =>
    push({ case: "stateFull", value: { topic, generation, seq, quality: StateQuality.OK, sourceId: "source-1", payload } });
  const tooLarge = () => push({ case: "error", value: { topic, code: ErrorCode.FRAME_TOO_LARGE, retryable: false, message: "state too large" } });
  const down = () => { isOpen = false; status({ status: "STALE" } as ConnectionInfo); };
  return { topics, open, push, subscribes, ack, state, tooLarge, down };
}
