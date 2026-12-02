# Aufbau von DarkCAD

Dieses Dokument beschreibt, was gebaut ist. Was gebaut werden soll und warum, steht im [Plan](../phasenplan_v2.md), Abschnitt 4 und 5. Stand: Phase 0.

## Teile

| Ordner | Sprache | Aufgabe | Schnittstelle nach außen |
|---|---|---|---|
| `core/` | Python | Der Kern. Hier steht alle Fachlogik. | Kommandozeile `darkcad` |
| `protocol/` | Protobuf | Der Vertrag zwischen Kern und Oberfläche | `.proto`-Dateien, Schema-ID, feste Beispiel-Bytes |
| `gateway/` | Rust | Übergabe: reicht den Zustand des Kerns an das Fenster und nimmt Befehle an. Entscheidet nichts Fachliches. | `darkcad_gateway::start`, dazu das Programm `darkcad-gateway` |
| `frontend/` | TypeScript, React | Die Oberfläche. Zeigt an, was der Kern liefert. | die gebaute Seite in `dist/` |
| `app/` | Rust, Tauri | Das Fenster. Startet das Gateway und damit den Hintergrunddienst. | das Programm `darkcad-app` |
| `checks/` | Python | Maschinelle Prüfung der Bauregeln und die Gegenprobe | `bauregeln.py`, `gegenprobe.py` |

Kein Teil benutzt Quelltext eines anderen. Gemeinsam ist nur `protocol/`. Einzige Ausnahme: Die App bindet das Gateway als Bibliothek ein und benutzt davon nur `start`.

## Wer mit wem spricht

```
Fenster (app) ── zeigt ──▶ Oberfläche (frontend)
     │                          │  eine WebSocket-Verbindung: Zustand per Push
     │                          │  ein POST je Befehl: Antwort ist eine Quittung
     ▼                          ▼
Gateway (gateway, im Prozess der App)
     │  startet als Kindprozess, liest Rahmen von dessen Standardausgabe
     ▼
Hintergrunddienst (core: darkcad dienst)
     │  überwacht die Ablage, sendet nur bei Änderung
     ▼
Ablage
```

- **Kern → Gateway:** Der Hintergrunddienst schreibt Protobuf-Nachrichten `EngineFrame` auf seine Standardausgabe, jede mit 4 Byte Länge davor. Die erste ist ein `EngineHello` mit Schema-ID und Generation. Die Generation steigt bei jedem Start und ist in den App-Daten gespeichert.
- **Gateway → Oberfläche:** eine WebSocket-Verbindung auf `/ws/v1/gateway`. Je Thema hält das Gateway nur den letzten Wert. Die Oberfläche übernimmt einen Wert nur, wenn Generation und Folge größer sind als beim letzten.
- **Oberfläche → Gateway:** ein `POST /api/v1/command` je Befehl, mit Anfrage-ID und erwarteter Version. In Phase 0 steht noch keine Aktion in der Erlaubnisliste. Jeder Befehl wird abgelehnt.
- **Kein Polling:** Der Dienst sendet nur bei Änderung. In der Oberfläche holt kein Timer Daten.

## Zugriffsschutz

- Das Gateway lauscht nur auf `127.0.0.1`, auf einem zufälligen Port.
- Die App erzeugt bei jedem Start ein Geheimnis und gibt es ihrem Fenster im Fragment der Adresse mit (`#secret=…`). Die Seite nimmt es beim Laden heraus und sendet es genau einmal, an `GET /api/v1/session`. Ohne das Geheimnis gibt es keine Sitzung.
- Danach gelten Sitzungs-Cookie, CSRF-Token bei jedem Befehl und die Prüfung von Host und Herkunft bei HTTP und WebSocket.
- Die Seite kann die App nicht aufrufen: Es ist keine Tauri-Capability definiert.
- Das Geheimnis der App erreicht den Hintergrunddienst nie.

## Prozesse

