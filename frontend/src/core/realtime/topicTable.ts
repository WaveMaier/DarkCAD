import { ProjectId, TopicClass, TopicId, type TopicDescriptor } from "../generated/darkbot/control/v1/topics_pb";

// Compile-time binding topic -> class, project and payload type. The same table stands in
// topics.proto and in the gateway (darkcad.rs); the gateway sends its table in the Welcome and
// checkDescriptor compares it with this one. A binding without a payload type is not available
// and is never subscribed.

export interface TopicBinding {
  readonly topic: TopicId;
  readonly wireName: string;
  readonly cls: TopicClass;
  readonly project: ProjectId;
  readonly payloadType: string;
  readonly available: boolean;
}

const b = (
  topic: TopicId,
  wireName: string,
  cls: TopicClass,
  project: ProjectId,
  payloadType = "",
): TopicBinding => ({ topic, wireName, cls, project, payloadType, available: payloadType !== "" });

export const TOPIC_TABLE: readonly TopicBinding[] = [
  b(TopicId.DARKCAD_STATUS, "darkcad.status", TopicClass.STATE, ProjectId.DARKCAD, "darkcad.v1.CoreStatus"),
];

const BY_ID = new Map<TopicId, TopicBinding>(TOPIC_TABLE.map((t) => [t.topic, t]));

export function bindingOf(topic: TopicId): TopicBinding | undefined {
  return BY_ID.get(topic);
}

export function wireNameOf(topic: TopicId): string {
  return BY_ID.get(topic)?.wireName ?? `topic#${topic}`;
}

export type DescriptorCheck =
  | { ok: true }
  | { ok: false; reason: "UNKNOWN_TOPIC" | "CLASS_MISMATCH" | "PROJECT_MISMATCH" | "PAYLOAD_TYPE_MISMATCH" | "SERVER_UNAVAILABLE" | "CLIENT_UNAVAILABLE" };

// Prüft einen Server-Descriptor gegen die lokale Tabelle. Jede Abweichung macht das Topic
// lokal UNAVAILABLE; es wird dann nie abonniert (kein Fake-Adapter, kein Subscribe-Loop).
export function checkDescriptor(d: TopicDescriptor): DescriptorCheck {
  const local = BY_ID.get(d.topic);
  if (!local) return { ok: false, reason: "UNKNOWN_TOPIC" };
  if (local.cls !== d.class) return { ok: false, reason: "CLASS_MISMATCH" };
  if (local.project !== d.project) return { ok: false, reason: "PROJECT_MISMATCH" };
  if (!d.available) return { ok: false, reason: "SERVER_UNAVAILABLE" };
  if (!local.available) return { ok: false, reason: "CLIENT_UNAVAILABLE" };
  if (local.payloadType !== d.payloadType) return { ok: false, reason: "PAYLOAD_TYPE_MISMATCH" };
  return { ok: true };
}
