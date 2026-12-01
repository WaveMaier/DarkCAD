import { useSyncExternalStore } from "react";
import { fromBinary } from "@bufbuild/protobuf";
import { ClockReason, ClockStateSchema, ClockVerdict, type ClockState } from "../generated/darkbot/clock/v1/clock_pb";
import { TopicId } from "../generated/darkbot/control/v1/topics_pb";
import { useTopic, useTopicReason } from "./hooks";
import { topics } from "./index";
import type { TopicStatus } from "./TopicState";

// The global time measurement (operator 23.11.2026, docs/zeit/GLOBALES_ZEITMESSSYSTEM.md): the topic system.clock
// (STATE, no project; the gateway publishes darkbot-clock's last measurement), decoded once here and read by the one
// display (shared/ui/SystemClock.tsx). Pushed, never polled; a value the publisher does not send stays unknown.

export { ClockReason, ClockVerdict };
export type { ClockState };

let state: ClockState | null = null;
const listeners = new Set<() => void>();
let wired = false;
function wire() {
  if (wired) return;
  wired = true;
  topics.onState(TopicId.SYSTEM_CLOCK, (bytes: Uint8Array) => {
    try { state = fromBinary(ClockStateSchema, bytes); } catch { state = null; }
    listeners.forEach(l => l());
  });
}

/** The latest system.clock state while the caller is shown (it holds the topic), with the topic's status and reason. */
export function useSystemClock(): { state: ClockState | null; status: TopicStatus; reason: string } {
  wire();
  const status = useTopic(TopicId.SYSTEM_CLOCK);
  const reason = useTopicReason(TopicId.SYSTEM_CLOCK);
  const value = useSyncExternalStore(cb => { listeners.add(cb); return () => { listeners.delete(cb); }; }, () => state, () => null);
  return { state: value, status, reason };
}
