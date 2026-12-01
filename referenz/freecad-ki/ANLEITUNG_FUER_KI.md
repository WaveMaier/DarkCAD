# FreeCAD + Robust MCP: Anleitung für jede KI

> **An jede KI:** Hast du keine FreeCAD-Werkzeuge, dann sag dem Nutzer nur: **In Programme „FreeCAD KI“ starten, danach mich neu starten bzw. eine neue Sitzung öffnen.** Keine Konfigurationsdateien selbst ändern, keine langen Anleitungen.

Diese Datei erklärt einer KI (Claude Chat, Claude Code, OpenAI Codex, Cursor, …), wie sie FreeCAD auf diesem Mac steuern kann. Stand: 28.11.2026. Quelle und Installation: dieser Ordner (`./install.sh`).

## 1. Was installiert ist

| Teil | Version | Ort |
|---|---|---|
| FreeCAD | 1.1.4 | `/Applications/FreeCAD.app` |
| MCP-Server | freecad-robust-mcp 0.8.0 | `/Users/<name>/.local/bin/freecad-mcp` |
| **Vermittler** (den tragen die KIs ein) | – | `/Users/<name>/.local/bin/fc-mcp` – startet sofort, stürzt nicht ab, startet FreeCAD selbst, sobald eine KI ein FreeCAD-Werkzeug benutzt. Werkzeugliste im Zwischenspeicher `~/.local/share/fc-mcp/cache.json` |
| Einrichtung der KIs | – | `/Users/<name>/.local/bin/fc-connect` |
| App „FreeCAD KI“ | – | `/Applications/FreeCAD KI.app` – trägt FreeCAD bei den KIs ein, wo es fehlt (`fc-connect all`), und startet FreeCAD mit Bridge |
| Werkbank (Bridge in FreeCAD) | 0.8.0 | `~/Library/Application Support/FreeCAD/v1-1/Mod/freecad-mcp-workbench-0.8.0` |
| Kopplungsschlüssel | – | `~/.freecad-robust-mcp/bridge-credential.json` (nie ersetzen, nie anzeigen) |

Verbindung: Socket `localhost:9876`, nur lokal. Python-Zugriff ist mit `FREECAD_ALLOW_UNSAFE_CODE=true` freigeschaltet. FreeCAD fragt vor jeder Python-Ausführung in einem Fenster nach.

## 2. Vor jeder Arbeit: nichts

- Die Bridge startet mit FreeCAD automatisch (Auto-Start ist eingeschaltet).
- Ist FreeCAD zu, startet der Vermittler es selbst, sobald eine KI ein FreeCAD-Werkzeug benutzt (etwa 5 s). Die Reihenfolge KI/FreeCAD ist egal.
- Von Hand: in Programme **„FreeCAD KI“** starten.
- Läuft die Bridge, steht in FreeCAD unten rechts in Orange: `MCP: Client Python: full user permissions (9875/9876)`.
- Wurde die Bridge in FreeCAD von Hand gestoppt: Werkbank **Robust MCP Bridge**, erstes Symbol (Start).

Prüfen im Terminal:

```bash
/Users/<name>/.local/bin/freecad-mcp --check
```

Erwartet: `✓ Connection successful!` und `FreeCAD version: 1.1.4`.

## 3. Einmal pro KI: Server eintragen – mit `fc-connect`

Jede KI hat ihre **eigene** Konfiguration, und keine KI darf ihre eigene ändern. Deshalb macht das der Nutzer mit einem Klick:

- **In Programme „FreeCAD KI“ starten** (FreeCAD-Logo). Die App führt `fc-connect all` aus und meldet nur, was neu eingetragen wurde und welche Apps neu zu starten sind; danach startet sie FreeCAD.
- Im Terminal geht es auch einzeln:

```text
fc-connect status        zeigt nur an, ändert nichts
fc-connect claude-code   fc-connect claude-chat   fc-connect claude (beide)
fc-connect codex         fc-connect cursor        fc-connect vscode
fc-connect all
```

`fc-connect` liegt unter `~/.local/bin/fc-connect` und trägt den Vermittler `fc-mcp` ein. Es ändert nur den Eintrag `freecad`, nie die ganze Datei, und legt vorher eine Sicherungskopie `<datei>.bak-<zeit>` an. Bei Claude Code nutzt es `claude mcp add` und findet die aktuelle Claude-Code-Version selbst. Mehrfaches Ausführen schadet nicht.

Nach einem neuen Eintrag immer eine **neue** Sitzung bzw. einen neuen Chat öffnen (beim Claude Chat: Claude-App mit ⌘Q beenden und neu öffnen). Offene Sitzungen laden neue Server nicht nach.

