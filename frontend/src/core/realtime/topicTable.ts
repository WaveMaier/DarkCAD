import { ProjectId, TopicClass, TopicId, type TopicDescriptor } from "../generated/darkbot/control/v1/topics_pb";

// The frontend's copy of the topic table: topic -> class, project and payload type. The same
// table stands in topics.proto and in the gateway (darkcad.rs). The gateway sends its table in
// the Welcome and checkDescriptor compares it with this one.

interface TopicBinding {
  readonly topic: TopicId;
  readonly wireName: string;
  readonly cls: TopicClass;
  readonly project: ProjectId;
  readonly payloadType: string;
}

export const TOPIC_TABLE: readonly TopicBinding[] = [
  {
    topic: TopicId.DARKCAD_STATUS,
    wireName: "darkcad.status",
    cls: TopicClass.STATE,
    project: ProjectId.DARKCAD,
    payloadType: "darkcad.v1.CoreStatus",
  },
  {
    topic: TopicId.DARKCAD_PROJECTS,
    wireName: "darkcad.projects",
    cls: TopicClass.STATE,
    project: ProjectId.DARKCAD,
    payloadType: "darkcad.v1.ProjectsState",
  },
  {
    topic: TopicId.DARKCAD_RULES,
    wireName: "darkcad.rules",
    cls: TopicClass.STATE,
    project: ProjectId.DARKCAD,
    payloadType: "darkcad.v1.RulesState",
  },
  {
    topic: TopicId.DARKCAD_CONNECTION,
    wireName: "darkcad.connection",
    cls: TopicClass.STATE,
    project: ProjectId.DARKCAD,
    payloadType: "darkcad.v1.ConnectionState",
  },
  {
    topic: TopicId.DARKCAD_CLIENTS,
    wireName: "darkcad.clients",
    cls: TopicClass.STATE,
    project: ProjectId.DARKCAD,
    payloadType: "darkcad.v1.ClientsState",
  },
  {
    topic: TopicId.DARKCAD_AI,
    wireName: "darkcad.ai",
    cls: TopicClass.STATE,
    project: ProjectId.DARKCAD,
    payloadType: "darkcad.v1.AiState",
  },
];

const BY_ID = new Map<TopicId, TopicBinding>(TOPIC_TABLE.map((t) => [t.topic, t]));

export function bindingOf(topic: TopicId): TopicBinding | undefined {
  return BY_ID.get(topic);
}

export function wireNameOf(topic: TopicId): string {
  return BY_ID.get(topic)?.wireName ?? `topic#${topic}`;
}

type DescriptorCheck =
  | { ok: true }
  | { ok: false; reason: "UNKNOWN_TOPIC" | "CLASS_MISMATCH" | "PROJECT_MISMATCH" | "PAYLOAD_TYPE_MISMATCH" | "SERVER_UNAVAILABLE" };

// Checks one descriptor of the gateway against the local table. A topic that differs in any
// point is unavailable here and is never subscribed: a payload of another type must not reach
// an adapter.
export function checkDescriptor(d: TopicDescriptor): DescriptorCheck {
  const local = BY_ID.get(d.topic);
  if (!local) return { ok: false, reason: "UNKNOWN_TOPIC" };
  if (local.cls !== d.class) return { ok: false, reason: "CLASS_MISMATCH" };
  if (local.project !== d.project) return { ok: false, reason: "PROJECT_MISMATCH" };
  if (!d.available) return { ok: false, reason: "SERVER_UNAVAILABLE" };
  if (local.payloadType !== d.payloadType) return { ok: false, reason: "PAYLOAD_TYPE_MISMATCH" };
  return { ok: true };
}
