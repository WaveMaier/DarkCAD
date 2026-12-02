import { fromBinary } from "@bufbuild/protobuf";
import { CoreStatusSchema, StorageState } from "@/core/generated/darkcad/v1/status_pb";
import { TopicId } from "@/core/realtime";
import type { TopicSubscriptions } from "@/core/realtime/TopicSubscriptions";
import { useDarkcadStore, type StorageStateView } from "../store/darkcadStore";

// The only place that imports generated DarkCAD types: it decodes the topic into the store.

const STORAGE_STATE: Record<StorageState, StorageStateView> = {
  [StorageState.UNSPECIFIED]: "UNKNOWN",
  [StorageState.OK]: "OK",
  [StorageState.MISSING]: "MISSING",
  [StorageState.UNREADABLE]: "UNREADABLE",
};

/** Feeds the topic darkcad.status into the store. Called once at startup, before the connection opens. */
export function startDarkcadAdapter(topics: TopicSubscriptions): void {
  topics.onState(TopicId.DARKCAD_STATUS, (bytes) => {
    // A payload that cannot be decoded throws here, before the store changes: the realtime layer
    // then reports the topic as failed.
    const { storageState } = fromBinary(CoreStatusSchema, bytes);
    // A value only a newer core knows reads as unknown.
    useDarkcadStore.setState({ storageState: STORAGE_STATE[storageState] ?? "UNKNOWN" });
  });
}
