import { TopicId, topics, type StateMeta } from "@/core/realtime";
import { useBscStore, type BscStateKey } from "../store/bscStore";
import type { BscLaunchView, BscLiveView, BscMonitoringView, BscProgramReadingView, BscStatusView, BscWalletsView, HealthGroupView, HealthStateView, NetworkView } from "../model/types";
import { applyReadinessJob, candidateMirrorShows } from "@/core/realtime/bscControl";

import { fromBinary } from "@bufbuild/protobuf";
import { BscHealthGroup, BscHealthSeverity, BscHealthState, BscStatusSchema, BscLaunchStateSchema, BscMonitoringStateSchema, BscWalletsStateSchema, BscLiveStateSchema, NetworkDiagnosticsSchema, type BscProgramReading, type NetworkDiagnostics } from "@/core/generated/darkbot/bsc/v1/status_pb";
// Contract: frontend/contracts/bsc-fields.json. Decoding never computes a trading gate.
export const decodeStatus = (bytes:Uint8Array): BscStatusView => fromBinary(BscStatusSchema,bytes);
export const decodeLaunch = (bytes:Uint8Array): BscLaunchView => fromBinary(BscLaunchStateSchema,bytes);
// OV-O4: the reporter's Health checks in the page's own words; a check in no window group fails the frame (closed).
const HEALTH_STATE: Record<BscHealthState, HealthStateView> = {
  [BscHealthState.UNSPECIFIED]: "unknown", [BscHealthState.OK]: "ok", [BscHealthState.WARN]: "warn", [BscHealthState.DOWN]: "down",
  [BscHealthState.UPDATE]: "update", [BscHealthState.OFF]: "off", [BscHealthState.UNKNOWN]: "unknown",
};
const HEALTH_GROUP: Partial<Record<BscHealthGroup, HealthGroupView>> = {
  [BscHealthGroup.SYSTEM]: "system", [BscHealthGroup.SOURCES]: "sources", [BscHealthGroup.BUILDERS]: "builders", [BscHealthGroup.PORTALS]: "portals",
};
const HEALTH_SEVERITY: Partial<Record<BscHealthSeverity, NonNullable<BscProgramReadingView["severity"]>>> = {
  [BscHealthSeverity.OK]: "ok", [BscHealthSeverity.WARN]: "warn", [BscHealthSeverity.CRITICAL]: "critical",
};
function programReadingOf(p: BscProgramReading): BscProgramReadingView {
  return { alerts: p.alerts, severity: HEALTH_SEVERITY[p.severity] ?? null, health: p.health.map(c => {
    const group = HEALTH_GROUP[c.group];
    if (!group) throw Error("INVALID_HEALTH_GROUP");
    return { id: c.id, group, name: c.name, detail: c.detail, state: HEALTH_STATE[c.state] ?? "unknown", status: c.status };
  }) };
}
/** P3-K06: the runtime's network diagnosis in the page's own shape (every value the owner's). */
function networkOf(n: NetworkDiagnostics): NetworkView {
  return { observedUnixMs: n.observedUnixMs, statusCurrent: n.statusCurrent, ageMs: n.ageMs, health: n.healthState, endpoints: n.endpoints.map(e => ({
    id: e.endpointId, kind: e.kind, health: e.healthState, rttP50Ns: e.rttP50Ns, rttP99Ns: e.rttP99Ns, jitterNs: e.jitterNs, dnsNs: e.connectDnsNs, tcpNs: e.connectTcpNs,
    tlsNs: e.connectTlsNs, upgradeNs: e.connectUpgradeNs, iface: e.interface, srttNs: e.kernelSrttNs, rttvarNs: e.kernelRttvarNs, retransmits: e.kernelRetransmitPackets,
    srttP50Ns: e.kernelSrttP50Ns, srttP99Ns: e.kernelSrttP99Ns })) };
}
/** For the adapter's own tests (the boundary keeps generated types in adapters). */
export { BscHealthGroup, BscHealthSeverity, BscHealthState, BscMonitoringStateSchema, NetworkDiagnosticsSchema };
export const decodeMonitoring = (bytes:Uint8Array): BscMonitoringView => {
  const m = fromBinary(BscMonitoringStateSchema,bytes);
  return { ...m, program: m.program ? programReadingOf(m.program) : undefined, network: m.network ? networkOf(m.network) : undefined };
};
export const decodeWallets = (bytes:Uint8Array): BscWalletsView => fromBinary(BscWalletsStateSchema,bytes);
export const decodeLive = (bytes:Uint8Array): BscLiveView => fromBinary(BscLiveStateSchema,bytes);

const STATE_BINDINGS: ReadonlyArray<{ topic: TopicId; key: BscStateKey; decode: (b: Uint8Array) => unknown }> = [
  { topic: TopicId.BSC_STATUS, key: "status", decode: decodeStatus },
  { topic: TopicId.BSC_LAUNCH_STATE, key: "launch", decode: decodeLaunch },
  { topic: TopicId.BSC_MONITORING_STATE, key: "monitoring", decode: decodeMonitoring },
  { topic: TopicId.BSC_WALLETS_STATE, key: "wallets", decode: decodeWallets },
  { topic: TopicId.BSC_LIVE_STATE, key: "live", decode: decodeLive },
];

let started = false;

// Idempotent. Wird von BscPage beim ersten Mount aufgerufen; Listener leben für die App-Lebensdauer.
export function ensureBscAdapter(): void {
  if (started) return;
  started = true;
  for (const b of STATE_BINDINGS) {
    topics.onTopicStatus(b.topic, (status, reason) => {
      useBscStore.getState().setTopicStatus(b.key, status, reason);
      // Readiness process truth only from the live status push; no HTTP polling fallback.
      if (b.key === "status" && status !== "LIVE") applyReadinessJob("bsc", null);
    });
    topics.onState(b.topic, (bytes: Uint8Array, meta: StateMeta) => {
      const projection = b.decode(bytes);
      useBscStore.getState().applyState(b.key, meta, projection as never);
      if (b.key === "status") applyReadinessJob("bsc", (projection as BscStatusView).jobs.find(j => j.job === "readiness") ?? null);
      if (b.key === "launch") candidateMirrorShows((projection as BscLaunchView).runtimeFields.find(f => f.name === "candidate.request.request_id")?.value);
    });
  }

}
