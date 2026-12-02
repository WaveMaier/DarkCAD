import { Icon } from "@/shared/ui/graphite/Icon";
import { enterClient } from "../api/darkcadAdapter";
import { timeText, type AiClient } from "../model";
import { useDarkcadStore } from "../store/darkcadStore";
import { useUi } from "./ui";

const BRIDGE_URL = "https://github.com/spkane/freecad-addon-robust-mcp-server";

/** Whether the door is entered with one AI, and since when the AI is connected. */
function ClientCell({ client }: { client: AiClient }) {
  const { run, fresh } = useUi();
  if (client.state === "NOT_INSTALLED") return <span className="badge">Nicht installiert</span>;
  if (client.state === "MISSING") {
    return (
      <>
        <span className="badge warn">Fehlt</span>{" "}
        <button className="btn sm" disabled={!fresh} onClick={() => void run(() => enterClient(client.key))}>Eintragen</button>
      </>
    );
  }
  return (
    <>
      {client.connectedSince > 0 && <><span className="badge good">Verbunden seit {timeText(client.connectedSince)}</span>{" "}</>}
      <span className="badge good">Eingetragen</span>
    </>
  );
}

/** What the AIs need for FreeCAD, and the list of AIs the door is entered with. */
export function SettingsPage({ connecting }: { connecting: boolean }) {
  const { freecadConnected, parts, bridgeAddress } = useDarkcadStore((s) => s.connection);
  const clients = useDarkcadStore((s) => s.clients);
  return (
    <>
      <div className="heading"><h1>Settings</h1></div>
      <div className="card dc-group">
        <div className="topline"><h2>MCP</h2></div>
        <div className="table-wrap">
          <table>
            <thead><tr><th>Teil</th><th>Ort</th><th></th></tr></thead>
            <tbody>
              {parts.map((part) => (
                <tr key={part.name}>
                  <td>{part.name}</td>
                  <td className="mono">{part.place}</td>
                  <td className="dc-right">
                    <span className={part.present ? "badge good" : "badge warn"}>{part.present ? "Da" : "Fehlt"}</span>
                  </td>
                </tr>
              ))}
              <tr>
                <td>Robust MCP Bridge</td>
                <td className="mono">{bridgeAddress}</td>
                <td className="dc-right">
                  {freecadConnected ? <span className="badge good">Läuft</span> : <span className="badge">{connecting ? "Startet …" : "Aus"}</span>}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <div className="dc-cardfoot">
          <a className="link" href={BRIDGE_URL} target="_blank" rel="noopener noreferrer"><Icon name="ext" small />Robust MCP Bridge</a>
        </div>
      </div>
      <div className="card dc-group">
        <div className="topline"><h2>KI-Liste</h2></div>
        <p className="small dc-note">Jede KI muss hier eingetragen sein. Danach die KI neu starten.</p>
        <div className="table-wrap">
          <table>
            <thead><tr><th>KI</th><th></th></tr></thead>
            <tbody>
              {clients.map((client) => (
                <tr key={client.key}>
                  <td>{client.label}</td>
                  <td className="dc-right"><ClientCell client={client} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </>
  );
}
