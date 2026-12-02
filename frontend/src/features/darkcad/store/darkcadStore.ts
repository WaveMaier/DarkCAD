import { create } from "zustand";

// The store of the feature: what the core last reported, as the interface shows it. Whether that
// report is fresh is not kept here: the realtime layer is the one source of the topic's status.

/** UNKNOWN until the core reports, and when its report carries no value this interface knows. */
export type StorageStateView = "UNKNOWN" | "OK" | "MISSING" | "UNREADABLE";

interface DarkcadStore {
  storageState: StorageStateView;
}

export const useDarkcadStore = create<DarkcadStore>()(() => ({ storageState: "UNKNOWN" }));
