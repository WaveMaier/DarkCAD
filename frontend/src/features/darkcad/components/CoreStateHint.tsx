import { TopicId, type ConnectionStatus, type TopicStatus } from "@/core/realtime";
import { useTopic, useTopicReason } from "@/core/realtime/hooks";
import { useRealtimeStatus } from "@/core/realtime/useRealtimeStatus";
import { Notice } from "@/shared/ui/graphite/Notice";
import { useDarkcadStore, type StorageStateView } from "../store/darkcadStore";

const NO_CONNECTION = "Keine Verbindung zum Kern.";
const SOURCE_DETACHED = "Quelle getrennt.";
const STATE_STALE = "Zustand veraltet.";
const STATE_UNAVAILABLE = "Zustand nicht verfügbar";

/** What a fresh state of the core says about its storage folder; null when there is nothing to tell. */
const STORAGE_HINT: Record<StorageStateView, string | null> = {
  OK: null,
  MISSING: "Die Ablage fehlt.",
  UNREADABLE: "Die Ablage ist nicht lesbar.",
  UNKNOWN: "Zustand der Ablage unbekannt.",
};

/** The one hint to show: the connection comes first, then the topic, then what the core reports. */
function hintOf(connection: ConnectionStatus, topic: TopicStatus, reason: string, storage: StorageStateView): string | null {
  if (connection !== "OPEN") return NO_CONNECTION;
  switch (topic) {
    case "LIVE":
      return STORAGE_HINT[storage];
    case "DETACHED":
      return SOURCE_DETACHED;
    case "STALE":
      return STATE_STALE;
    // Connected and subscribing: no state of the core has arrived yet.
    case "IDLE":
    case "SUBSCRIBING":
      return NO_CONNECTION;
    // The connection is open and the topic failed: the gateway does not offer it as this
    // interface expects it, or its state is too large or cannot be read. The reason is the
    // realtime layer's own text, shown as it is so the failure can be traced.
    default:
      return reason ? `${STATE_UNAVAILABLE} (${reason}).` : `${STATE_UNAVAILABLE}.`;
  }
}

/** Hint line for the state of the core. It holds the subscription of the status topic. */
export function CoreStateHint() {
  const topic = useTopic(TopicId.DARKCAD_STATUS);
  const reason = useTopicReason(TopicId.DARKCAD_STATUS);
  const connection = useRealtimeStatus();
  const storage = useDarkcadStore((s) => s.storageState);
  const hint = hintOf(connection, topic, reason, storage);
  return hint === null ? null : <Notice>{hint}</Notice>;
}
