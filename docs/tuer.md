# Die Tür

Die Tür ist der einzige Weg einer KI zu FreeCAD: der MCP-Server `darkcad mcp`. Jede KI startet ihren eigenen. Was die Tür erzwingt, steht im [Plan](../phasenplan_v2.md), Abschnitt 5.1 und 5.2. Dieses Dokument beschreibt, wie sie gebaut ist.

## Aufbau

```
KI ── MCP über stdio ──▶ darkcad mcp ── Tür ──▶ darkcad bruecke ──▶ Bridge in FreeCAD
                         (mcp.py)   (services/door.py,     (der eingebaute Server der
                                     gate.py)               Robust MCP Bridge, 0.8.0)
```

| Teil | Datei | Aufgabe |
|---|---|---|
| MCP-Server | `core/src/darkcad/mcp.py` | Nachrichten lesen und beantworten. Endet nie an einem Fehler. |
| Türdienst | `core/src/darkcad/services/door.py` | eine Sitzung: Projekt öffnen, Aufruf prüfen, durchreichen, Historie schreiben |
| Entscheidung | `core/src/darkcad/gate.py` | erlaubt oder abgelehnt, mit Klartext. Kennt kein FreeCAD und liest keine Datei. |
| Sitzungen | `core/src/darkcad/state/sessions.py` | wer verbunden ist, in welcher Rolle, an welcher Revision; aktive Revision |
| Anschluss FreeCAD | `core/src/darkcad/connectors/freecad/` | Werkzeugliste, Einstufung, Verbindung zum Bridge-Server |

## Werkzeuge

- Die Werkzeuge von FreeCAD kommen aus `connectors/freecad/tools.json`. Die Liste wird aus dem eingebauten Server erzeugt (`core/scripts/gen_bridge_tools.py`) und braucht kein laufendes FreeCAD. Deshalb bekommt eine KI ihre Liste sofort.
- Jedes der 175 Werkzeuge ist in `connectors/freecad/allowlist.py` eingestuft: ansehen, ändern, Datei lesen, Python oder gesperrt. Ein Test schlägt fehl, solange eines fehlt. Ein unbekanntes Werkzeug ist gesperrt.
- Gesperrte Werkzeuge werden nicht angeboten. Ein direkter Aufruf wird abgelehnt und sagt, was stattdessen geht.
- Die Werkzeuge von DarkCAD: `darkcad_projekte`, `darkcad_projekt_oeffnen`, `darkcad_regeln`, `darkcad_status`, für den Konstrukteur `darkcad_speichern`, `darkcad_material` und `darkcad_historie`, für den Prüfer `darkcad_pruefbericht` und die fünf Messwerkzeuge `darkcad_messen_teile`, `_wandstaerke`, `_bohrungen`, `_abstand` und `_kollision`. Für CAD Lock und Entsperren gibt es kein Werkzeug.
- Die Messwerkzeuge lesen die gespeicherte Modelldatei mit FreeCAD ohne Fenster und ändern nichts. Jede Antwort nennt die Prüfsumme des gemessenen Modells. CAD Lock benutzt dieselbe Auswertung.
- Ein Teil, das der Konstrukteur aus `Inputs/` einliest, kennzeichnet DarkCAD im Modell als Vorgabeteil. Es erscheint in der Explosionszeichnung, aber nicht in STEP und DXF.

## Ein Aufruf eines FreeCAD-Werkzeugs

1. Sitzung und Werkzeug prüfen: angehalten, kein Projekt offen, falsche Rolle, Revision übernommen, unbekannt, gesperrt, CAD Lock. Eine Ablehnung an dieser Stelle berührt FreeCAD nicht.
2. Die Sperre für FreeCAD nehmen. Ein Python-Aufruf nimmt zusätzlich die Sperre seiner Revision und die Sperre der Ablage: Solange er läuft, schreibt niemand sonst in die Ablage.
3. Die offenen Dokumente lesen. Ist das Modell nicht offen (FreeCAD wurde neu gestartet), öffnet die Tür den gespeicherten Stand und nennt der KI die verlorenen Aufrufe.
4. Das Ziel prüfen: nur das Modell des Projekts, keine fremden Dokumente, Dateien nur aus `Inputs/`.
5. Den Dokumentnamen setzen und durchreichen.
6. Nach Python: Abbild der Ablage und der App-Daten vergleichen (Name, Größe, Änderungszeit, Rechte). Hat sich mehr geändert als der Modellordner, arbeitet die Sitzung nicht weiter, und der Verstoß steht in der Historie.
7. In die Historie schreiben: jeden Aufruf, jeden Python-Block im Wortlaut, jede Ablehnung.

## Rollen und Bindung

- Eine KI von außen ist Konstrukteur. Eine Sitzung, die DarkCAD selbst startet, bekommt ihre Rolle über ein einmaliges Ticket (`DARKCAD_MCP_TICKET`). Kein Werkzeug nimmt eine Rolle an.
- In FreeCAD ist höchstens eine Revision aktiv. Öffnet ein weiterer Konstrukteur dieselbe Revision, übernimmt er. Der frühere wird beim nächsten Aufruf abgelehnt und muss neu öffnen. Eine andere Revision wird abgelehnt, solange dort jemand arbeitet.
- Der Benutzer hat Vorrang: `darkcad freecad-oeffnen <Nr>` (in der App „In FreeCAD öffnen“) übernimmt immer.
- Eine Sitzung lebt, solange ihr Prozess ihre Dateisperre hält.

## Test ohne FreeCAD

`core/tests/fake_freecad.py` stellt den Bridge-Server und FreeCAD nach. Die Umgebungsvariable `DARKCAD_BRIDGE_SERVER` nennt das Programm, das die Tür statt des eingebauten Servers startet (ein Argument je Zeile). `core/tests/test_door.py` fährt damit `darkcad mcp` als echten Prozess.
