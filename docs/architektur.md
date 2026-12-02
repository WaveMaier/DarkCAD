# Aufbau von DarkCAD

Dieses Dokument beschreibt, was gebaut ist. Was gebaut werden soll und warum, steht im [Plan](../phasenplan_v2.md), Abschnitt 4 und 5. Stand: Phase 2. Die Tür für die KI ist in [tuer.md](tuer.md) beschrieben.

## Teile

| Ordner | Sprache | Aufgabe | Schnittstelle nach außen |
|---|---|---|---|
| `core/` | Python | Der Kern. Hier steht alle Fachlogik. | Kommandozeile `darkcad` |
| `protocol/` | Protobuf | Der Vertrag zwischen Kern und Oberfläche | `.proto`-Dateien, Schema-ID, feste Beispiel-Bytes |
| `gateway/` | Rust | Übergabe: reicht den Zustand des Kerns an das Fenster und nimmt Befehle an. Entscheidet nichts Fachliches. | `darkcad_gateway::start`, dazu das Programm `darkcad-gateway` |
| `frontend/` | TypeScript, React | Die Oberfläche. Zeigt an, was der Kern liefert. | die gebaute Seite in `dist/` |
| `app/` | Rust, Tauri | Das Fenster. Startet das Gateway und damit den Hintergrunddienst. | das Programm `darkcad-app` |
| `checks/` | Python | Maschinelle Prüfung der Bauregeln und die Gegenprobe | `bauregeln.py`, `gegenprobe.py` |

Kein Teil benutzt Quelltext eines anderen. Gemeinsam ist nur `protocol/`. Einzige Ausnahme: Die App bindet das Gateway als Bibliothek ein. Sie benutzt davon die Einstellungen (`GatewayConfig`), `start` und den Griff auf das laufende Gateway (`Gateway`).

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
- Die App erzeugt bei jedem Start ein Geheimnis und gibt es ihrem Fenster im Fragment der Adresse mit (`#secret=…`). Die Seite nimmt es beim Laden aus der Adresse, hält es nur im Speicher und sendet es an genau eine Stelle: `GET /api/v1/session`, jedes Mal, wenn sie eine Sitzung öffnet. Ohne das Geheimnis gibt es keine Sitzung.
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
| Ein Teil des Dienstes fällt aus, etwa die Überwachung der Ablage. | Der Dienst beendet sich sofort, statt stumm weiterzulaufen. Das Gateway startet ihn neu. | `core/src/darkcad/reporter/service.py` |
| Die App kann nicht starten. | Sie zeigt den Grund in einem Dialog des Systems und endet. | `app/src/main.rs` |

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

| Schicht | Aufgabe |
|---|---|
| `domain` | Begriffe und Regeln ohne Dateizugriff: Namensregel, Projekt, Revision, Regeln, Version, Befehl und Quittung, Historie als Text, Prüfbericht, Stand von Prüfbericht und Ausgaben, Zugang |
| `store` | die Ablage. `store/files.py` ist die einzige Stelle im Kern, die Dateien schreibt. |
| `state` | die App-Daten: Dateisperren, Quittungen, laufende Vorgänge, Passwort-Hash, Fingerabdruck des App-Geheimnisses |
| `gate` | die Tür: erlaubt oder abgelehnt, mit Klartext |
| `connectors` | die Schnittstelle der Anschlüsse und der Anschluss FreeCAD |
| `services` | die Aufgaben: Projekt anlegen, neue Revision, Regeln ändern, Historie, Prüfbericht annehmen, CAD Lock, Entsperren, die Sitzung einer KI an der Tür |
| `reporter`, `mcp` | bauen die Rahmen für das Gateway; MCP-Server für die KI |
| `cli` | einziger Eingang für Befehle |

`reporter`, `mcp` und `cli` rufen nur `services` auf, nie `state` oder `store`. Erzeugte Protobuf-Typen stehen nur in `reporter` und `cli`. Die Schicht `agents` aus dem Plan entsteht in Phase 6.

## Wie der Kern ändert

Jede Änderung der Ablage ist ein Befehl und läuft durch eine Funktion: `services/commands.py`, `run`.

1. Der Befehl nimmt seine Dateisperren, immer in derselben Reihenfolge. Die Wartezeit ist begrenzt. Wer nicht drankommt, erfährt, wer gerade schreibt.
2. Ein unterbrochener CAD Lock oder ein unterbrochenes Entsperren derselben Revision wird zuerst zu Ende gebracht.
3. Gibt es zur Anfrage-ID schon eine Quittung, kommt dieselbe Quittung zurück. Gehört die Anfrage-ID zu einem anderen Befehl, wird abgelehnt.
4. Der Befehl nennt die Version, die er gesehen hat. Steht inzwischen etwas anderes in der Ablage, wird abgelehnt.
5. Der Kern schreibt einen Vermerk mit dem geplanten Ergebnis, führt aus und schreibt die Quittung. Endet der Prozess dazwischen, entscheidet beim nächsten Versuch der Stand der Ablage, ob schon ausgeführt wurde.