| Fall | Verhalten | Wo |
|---|---|---|
| Die App wird ein zweites Mal gestartet. | Der zweite Start endet sofort. Die laufende App zeigt ihr Fenster. | `app/src/main.rs` |
| Die App endet. | Das Gateway schließt die Standardeingabe des Dienstes und wartet, bis er weg ist. | `gateway/src/feed.rs` |
| Die App wird hart beendet. | Der Dienst sieht seine geschlossene Standardeingabe und beendet sich. | `core/src/darkcad/reporter/service.py` |
| Der Dienst stürzt ab. | Das Gateway meldet die Themen als „Quelle getrennt“ und startet ihn neu. | `gateway/src/feed.rs` |
| Der Dienst stürzt wiederholt ab. | Das Gateway startet ihn nicht weiter. Die App zeigt den Grund in einem Dialog des Systems. | `gateway/src/feed.rs`, `app/src/main.rs` |

## Wo das Produkt steht

Gateway, Echtzeitschicht und Bausteine sind allgemein. Was nur DarkCAD betrifft, steht je Teil an einer Stelle:

| Teil | Stelle |
|---|---|
| Vertrag | `protocol/schemas/darkcad/v1/`, dazu die Themen-Tabelle in `topics.proto` |
| Gateway | `gateway/src/darkcad.rs` |
| Oberfläche | `frontend/src/features/darkcad/`, dazu `core/realtime/topicTable.ts` |

Die Themen-Tabelle steht an drei Stellen: im Vertrag, im Gateway und in der Oberfläche. `checks/bauregeln.py` prüft, dass sie gleich sind.

## Schichten des Kerns

Eine Schicht kennt nur die Schichten über ihr in dieser Liste. `lint-imports` bricht ab, wenn ein Import das verletzt.

1. `domain` – Begriffe ohne Dateizugriff
2. `store` – Ablage lesen und überwachen
3. `state` – App-Daten
4. `services` – die Aufgaben
5. `reporter` – baut die Rahmen für das Gateway
6. `cli` – einziger Eingang

Erzeugte Protobuf-Typen stehen nur in `reporter` und `cli`. Die übrigen Schichten aus dem Plan (`gate`, `connectors`, `agents`, `mcp`) entstehen in ihren Phasen.

## Bauen und testen

Voraussetzungen: `uv`, Node 22, Rust. Unter Linux für das Fenster zusätzlich `libwebkit2gtk-4.1-dev`, `libgtk-3-dev`, `librsvg2-dev`.

| Teil | Befehle, im Ordner des Teils |
|---|---|
| Kern | `uv sync --locked`, `uv run pytest`, `uv run ruff check .`, `uv run mypy`, `uv run lint-imports` |
| Gateway | `cargo test --locked`, `cargo clippy --locked --all-targets -- -D warnings` |
| Oberfläche | `npm ci`, `npm run test`, `npm run lint`, `npm run type-check`, `npm run build` |
| Ende zu Ende | in `frontend/`: `npm run test:e2e` (braucht den gebauten Kern, das gebaute Gateway und die gebaute Oberfläche) |
| App | `cargo test --locked` (braucht den Kern und die gebaute Oberfläche; unter Linux mit `dbus-run-session -- xvfb-run -a` davor) |
| Bauregeln | im Hauptordner: `python3 checks/bauregeln.py` und `python3 checks/gegenprobe.py` |

Die App ohne Bundle starten, im Ordner `app/`:

```bash
DARKCAD_GATEWAY_SERVICE_PROGRAM="$PWD/../core/.venv/bin/darkcad" \
DARKCAD_GATEWAY_SERVICE_ARGS=dienst \
DARKCAD_GATEWAY_STATIC_DIR="$PWD/../frontend/dist" \
cargo run
```

Nach einer Änderung am Vertrag: `uv run python scripts/gen_proto.py` in `core/`, `npm run gen` in `frontend/`, `bash protocol/scripts/schema-id.sh` im Hauptordner und `uv run python scripts/gen_golden.py` in `core/`.
