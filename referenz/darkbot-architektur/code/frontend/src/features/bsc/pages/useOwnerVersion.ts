import { TopicId } from "@/core/realtime";
import { useGatewayConnectionId, useGatewayStatus, useTopic } from "@/core/realtime/hooks";
import { useBscStore } from "../store/bscStore";
import type { OwnerVersionKey } from "../model/types";

/** The version of one native owner as the monitoring stream reports it (BscMonitoringState.owner_versions,
 *  written with every runtime status): a page re-reads that owner's query answer exactly when it
 *  changes (§4.1; event-driven, like the LIVE trades with the ledger version; never a timer).
 *  - The gateway connection and the runtime's epoch are part of it: after a reconnect or a runtime
 *    restart every page reads once again even if the owner's counter is the same.
 *  - `null` holds the first read while the connection is being opened and until the first monitoring
 *    state arrived (so a view reads once, at its synchronized version, not once before and once after).
 *  - "unknown" when the stream names no version (the owner is not readable): the page reads once per
 *    view and connection, never on a timer.
 *  - V6-F09: `null` too for every state but an open, synchronized connection. (Was: "<state>:unknown"
 *    for a failed or stale gateway; each failed reconnect went through CONNECTING and back, so the value
 *    changed twice and every query of the page was sent again at each attempt, on the reconnect's timer.)
 *    Only a new synchronized connection (its new id) reads once again. */
export function useOwnerVersion(key: OwnerVersionKey): string | null {
  useTopic(TopicId.BSC_MONITORING_STATE);
  const gateway = useGatewayStatus();
  const connection = useGatewayConnectionId();
  const received = useBscStore(s => s.monitoring.projection !== null);
  const epoch = useBscStore(s => s.monitoring.projection?.ownerVersions?.ownerEpoch?.toString() ?? "unknown");
  const version = useBscStore(s => s.monitoring.projection?.ownerVersions?.[key]?.toString() ?? "unknown");
  return gateway === "OPEN" && received ? `${connection}:${epoch}:${version}` : null;
}
