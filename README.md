# DarkCAD

Die Schnittstelle zwischen KI (Claude und andere) und FreeCAD: Die KI arbeitet nur über DarkCAD, hält sich an die Regeln je Rubrik und Projekt und legt am Ende mit **CAD Lock** immer dieselben Zeichnungen ab (STEP, Explosionszeichnung, DXF von allen Seiten).

- **Plan:** [phasenplan_v2.md](phasenplan_v2.md)
- **Aufbau:** [docs/architektur.md](docs/architektur.md) beschreibt, was gebaut ist, und wie man es baut und testet. [docs/begriffe.md](docs/begriffe.md) legt die Begriffe fest, [docs/entscheidungen/](docs/entscheidungen/) die Entscheidungen E1 bis E12.
- **Design-Vorlage:** [DarkCAD.html](DarkCAD.html) ist ein Klickdummy mit Beispielprojekten. Er wurde am 01.12.2026 eingefroren. Zum Ansehen die Datei im Browser öffnen. Die 3D-Vorschau lädt three.js und OpenCascade aus dem Internet.
- **Vorgänger:** [referenz/freecad-ki/](referenz/freecad-ki/) enthält die Quellen der heutigen FreeCAD KI (`fc-mcp`, `fc-connect`). Sie liegen nur zum Nachlesen dort. DarkCAD löst sie ab.
- **Vorlage KI-Fenster:** [referenz/darkma-ai-terminal/](referenz/darkma-ai-terminal/) enthält die Auswahl aus dem Darkma-AI-Terminal, nach der das KI-Fenster von DarkCAD gebaut wird.
- **Vorlage Aufbau:** [referenz/darkbot-architektur/](referenz/darkbot-architektur/) enthält die Auswahl aus dem DarkBot-Architektur-Kit. DarkCAD wird nach dieser Architektur gebaut.

## Stand

Die Phasen 0 bis 6 des Plans sind gebaut: Kern, Tür für die KIs, Anbindung an FreeCAD, CAD Lock mit den Ausgaben, die App mit den Seiten Projekte, Regeln und Settings, die Vorschau und das KI-Fenster. Für Phase 7 liegen der Bau der Mac-App und der Installationsbefehl bereit. Was noch aussteht, ist der Test auf dem Mac mit echtem FreeCAD, echtem Claude Code und echten KIs.

Getestet wird vollständig auf dem Mac: `checks/alles-testen.sh`. Bei GitHub läuft nur ein kleiner Teil.

## Auf dem Mac bauen und installieren

Die ganze Reihenfolge vom Repo bis zum ersten echten Projekt, mit dem, was noch ungeprüft ist: [docs/uebergabe.md](docs/uebergabe.md).

Die App mit allem bauen, was sie braucht. Ergebnis ist eine DMG unter `app/target/release/bundle/dmg/`:

```bash
packaging/app-bauen.sh
```

Die gebaute App nach `/Applications` legen und den Ort der Ablage eintragen:

```bash
packaging/installieren.sh --von app/target/release/bundle/dmg/*.dmg
```

Sobald eine Version bei GitHub liegt, genügt ein Befehl. Er lädt die DMG, prüft ihre Prüfsumme und installiert sie:

```bash
curl -fsSL https://raw.githubusercontent.com/WaveMaier/DarkCAD/main/packaging/installieren.sh | bash
```

Danach in DarkCAD unter Settings bei jeder KI „Eintragen“ klicken. Die alte App „FreeCAD KI“ entfernt dieser Befehl. Er zeigt zuerst, was er entfernen würde, und fragt nach:

```bash
packaging/freecad-ki-abloesen.sh
```

Für das KI-Fenster wird einmalig die feste Version von Claude Code eingetragen: [docs/ki-fenster.md](docs/ki-fenster.md).

| Ordner | Inhalt |
|---|---|
| `core/` | der Kern in Python, Programm `darkcad` |
| `protocol/` | der Protobuf-Vertrag zwischen Kern und Oberfläche |
| `gateway/` | die Übergabe in Rust |
| `frontend/` | die Oberfläche in React |
| `app/` | das Fenster (Tauri) |
| `checks/` | maschinelle Prüfung der Bauregeln |
| `packaging/` | Bau des Kerns als eigenständiges Programm, Bau der App, Installation |
| `docs/` | Aufbau, Begriffe, Entscheidungen, [die App](docs/app.md), [CAD Lock](docs/cad-lock.md), [das KI-Fenster](docs/ki-fenster.md) |
| `design/`, `DarkCAD.html` | die eingefrorene Design-Vorlage |
| `referenz/` | Vorlagen zum Nachlesen. Der Bau liest nichts daraus. |

## Vorlage bauen

```bash
python3 -I design/bauen.py
```

Der Befehl setzt `design/vorlage.html`, das DarkBot-Graphite-Stylesheet (`design/stylesheet/`) und die Beispieldateien (`design/beispiele/`) zu `DarkCAD.html` im Hauptordner zusammen.

## Beispiele neu erzeugen

```bash
DC_OUT=design/beispiele /Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd design/beispiele/erzeugen.py
node design/beispiele/explosion_pdf.cjs design/beispiele design/beispiele/Explosionszeichnung.pdf 1_Abschirmhaube_Rev1_0
```

## Tests der Vorlage

Die Tests brauchen Playwright mit Chrome. Sie gehören zur eingefrorenen Vorlage und zählen nicht zur Abnahme des Programms. Die Tests des Programms stehen in [docs/architektur.md](docs/architektur.md).

```bash
node design/tests/klicktest.cjs "$PWD/DarkCAD.html" <bilderordner> [chrome|webkit]
node design/tests/schmal_test.cjs "$PWD/DarkCAD.html" <bilderordner>
node design/tests/fcstd_test.cjs "$PWD/DarkCAD.html" <eine-echte-datei.FCStd> <bilderordner>
```
