import { create } from "zustand";
import type { AiClient, AiState, Connection } from "../model";

// The store of the feature: what the core last reported, as the interface shows it. Whether that
// report is fresh is not kept here: the realtime layer is the one source of the topic's status.

/** UNKNOWN until the core reports, and when its report carries no value this interface knows. */
export type StorageStateView = "UNKNOWN" | "OK" | "MISSING" | "UNREADABLE";

interface DarkcadStore {
  storageState: StorageStateView;
  /** Changes whenever something about a project changes. What is shown is then asked for anew. */
  projectsVersion: string;
  /** Changes whenever a rule file for all projects changes. */
  rulesVersion: string;
  connection: Connection;
  clients: AiClient[];
  ai: AiState;
}

export const useDarkcadStore = create<DarkcadStore>()(() => ({
  storageState: "UNKNOWN",
  projectsVersion: "",
  rulesVersion: "",
  connection: { freecadConnected: false, sessions: [], parts: [], bridgeAddress: "", active: null },
  clients: [],
  ai: { login: "UNKNOWN", loginDetail: "", programVersion: "", running: [], chatsVersion: "" },
}));
