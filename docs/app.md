# Die App: Oberfläche, Gateway, Kern

Wie die Seiten Projekte, Regeln und Settings an ihre Daten kommen (Plan, Abschnitt 4.1 und 5.6). Der Vertrag steht in `protocol/schemas/darkcad/v1/app.proto`.

## Drei Wege

| Weg | Wofür | Route des Gateways | Aufruf des Kerns |
|---|---|---|---|
| Thema | kleine Zustände, per Push | WebSocket `/ws/v1/gateway` | `darkcad dienst` sendet nur bei Änderung |
| Abfrage | Listen, seitenweise | `POST /api/v1/query` | `darkcad app-abfrage` |
| Befehl | jede Änderung | `POST /api/v1/command` | `darkcad app-befehl <Aktion>` |
| Datei lesen | Vorschau | `GET /api/v1/file` | `darkcad app-datei` |
| Datei hinzufügen | „+ Datei“ | `POST /api/v1/file` | `darkcad app-datei-hinzufuegen` |

Das Gateway liest keine der Nachrichten. Es prüft Sitzung, Herkunft, CSRF-Token und die Erlaubnisliste und reicht die Bytes weiter. Anfragen und Antworten sind Protobuf.

## Themen

| Nummer | Thema | Inhalt |
|---|---|---|
| 90 | `darkcad.status` | Version des Kerns, Zustand der Ablage |
| 91 | `darkcad.projects` | eine Version über alle Projekte und ihre Zahl |
| 92 | `darkcad.rules` | eine Version über die Regeldateien für alle Projekte |
| 93 | `darkcad.connection` | FreeCAD, seine Bridge, verbundene KIs, aktive Revision |
| 94 | `darkcad.clients` | die KI-Liste |
| 95 | `darkcad.ai` | KI-Fenster: Anmeldezustand, laufende Aufträge, Stand der Sitzungen |

Ändert sich die Version eines Themas, fragt die Oberfläche neu ab, was sie gerade zeigt. Ohne Bedienung und ohne Änderung sendet sie nichts. Der Hintergrunddienst beobachtet dafür die Ablage und die App-Daten. Er fragt nichts im Takt ab.

## Aktionen

`darkcad.project.create`, `darkcad.revision.create`, `darkcad.rule.add`, `darkcad.rule.change`, `darkcad.rule.delete`, `darkcad.freecad.open`, `darkcad.freecad.connect`, `darkcad.revision.lock`, `darkcad.revision.unlock`, `darkcad.client.enter`. Für das KI-Fenster: `darkcad.ai.chat.create`, `darkcad.ai.chat.set`, `darkcad.ai.prompt`, `darkcad.ai.stop`, `darkcad.ai.attachment.remove`, `darkcad.ai.login`, `darkcad.ai.logout`. Seine Anhänge laufen über `/api/v1/attachment`.

Nur bei `lock` und `unlock` gibt das Gateway das Geheimnis der App mit, als erste Zeile der Standardeingabe. Das Passwort zum Entsperren steht in den Parametern des Befehls, nie in einem Argument.

## Dateien

Eine Datei wird nie über einen Pfad benannt, nur über Projekt, Revision, Bereich (`inputs`, `freecad`, `outputs`) und Dateiname. Der Kern löst auf und lehnt alles ab, was keine einfache Datei in diesem Ordner ist. Das Modell kommt als STEP-Fassung, die FreeCAD ohne Fenster erzeugt und die in den App-Daten unter der Prüfsumme des Modells liegt.

## Im Quelltext

| Teil | Ort |
|---|---|
| Projektionen und Abfragen | `core/src/darkcad/services/overview.py` |
| Rahmen der Themen | `core/src/darkcad/reporter/` |
| Einstieg für das Gateway | `core/src/darkcad/appcalls.py` |
| Dateien einer Revision | `core/src/darkcad/services/revision_files.py` |
| Erlaubnisliste und Themen-Tabelle | `gateway/src/darkcad.rs` |
| Ein Aufruf des Kerns | `gateway/src/core.rs` |
| Routen | `gateway/src/command.rs`, `query.rs`, `files.rs` |
| Befehle, Abfragen und Dateien im Browser | `frontend/src/core/realtime/requests.ts` |
| Adapter, Store, Seiten | `frontend/src/features/darkcad/` |
| Vorschau: STEP in 3D, DXF in 2D | `frontend/src/features/darkcad/preview/` |
