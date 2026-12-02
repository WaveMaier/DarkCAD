# Das KI-Fenster

Der Knopf „✦ AI“ oben rechts öffnet ein eigenes Fenster der App: links die Sitzungen der Revision, die in FreeCAD aktiv ist, rechts das Gespräch. Vorlage ist das Darkma-AI-Terminal (Plan, Abschnitt 5.5). Das Fenster ist englisch wie seine Vorlage.

## Wie ein Auftrag läuft

1. Du schreibst eine Nachricht. Der Kern trägt sie in die Historie der Revision ein und legt einen Auftrag in die App-Daten.
2. Der Hintergrunddienst nimmt den Auftrag auf und startet Claude Code, einmal je Nachricht, ohne Fenster.
3. Claude Code hat keine eigenen Werkzeuge. Sein einziger MCP-Server ist die Tür von DarkCAD, gestartet mit einem Ticket. Das Ticket legt Rolle, Revision und Historie-Datei der Sitzung fest.
4. Was Claude antwortet, schreibt der Dienst in dieselbe Historie-Datei. Was Claude an der Tür aufruft, schreibt die Tür dorthin. Das Fenster liest den Verlauf von dort.
5. Endet die App, enden die Läufe mit ihr. Ein Auftrag, der beim nächsten Start noch daliegt, steht dann als abgebrochen im Verlauf. Nichts wird von selbst wiederholt.

## Die Sperren von Claude Code

Alles steht in einer Datei: `core/src/darkcad/agents/claude_code.py`.

- Die Umgebung ist leer bis auf sechs feste Einträge: `HOME`, `PATH`, `CLAUDE_CONFIG_DIR`, `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC`, `DISABLE_UPDATES`, `DISABLE_AUTOUPDATER`. Kein API-Key, kein Token und kein anderer Endpunkt kommt hinein, auch wenn DarkCAD selbst damit gestartet wurde.
- Keine eingebauten Werkzeuge (`--tools ""`), nur der eine MCP-Server (`--strict-mcp-config`), nichts fragt nach (`--permission-mode dontAsk`), keine gespeicherten Sitzungen, keine Slash-Befehle.
- Vor jedem Lauf liest der Dienst `claude auth status --json`. Lautet die Anmeldung nicht auf das Abo, startet nichts, und das Fenster sagt, was fehlt.
- DarkCAD hat kein Anmeldefenster und sieht das Token nie. `/login` und `/logout` im Fenster starten nur die Anmeldung von Claude Code selbst, in einem eigenen Konfigurationsordner. Dein Claude Code in VS Code bleibt davon getrennt.

## Einmalig auf dem Mac: die feste Version eintragen

Im Repo ist noch keine Version von Claude Code eingetragen, weil Prüfsumme und Signatur nur am echten Programm zu lesen sind. Solange zeigt das Fenster „Claude Code not installed“, und nichts startet.

1. Das Programm `claude` in der gewünschten Version nach `~/Library/Application Support/DarkCAD/claude-code/<Version>/claude` legen.
2. Prüfsumme und Team lesen:

```bash
shasum -a 256 ~/Library/Application\ Support/DarkCAD/claude-code/<Version>/claude
```

```bash
codesign -dv --verbose=4 ~/Library/Application\ Support/DarkCAD/claude-code/<Version>/claude 2>&1 | grep TeamIdentifier
```

3. Version, Prüfsumme und Team in `core/src/darkcad/agents/claude_code_pin.json` eintragen, Tests laufen lassen, Kern neu bauen.

Eine neue Version von Claude Code ist derselbe Schritt. Von allein ändert sich nichts.

## Rolle einer Sitzung: der Entwurf

„+ Session“ zeigt zwei Knöpfe: „Konstrukteur“ und „Prüfer“. Die Sitzung behält ihre Rolle für immer. Sie steht in der Liste neben dem Titel und in der Zeile unter dem Eingabefeld. Das ist der Entwurf aus Phase 6. Gefällt er dir nicht, ändert sich nur die Datei `frontend/src/features/darkcad/ai/AiWindow.tsx`.

## Anhänge

| Art | Was passiert |
|---|---|
| Bild (PNG, JPEG, GIF, WebP, HEIC) | gehört zum Gespräch und liegt in `Historie/Anhänge/`. Claude bekommt es als Bild. Ein HEIC oder ein Bild über 3,5 MB wird auf dem Mac mit `sips` als JPEG verkleinert. Das Original bleibt liegen. |
| Text (TXT, MD, CSV) | gehört zum Gespräch. Claude bekommt den Inhalt. |
| jede andere Datei | landet in `Inputs/` der Revision. Claude erfährt Name und Ort. |

Eine Datei muss wirklich das Format haben, das ihr Name angibt. Bei CAD Lock gehen keine Anhänge.

## Noch offen aus Phase 6

- Feinere Anzeige der laufenden Antwort: Sie erscheint blockweise, so wie Claude Code sie ausgibt, nicht Zeichen für Zeichen.
- Die sichere Bildgröße beim Weg über Claude Code und ob Claude ein PDF direkt lesen kann, lassen sich erst mit dem echten Programm prüfen.
