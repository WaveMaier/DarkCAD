# Übergabe: DarkCAD auf dem Mac in Betrieb nehmen

Stand 02.12.2026, Commit `03ddd4d` auf `main`. Diese Anleitung führt in einer Reihenfolge vom Repo bis zum ersten echten Projekt. Sie sagt auch, was bisher nur ohne Mac geprüft ist.

## 1. Was gebaut ist und was nicht

| Phase | Inhalt | Geprüft |
|---|---|---|
| 0 bis 2 | Gerüst, Kern, Tür für die KIs | Tests grün, auch auf dem Mac-Runner von GitHub |
| 3 | FreeCAD starten, Verbindung prüfen, KI-Liste | nur mit Ersatz für FreeCAD |
| 4 | CAD Lock mit den 8 Ausgaben, Messwerkzeuge | mit echtem FreeCAD 1.0.2 ohne Fenster, unter Linux |
| 5 | App: Projekte, Regeln, Settings, Vorschau | im Browser gegen echtes Gateway und echten Kern |
| 6 | KI-Fenster | mit Ersatz für Claude Code |
| 7 | Bau der Mac-App, Installation | nur geschrieben, nie ausgeführt |
| 8 | Windows | nicht begonnen, kommt nach dem Mac |

Noch nie gelaufen sind: die App als Fenster auf dem Mac, FreeCAD mit Fenster und Bridge, eine echte KI an der Tür, echtes Claude Code im KI-Fenster, die Installation.

## 2. Was auf dem Mac da sein muss

- `uv`, Node 22, Rust über `rustup`
- FreeCAD 1.0.2 oder neuer in `/Applications/FreeCAD.app`, mit der Werkbank „Robust MCP Bridge“
- für den Bau der App einmalig:

```bash
cargo install tauri-cli --version "^2" --locked
```

- für die Tests im Browser einmalig:

```bash
cd frontend && npm ci && npx playwright install chromium webkit
```

## 3. Die Schritte, der Reihe nach

**3.1 Repo holen**

```bash
git clone https://github.com/WaveMaier/DarkCAD.git
```

**3.2 Alles testen.** Der Befehl fährt Kern, Gateway, Oberfläche und die Tests im Browser. Schlägt hier etwas fehl, nicht weitermachen, sondern die Ausgabe schicken.

```bash
checks/alles-testen.sh
```

**3.3 App bauen.** Ergebnis ist eine DMG unter `app/target/release/bundle/dmg/`.

```bash
packaging/app-bauen.sh
```

**3.4 Installieren.** Der Befehl legt `DarkCAD.app` nach `/Applications` und fragt nach dem Ort der Ablage (der Ordner `11_DarkCAD`). Der Ort steht danach nur in den App-Daten des Macs, nie im Repo.

```bash
packaging/installieren.sh --von app/target/release/bundle/dmg/*.dmg
```

**3.5 FreeCAD vorbereiten.** In FreeCAD die Werkbank „Robust MCP Bridge“ wählen, die Bridge starten und ihren Autostart einschalten. In ihren Einstellungen die beiden Nachfragen ausschalten (Python und Dateioperationen). DarkCAD ändert diese Schalter nie selbst.

**3.6 DarkCAD öffnen und verbinden.** „MCP verbinden“ oben rechts prüft Schritt für Schritt: FreeCAD, Bridge, Abfrage, Projektmodell, ohne Nachfrage. Der erste Schritt, der nicht besteht, sagt, was zu tun ist.

**3.7 KIs eintragen.** Settings, KI-Liste: bei jeder KI „Eintragen“, danach die KI neu starten. Das ersetzt den alten Eintrag `freecad` durch `darkcad` und legt eine Sicherungskopie neben die Datei.

**3.8 Claude Code für das KI-Fenster festlegen.** Ohne diesen Schritt zeigt das Fenster „Claude Code not installed“. Die drei Handgriffe stehen in [ki-fenster.md](ki-fenster.md): Programm ablegen, Prüfsumme und Team lesen, in `claude_code_pin.json` eintragen. Danach Kern und App neu bauen (3.3 und 3.4) und im Fenster `/login` eingeben.

**3.9 Erstes echtes Projekt.** „Neues Projekt“, „In FreeCAD öffnen“, der Konstrukteur baut, der Prüfer prüft, CAD Lock, Entsperren. Die genaue Liste zum Abhaken: [mac-test.md](mac-test.md).

