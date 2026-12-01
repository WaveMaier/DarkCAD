import { useGatewayStatus } from "./hooks";
import type { ConnectionStatus } from "./GatewayConnection";
// Status only: main.tsx opens the one WebSocket connection.
export function useRealtimeStatus(): ConnectionStatus {
  return useGatewayStatus();
}