### Von Hand (nur falls `fc-connect` nicht geht)

**Claude Chat:** In `~/Library/Application Support/Claude/claude_desktop_config.json` unter `mcpServers` den Eintrag `freecad` wie bei Cursor unten ergänzen.

**OpenAI Codex (ChatGPT-App, VS Code):** Datei `~/.codex/config.toml`. Vorhandene Einträge behalten und diesen Block ergänzen:

```toml
[mcp_servers.freecad]
command = "/Users/<name>/.local/bin/fc-mcp"
env = { FREECAD_ALLOW_UNSAFE_CODE = "true" }
```

**Cursor:** Datei `~/.cursor/mcp.json` (VS Code: `~/Library/Application Support/Code/User/mcp.json` mit `"servers"` statt `"mcpServers"` und zusätzlich `"type": "stdio"`). Vorhandene Einträge behalten:

```json
{
  "mcpServers": {
    "freecad": {
      "command": "/Users/<name>/.local/bin/fc-mcp",
      "env": { "FREECAD_ALLOW_UNSAFE_CODE": "true" }
    }
  }
}
```

**Andere KI:** Geht nur, wenn sie **lokale MCP-Server über stdio** unterstützt. Dann bekommt `fc-connect` einen kleinen weiteren Adapter. Eintragen: Befehl `/Users/<name>/.local/bin/fc-mcp`, Umgebungsvariable `FREECAD_ALLOW_UNSAFE_CODE=true`.
Geht **nicht**: claude.ai im Browser, Claude auf dem iPhone, der normale ChatGPT-Chat. Diese erreichen keine lokalen Programme.

## 4. Test

Im neuen Chat bzw. in der neuen Sitzung:

> Prüfe die FreeCAD-Verbindung über den MCP-Server „freecad“ und nenne mir die FreeCAD-Version.

Richtige Antwort: **1.1.4**.

## 5. Regeln

- Immer nur **eine** KI gleichzeitig mit FreeCAD arbeiten lassen.
- Python-Code zeigt FreeCAD vorher in einem Fenster. Der Nutzer erlaubt ihn mit „Allow once“. Die Anfrage verfällt nach etwa 5 Minuten.
- Körper und Port-Flächen sinnvoll benennen (z. B. `Substrat`, `Port1`).
- Oft speichern lassen.
- Nach der Arbeit FreeCAD einfach schließen.

## 6. Wenn es nicht geht

| Meldung / Verhalten | Ursache | Lösung |
|---|---|---|
| KI hat keine FreeCAD-Werkzeuge | Kein Eintrag für diese KI, oder die Sitzung war schon vorher offen | „FreeCAD KI“ starten, dann neue Sitzung (beim Claude Chat: ⌘Q und neu öffnen) |
| Claude-Einstellungen: freecad „Fehlgeschlagen / Server disconnected“ | Eintrag zeigt noch direkt auf `freecad-mcp` (stürzt ab, wenn FreeCAD zu ist) | „FreeCAD KI“ starten (stellt auf `fc-mcp` um), dann App neu starten |
| „Connection refused“ / keine Verbindung | Bridge in FreeCAD von Hand gestoppt | Abschnitt 2 |
| Fehler zur Kopplung (pairing) | Schlüssel fehlt | Nur wenn `~/.freecad-robust-mcp/bridge-credential.json` fehlt: `freecad-mcp --pair-bridge`. Einen vorhandenen Schlüssel nie ersetzen. |
| Python wird abgelehnt | Fenster in FreeCAD nicht bestätigt oder abgelaufen | In FreeCAD „Allow once“ klicken, Anfrage wiederholen |

## 7. Aktualisieren oder entfernen

- **Aktualisieren:** Server und Werkbank immer auf dieselbe Version bringen. Server: `uv tool upgrade freecad-robust-mcp`. Werkbank: das passende ZIP von github.com/spkane/freecad-addon-robust-mcp-server/releases in den `Mod`-Ordner. Vorher FreeCAD beenden, den alten Werkbank-Ordner entfernen.
- **Entfernen:** `uv tool uninstall freecad-robust-mcp`, den Werkbank-Ordner aus `Mod` löschen, `~/.freecad-robust-mcp` löschen, die Einträge `freecad` aus Abschnitt 3 entfernen, `~/.local/bin/fc-connect`, `~/.local/bin/fc-mcp`, `~/.local/share/fc-mcp` und `/Applications/FreeCAD KI.app` löschen. Auto-Start der Bridge abschalten: Robust MCP Bridge → Preferences.