| Was | Wie es ganz oder gar nicht geschieht |
|---|---|
| eine Datei schreiben | unter anderem Namen schreiben, dann umbenennen |
| Projekt oder Revision anlegen | in einem unfertigen Ordner bauen, dann umbenennen. Unfertiges beginnt mit `.darkcad-` und wird von keinem Leser gesehen. |
| CAD Lock, Entsperren | Vorgangsdatei in den App-Daten. Der nächste Zugriff auf die Revision oder der nächste Start der App bringt den Vorgang zu Ende. |

Der Sperrzustand einer Revision ist ihr Schreibschutz: Keiner der Ordner `Inputs/`, `FreeCAD/`, `Outputs/`, `Rules/` ist beschreibbar. Eine Statusdatei gibt es nicht. Unter Windows lehnt der Kern CAD Lock bis zur Windows-Version mit Klartext ab.

Die Version einer Regeldatei ist die Prüfsumme ihrer Regeln. Die Version einer Revision ist die Prüfsumme aus Sperrzustand, Modell, Regeln, Inputs und Outputs. Die Historie gehört nicht dazu.

## Kommandozeile

`darkcad --help` nennt alle Befehle. Jeder ändernde Befehl braucht eine neue Anfrage-ID (`--anfrage`) und, außer beim Anlegen, die gesehene Version (`--erwartet`). Geheimnisse kommen über die Standardeingabe, eine Zeile je Wert, nie als Argument.

| Befehl | Zweck |
|---|---|
| `projekte`, `projekt <Nr>` | Übersicht; Stand einer Revision mit ihrer Version |
| `projekt-anlegen`, `revision-anlegen <Nr>` | neues Projekt mit `Rev1.0`; nächste Revision |
| `regeln`, `regel-hinzufuegen`, `regel-aendern`, `regel-loeschen` | Regeln einer Rubrik (`--rubrik`), für Zeichnungen (`--zeichnungen`) oder eines Projekts (`--projekt`) |
| `historie <Nr>` | Historie einer Revision |
| `sperren <Nr>`, `entsperren <Nr>` | CAD Lock und Entsperren. Nur aus der App: ihr Geheimnis kommt über die Standardeingabe. |
| `zugang-aendern` | Benutzer und Passwort zum Entsperren ändern |
| `mcp` | die Tür für eine KI |
| `freecad-oeffnen <Nr>` | öffnet eine Revision in FreeCAD, vor jeder KI |
| `bruecke` | der eingebaute Server der FreeCAD-Bridge. Die Tür startet ihn selbst. |
| `dienst` | der Hintergrunddienst |

Endet ein Befehl mit Code 3, hat der Kern ihn abgelehnt. Auf der Fehlerausgabe steht dann `Abgelehnt (<Code>): <Klartext>`.

## Bauen und testen

Alle Tests auf einmal, auf dem eigenen Rechner: `checks/alles-testen.sh`. Bei GitHub läuft nur ein kleiner Teil (Entscheidung E12).

Voraussetzungen: `uv`, Node 22 und Rust über `rustup` (die Version steht in `rust-toolchain.toml`). Unter Linux für das Fenster zusätzlich `libwebkit2gtk-4.1-dev`, `libgtk-3-dev`, `librsvg2-dev`.

| Teil | Befehle, im Ordner des Teils |
|---|---|
| Kern | `uv sync --locked`, `uv run pytest --cov`, `uv run ruff check .`, `uv run mypy`, `uv run lint-imports`, `uv run vulture` |
| Gateway | `cargo test --locked`, `cargo clippy --locked --all-targets -- -D warnings` |
| Oberfläche | `npm ci`, `npm run test`, `npm run lint`, `npm run lint:unused`, `npm run type-check`, `npm run build` |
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

Die Tabelle der Projektnamen (`protocol/golden/namen.json`) entsteht aus der eingefrorenen Vorlage: `node protocol/scripts/namen-tabelle.mjs`.

Nach einer Änderung am Vertrag: `uv run python scripts/gen_proto.py` in `core/`, `npm run gen` in `frontend/`, `bash protocol/scripts/schema-id.sh` im Hauptordner und `uv run python scripts/gen_golden.py` in `core/`.
