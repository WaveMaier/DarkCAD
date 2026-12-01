# freecad-ki

Verbindet KI-Clients (Claude Code, Claude Chat, Codex, Cursor, VS Code) über MCP mit FreeCAD. Grundlage: FreeCAD 1.1.4 + Robust MCP 0.8.0 (`freecad-mcp`).

| Datei | Zweck |
|---|---|
| `fc-mcp` | Vermittler, den die KIs als MCP-Server starten. Stürzt nicht ab, wenn FreeCAD zu ist (Werkzeugliste aus `~/.local/share/fc-mcp/cache.json`), startet FreeCAD beim ersten Werkzeug-Aufruf selbst und verbindet nach einem FreeCAD-Neustart neu. `fc-mcp --start-freecad` startet nur FreeCAD und wartet auf die Bridge. |
| `fc-connect` | Trägt `fc-mcp` als Server `freecad` bei den KI-Clients ein (`claude-code`, `claude-chat`, `claude`, `codex`, `cursor`, `vscode`, `all`); `status` zeigt nur an. Ändert nur den Eintrag `freecad`, mit Sicherungskopie. |
| `apps/FreeCAD KI.applescript` | Quelle der App „FreeCAD KI“ in Programme: `fc-connect all --brief` (trägt nur ein, wo es fehlt) und `fc-mcp --start-freecad`. |
| `install.sh` | Kopiert `fc-mcp` und `fc-connect` nach `~/.local/bin` und baut „FreeCAD KI“ mit FreeCAD-Symbol nach `/Applications`. |
| `ANLEITUNG_FUER_KI.md` | Anleitung für Nutzer und andere KIs. |

## Installieren / nach Änderungen

```bash
./install.sh
```

Danach „FreeCAD KI“ in Programme starten. Meldet sie neue Einträge, die genannten Apps einmal neu starten.

## Voraussetzungen (einmalig, nicht Teil von install.sh)

- FreeCAD ≥ 1.0.2 in `/Applications`
- `uv tool install freecad-robust-mcp==0.8.0`
- Werkbank 0.8.0 (ZIP aus den GitHub-Releases von spkane/freecad-addon-robust-mcp-server) in `~/Library/Application Support/FreeCAD/v1-1/Mod/`
- Kopplung: `freecad-mcp --pair-bridge` (nur wenn `~/.freecad-robust-mcp/bridge-credential.json` fehlt)
- Bridge-Auto-Start an: Robust MCP Bridge → Preferences → „Auto-start bridge when FreeCAD GUI launches“

## Getestet (28.11.2026, nachgestellter MCP-Client)

- FreeCAD zu → verbinden und Werkzeugliste ohne FreeCAD-Start (175 Werkzeuge)
- FreeCAD zu → Werkzeug-Aufruf startet FreeCAD, Antwort nach ~5 s
- FreeCAD mitten in der Sitzung geschlossen → nächster Aufruf startet FreeCAD neu
- `fc-connect` an Kopien der echten Konfigurationen: nur Eintrag `freecad` geändert, zweiter Lauf ändert nichts

Nicht getestet: der Betrieb mit den echten KI-Apps.
