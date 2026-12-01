# DarkCAD

Die Schnittstelle zwischen KI (Claude und andere) und FreeCAD: Die KI arbeitet nur über DarkCAD, hält sich an die Regeln je Rubrik und Projekt und legt am Ende mit **CAD Lock** immer dieselben Zeichnungen ab (STEP, Explosionszeichnung, DXF von allen Seiten).

- **Plan:** [phasenplan_v2.md](phasenplan_v2.md)
- **Design-Vorlage:** [DarkCAD.html](DarkCAD.html) ist ein Klickdummy mit Beispielprojekten. Er wurde am 01.12.2026 eingefroren. Zum Ansehen die Datei im Browser öffnen. Die 3D-Vorschau lädt three.js und OpenCascade aus dem Internet.
- **Vorgänger:** [referenz/freecad-ki/](referenz/freecad-ki/) enthält die Quellen der heutigen FreeCAD KI (`fc-mcp`, `fc-connect`). Sie liegen nur zum Nachlesen dort. DarkCAD löst sie ab.
- **Vorlage KI-Fenster:** [referenz/darkma-ai-terminal/](referenz/darkma-ai-terminal/) enthält die Auswahl aus dem Darkma-AI-Terminal, nach der das KI-Fenster von DarkCAD gebaut wird.
- **Vorlage Aufbau:** [referenz/darkbot-architektur/](referenz/darkbot-architektur/) enthält die Auswahl aus dem DarkBot-Architektur-Kit. DarkCAD wird nach dieser Architektur gebaut.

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

## Tests

Die Tests brauchen Playwright mit Chrome.

```bash
node design/tests/klicktest.cjs "$PWD/DarkCAD.html" <bilderordner> [chrome|webkit]
node design/tests/schmal_test.cjs "$PWD/DarkCAD.html" <bilderordner>
node design/tests/fcstd_test.cjs "$PWD/DarkCAD.html" <eine-echte-datei.FCStd> <bilderordner>
```
