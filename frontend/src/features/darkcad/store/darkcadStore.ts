import { create } from "zustand";
import type { StateMeta, TopicStatus } from "@/core/realtime";

// The store of the feature. The topic darkcad.status is one section: the projection (null until
// the first state arrived), the transport metadata of that state and the status of the topic.

export type StorageStateView = "UNSPECIFIED" | "OK" | "MISSING" | "UNREADABLE";

export interface CoreStatusView {
  readonly coreVersion: string;
  readonly storageState: StorageStateView;
}

interface CoreStatusSection {
  projection: CoreStatusView | null;
  meta: StateMeta | null;
  status: TopicStatus;
  reason: string;
}

interface DarkcadStore {
  coreStatus: CoreStatusSection;
  applyCoreStatus: (meta: StateMeta, projection: CoreStatusView) => void;
  setCoreStatusTopic: (status: TopicStatus, reason: string) => void;
}

export const useDarkcadStore = create<DarkcadStore>()((set) => ({
  coreStatus: { projection: null, meta: null, status: "IDLE", reason: "" },

  applyCoreStatus: (meta, projection) =>
    set((s) => ({ coreStatus: { ...s.coreStatus, meta, projection } })),

  setCoreStatusTopic: (status, reason) =>
    set((s) => ({ coreStatus: { ...s.coreStatus, status, reason } })),
}));
