import { TopicId, type ConnectionStatus, type TopicStatus } from "@/core/realtime";
import { useTopic } from "@/core/realtime/hooks";
import { useRealtimeStatus } from "@/core/realtime/useRealtimeStatus";
import { Notice } from "@/shared/ui/graphite/Notice";
import { useDarkcadStore } from "../store/darkcadStore";

const NO_CONNECTION = "Keine Verbindung zum Kern.";
const SOURCE_DETACHED = "Quelle getrennt.";
const STATE_STALE = "Zustand veraltet.";

/** The hint for a state of the core that is not fresh, or null for a fresh one. */
function hintOf(connection: ConnectionStatus, topic: TopicStatus): string | null {
  if (connection !== "OPEN") return NO_CONNECTION;
  if (topic === "LIVE") return null;
  if (topic === "DETACHED") return SOURCE_DETACHED;
  if (topic === "STALE") return STATE_STALE;
  // Connected, but no state of the core can be shown (none arrived yet, or the topic failed).
  return NO_CONNECTION;
}

/** Hint line while the connection is down, the source is detached or the state is stale. */
export function CoreStateHint() {
  useTopic(TopicId.DARKCAD_STATUS);
  const connection = useRealtimeStatus();
  const topic = useDarkcadStore((s) => s.coreStatus.status);
  const hint = hintOf(connection, topic);
  return hint === null ? null : <Notice>{hint}</Notice>;
}