**3.10 Alte App ablösen.** Erst wenn 3.9 geklappt hat. Der Befehl zeigt, was er entfernt, und fragt nach.

```bash
packaging/freecad-ki-abloesen.sh
```

## 4. Wo es am ehesten hakt

| Stelle | Warum | Was hilft |
|---|---|---|
| Bau der App (3.3) | Die Einstellungen für das Paket und das Skript sind nie gelaufen. | Die Fehlermeldung von `cargo tauri build` schicken. |
| Fenster bleibt leer | Das Fenster lädt die Seite vom Gateway über `http://127.0.0.1`. Die Freigabe dafür steht in `app/Info.plist`. | Start aus dem Terminal zeigt das Protokoll: `/Applications/DarkCAD.app/Contents/MacOS/darkcad-app` |
| „✦ AI“ öffnet kein Fenster | Das zweite Fenster lässt die App nur für die eigene Seite `/ai` zu (`app/src/main.rs`, `ai_window`). | Protokoll wie oben. |
| Erster Lauf von Claude Code | Die Aufrufzeile stammt aus der Darkma-Vorlage. Eine andere Version kennt vielleicht eine Option nicht. | Der Fehler steht im Verlauf der Sitzung. Die Zeile steht in `core/src/darkcad/agents/claude_code.py`, `run_args`. |
| Import aus `Inputs/` | Nach dem Import kennzeichnet DarkCAD die Teile mit einem kleinen Python-Aufruf über die Bridge. | Ist die Nachfrage für Python noch an, fragt FreeCAD hier nach. |
| CAD Lock lehnt ab | Ein Teil ist kein gültiger geschlossener Körper, auch ein Vorgabeteil. | Die Meldung nennt das Teil. Siehe Entscheidung 3 unten. |

Zum Nachsehen ohne Oberfläche gibt es alles auch im Terminal, zum Beispiel:

```bash
~/.local/lib/darkcad/darkcad verbinden
```

```bash
~/.local/lib/darkcad/darkcad projekte
```

## 5. Was du entscheidest

1. Die Befunde 35 bis 37 im Befundregister des Plans: schließen oder verschieben.
2. Der Entwurf für die Rolle einer Sitzung im KI-Fenster: zwei Knöpfe unter „+ Session“.
3. Ob ein Vorgabeteil, das FreeCAD nicht als gültigen geschlossenen Körper liest, CAD Lock verhindern soll. So steht es im Plan. Bei Kundendateien aus anderen CAD-Systemen kann das stören.
4. Die neuen Hinweistexte in der Hinweiszeile (Ablage fehlt, nicht lesbar, unbekannt, Zustand nicht verfügbar).

## 6. Wo was steht

| Frage | Datei |
|---|---|
| Was ist der Plan, was ist entschieden? | [phasenplan_v2.md](../phasenplan_v2.md), [entscheidungen/](entscheidungen/) |
| Wie ist es aufgebaut, wie baut und testet man? | [architektur.md](architektur.md) |
| Wie kommt die Oberfläche an ihre Daten? | [app.md](app.md) |
| Wie läuft CAD Lock im Programm? | [cad-lock.md](cad-lock.md) |
| Was darf eine KI an der Tür? | [tuer.md](tuer.md) |
| Wie arbeitet das KI-Fenster, wie wird Claude Code festgelegt? | [ki-fenster.md](ki-fenster.md) |
| Was ist auf dem Mac abzuhaken? | [mac-test.md](mac-test.md) |

## 7. Wie es weitergeht

- Der stündliche Auftrag „DarkCAD weiterbauen“ ist abgeschaltet. Ohne deinen Mac gibt es nichts mehr zu bauen.
- Nach dem Test: Fehlermeldungen und die abgehakte Liste zurückgeben. Daraus entstehen die Korrekturen.
- Ist der Mac an eine Sitzung angehängt, lassen sich die Schritte 3.2 bis 3.6 auch von dort ausführen.
- Erst wenn alles aus [mac-test.md](mac-test.md) abgehakt ist und die Entscheidungen aus Abschnitt 5 stehen, gilt die Mac-Version als fertig (Gesamt-Gate). Danach kommt Phase 8, Windows.
