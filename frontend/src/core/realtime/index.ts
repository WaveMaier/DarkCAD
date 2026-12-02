import { GatewayConnection } from "./GatewayConnection";
import { TopicSubscriptions } from "./TopicSubscriptions";

// One socket and one subscription registry for the whole app. The connection is not opened
// here: main.tsx calls gateway.connect() once at startup.
export const gateway = new GatewayConnection();
export const topics = new TopicSubscriptions(gateway);

export type { ConnectionInfo, ConnectionStatus, Limits } from "./GatewayConnection";
export type { EventMeta, StateMeta, TopicStatus } from "./TopicState";
export type { AcquireOptions, EventListener, StateListener } from "./TopicSubscriptions";
export { TOPIC_TABLE, bindingOf, wireNameOf } from "./topicTable";

export { ProjectId, TopicClass, TopicId } from "../generated/darkbot/control/v1/topics_pb";
export { StartPolicy } from "../generated/darkbot/control/v1/stream_pb";
export { fileUrl, sendCommand, sendFile, sendQuery, type CommandResult } from "./requests";
