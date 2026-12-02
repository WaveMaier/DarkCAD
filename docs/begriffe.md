# Begriffe

Ein Begriff hat genau eine Bedeutung, in Plan, Vertrag, Code und Oberfläche (Bauregel B13). Die Spalte „Im Code“ nennt den englischen Bezeichner, sobald es ihn gibt.

| Begriff | Bedeutung | Im Code |
|---|---|---|
| Ablage | Der Ordner `11_DarkCAD/` mit `Rules/` und `Projects/`. Einzige Stelle für Konstruktionsdaten. | `storage` |
| App-Daten | Ordner außerhalb der Ablage: Ort der Ablage, Einstellungen, Sitzungen, Sperren, Protokoll | `app data` |
| Rubrik | Art des Bauteils: Coverplate, Blech, Abschirmkäfig, Housing, Others. Jede Rubrik hat eine Regeldatei, außer Others. | – |
| Projekt | Ein Ordner mit fester, unveränderlicher Nummer in einer Rubrik. Enthält alle seine Revisionen. | – |
| Revision | Ein Stand eines Projekts (`Rev1.0`, `Rev2.0`). Hat eigenes Modell, eigene Projektregeln, eigene Historie, eigenen Prüfbericht und eigene Sperre. Gearbeitet wird immer in einer Revision. | – |
| Kennung | Name einer Revision: `<Nr>_<Name>_Rev<N>.0`. Steht im Dateinamen von Modell und Ausgaben. | – |
| Regel | Eine Zeile einer Regeldatei. Die Reihenfolge der Zeilen ist die Nummer der Regel. | – |
| Tür | Der einzige Weg einer KI zu FreeCAD: `darkcad mcp`. Entscheidet für jeden Werkzeugaufruf erlaubt oder abgelehnt. | – |
| Konstrukteur | Der Agent, der das Modell baut und ändert | – |
| Prüfer | Der Agent, der das gespeicherte Modell unabhängig gegen alle Regeln prüft und den Prüfbericht schreibt | – |
| Prüfbericht | Ergebnis des Prüfers je Regel: erfüllt, nicht erfüllt oder nicht prüfbar. Voraussetzung für CAD Lock. | – |
| CAD Lock | Der Benutzer gibt eine Revision frei: DarkCAD erzeugt STEP, Explosionszeichnung und 6 DXF und sperrt die Revision. Nur in der Oberfläche. | – |
| Sperre | Zustand einer Revision nach CAD Lock: Sie lässt sich nicht mehr ändern, bis der Benutzer entsperrt. | – |
| Dateisperre | Sperre des Betriebssystems, die eine schreibende Aufgabe für ihre Dauer hält. Kein Zustand einer Revision. | – |
| Hintergrunddienst | Der Prozess `darkcad dienst`, den die App startet. Meldet den Zustand des Kerns. | `background service` |
| Gateway | Die Übergabe zwischen Hintergrunddienst und Fenster | `gateway` |
| Thema | Ein benannter Zustand, den der Kern meldet und die Oberfläche abonniert | `topic` |
| Generation | Zähler, der bei jedem Start des Hintergrunddienstes steigt | `generation` |
| Befehl | Eine Änderung, die die Oberfläche auslöst, mit Anfrage-ID und erwarteter Version | `command` |
| Quittung | Die Antwort auf einen Befehl | `receipt` |
| Abfrage | Lesen einer Liste oder Datei auf eine Bedienung hin | `query` |
