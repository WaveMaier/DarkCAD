import { fromBinary } from "@bufbuild/protobuf";
import { CoreStatusSchema, StorageState } from "@/core/generated/darkcad/v1/status_pb";
import { TopicId } from "@/core/realtime";
import type { TopicSubscriptions } from "@/core/realtime/TopicSubscriptions";
import { useDarkcadStore, type CoreStatusView, type StorageStateView } from "../store/darkcadStore";

// The only place that imports generated DarkCAD types: it decodes the topic into the store.

const STORAGE_STATE: Record<StorageState, StorageStateView> = {
  [StorageState.UNSPECIFIED]: "UNSPECIFIED",
  [StorageState.OK]: "OK",
  [StorageState.MISSING]: "MISSING",
  [StorageState.UNREADABLE]: "UNREADABLE",
};

function decodeCoreStatus(bytes: Uint8Array): CoreStatusView {
  const status = fromBinary(CoreStatusSchema, bytes);
  // A value only a newer core knows reads as UNSPECIFIED.
  return { coreVersion: status.coreVersion, storageState: STORAGE_STATE[status.storageState] ?? "UNSPECIFIED" };
}

/** Feeds the topic darkcad.status into the store. Called once at startup, before the connection opens. */
export function startDarkcadAdapter(topics: TopicSubscriptions): void {
  const store = useDarkcadStore.getState;
  topics.onTopicStatus(TopicId.DARKCAD_STATUS, (status, reason) => store().setCoreStatusTopic(status, reason));
  topics.onState(TopicId.DARKCAD_STATUS, (bytes, meta) => store().applyCoreStatus(meta, decodeCoreStatus(bytes)));
}
