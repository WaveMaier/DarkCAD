import { useEffect, useState } from "react";
import { bscQuery, type BscQuery, type BscQueryOutcome } from "@/core/realtime/bscQuery";

/** `waiting` (V6-F09): not asked yet, the owner's version is not synchronized (no connection). */
export type QueryState = { kind: "IDLE" } | { kind: "LOADING"; waiting?: true } | BscQueryOutcome;
const WAITING: QueryState = { kind: "LOADING", waiting: true };

/** §4.1: concurrent requests of the same query at the same owner version share one request. */
const inFlight = new Map<string, Promise<BscQueryOutcome>>();
function shared(id: string, query: BscQuery): Promise<BscQueryOutcome> {
  const running = inFlight.get(id);
  if (running) return running;
  const p = bscQuery(query).finally(() => inFlight.delete(id));
  inFlight.set(id, p);
  return p;
}

/** One bounded query per view, key change and owner version (BSC-V8-10; 09.11.: `version`, the
 *  owner's version on the monitoring stream, useOwnerVersion, re-reads it exactly when the owner
 *  changed; never a timer): no retry, no cache. A re-read of the same key keeps its answer shown
 *  until the new one arrives (never a blank page); a result arriving after the key changed is
 *  dropped; a `null` query is not sent (IDLE). */
export function useBscQuery(key: string, query: BscQuery | null, version: string | null = ""): QueryState {
  const [state, setState] = useState<{ key: string; value: QueryState }>({ key, value: { kind: query ? "LOADING" : "IDLE" } });
  useEffect(() => {
    let current = true;
    if (!query) { setState({ key, value: { kind: "IDLE" } }); return () => { current = false; }; }
    // Not yet synchronized (useOwnerVersion null): the read waits for the owner's version.
    if (version === null) return () => { current = false; };
    setState(s => s.key === key && s.value.kind !== "IDLE" && s.value.kind !== "LOADING" ? s : { key, value: { kind: "LOADING" } });
    // A late answer of an older key or version is dropped (`current`): it never overwrites a newer one.
    void shared(`${key}\u0000${version}`, query).then(value => { if (current) setState({ key, value }); });
    return () => { current = false; };
    // The key names the query; the object itself is rebuilt on every render.
  }, [key, version]);
  // V6-F09: an answer of this key stays shown while the version is not synchronized (never asked again
  // on a failed reconnect); without one the read waits and says so.
  if (state.key === key && state.value.kind !== "LOADING") return state.value;
  return query ? (version === null ? WAITING : state.key === key ? state.value : LOADING) : IDLE;
}
const LOADING: QueryState = { kind: "LOADING" }, IDLE: QueryState = { kind: "IDLE" };

/** The empty-state text of a query without its native owner. */
export function queryReason(q: QueryState, owner: string): string {
  if (q.kind === "IDLE") return "not loaded";
  if (q.kind === "LOADING") return q.waiting ? "Not synchronized" : "Loading…";
  if (q.kind === "NOT_IMPLEMENTED") return `Not implemented yet: ${owner} (${q.reason}).`;
  if (q.kind === "UNAVAILABLE") return `Unavailable: ${q.reason}.`;
  return "";
}

/** The last answered view while the next one loads (a re-read never empties the page), only while
 *  it answered the same `scope` (another venue's answer is never shown for this one). */
export function useKept<T extends { ok: boolean }>(view: T, loading: boolean, scope = ""): T {
  const [kept, setKept] = useState<{ view: T; scope: string }>({ view, scope });
  useEffect(() => { if (!loading) setKept({ view, scope }); }, [view, loading, scope]);
  return loading && kept.scope === scope && kept.view.ok ? kept.view : view;
}

/** The last ANSWER of a query while its re-read loads, only for the same `scope`. */
export function useKeptAnswer(q: QueryState, scope: string): QueryState {
  const [kept, setKept] = useState<{ q: QueryState; scope: string } | null>(null);
  useEffect(() => { if (q.kind === "ANSWER") setKept({ q, scope }); }, [q, scope]);
  return q.kind === "LOADING" && kept?.scope === scope ? kept.q : q;
}
