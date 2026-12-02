# CAD Lock: Ablauf im Programm

Der Plan legt den Ablauf fest (Abschnitt 5.3 und 5.4). Hier steht, wo er im Kern liegt.

| Schritt | Wo |
|---|---|
| Nur aus der laufenden App, nur mit gültigem Prüfbericht | `services/release.py`, `lock` |
| Sperren: FreeCAD, die Revision, die Regeln, die Ablage | `services/commands.py`, `state/locks.py` |
| Ungespeicherte Änderungen in FreeCAD beenden CAD Lock | `release._open_and_saved` |
| Ausgaben erzeugen, außerhalb der Ablage: in den App-Daten unter `operations/<Revision>.prepared` | `connectors/freecad/connector.py`, `make_outputs` |
| In FreeCAD ohne Fenster: Teile prüfen, STEP, sechs DXF, Linien der Explosionszeichnung | `connectors/freecad/modell.py` |
| PDF der Explosionszeichnung, ohne Browser | `connectors/freecad/drawing.py` |
| Nachweis: STEP zurücklesen, jede DXF zurücklesen | `connector._prove_step`, `_prove_dxf` |
| Prüfsummen erneut vergleichen | `release._make_outputs` |
| `Outputs/` tauschen, Historie schreiben, Schreibschutz setzen | `release.recover`, `store/projects.py` (`replace_outputs`), `store/protection.py` |

Ab dem Tauschen ist CAD Lock ein Vorgang mit Vorgangsdatei. Bricht er ab, bringt ihn der nächste Zugriff auf die Revision zu Ende. Bricht er vorher ab, ist die Ablage unverändert.

Die Messwerkzeuge des Prüfers (`services/measuring.py`) benutzen dieselbe Auswertung in `modell.py`.

## Mit echtem FreeCAD ausprobieren

FreeCAD steht am üblichen Ort oder in den Einstellungen (`freecad = "<Ort>"` in `settings.toml` der App-Daten). Dann erzeugt `darkcad sperren` die acht Dateien wirklich. Die Tests im Repo benutzen dafür einen Ersatz (`core/tests/fake_freecadcmd.py`).
