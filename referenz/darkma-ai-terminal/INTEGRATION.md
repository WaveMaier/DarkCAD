# Darkma AI-Terminal – Export zur Übernahme in eine andere App

Stand: DarkBot `main` `1d7602ef`, 01.12.2026. Alle Dateien unter `repo/` liegen am selben Pfad wie im DarkBot-Repo. Unter `plan/` liegen der Bauplan und die freigegebene Klick-Vorlage.

## 1. Kurz: Ist das einfach zu übernehmen?

**Nicht als Drop-in.** Das AI-Terminal ist kein eigenständiges Modul, sondern quer durch die DarkBot-Architektur gebaut: React-GUI, Protobuf-Vertrag, Gateway, Terminal-Programm, native Rust-Owner, ein eigener AI-Dienst und ein MCP-Server. Jedes Teil spricht die DarkBot-Schichten links und rechts von sich.

Zwei Wege:

| Weg | Was man übernimmt | Passt, wenn |
|---|---|---|
| **A · ganzer Stapel** | alles unter `repo/`, dazu die DarkBot-Grundschichten (siehe §5) | die andere App dieselbe Architektur hat (Rust-Kern, Gateway, Protobuf über WebSocket, React) |
| **B · Vorlage und dünner Unterbau** (empfohlen) | GUI-Komponenten als Vorlage, Abo- und API-Anbindung nach dem Muster in §3, eigener kleiner Unterbau | die andere App anders gebaut ist |

Für Weg B sind die wertvollsten Teile: die GUI (`frontend/src/features/bsc/ai/`), die Ansteuerung von Claude Code (`bsc/engine/crates/execution/src/ai/harness.rs`, `bsc/ai-service/src/harness.rs`), die Key-Durchreichung mit Kostenzähler (`bsc/ai-service/src/lib.rs`, `ai/cost.rs`, `ai/budget.rs`, `ai/key.rs`) und der Vertrag (`ai.proto`).

## 2. Was drin ist

| Teil | Pfad unter `repo/` | Umfang | Aufgabe |
|---|---|---|---|
| GUI | `frontend/src/features/bsc/ai/` | rund 1.500 Zeilen TS/TSX/CSS | Fenster „Darkma" mit Reitern AI und Optimization: Sitzungen mit Gruppen, Chat-Verlauf, Modell, Effort, Thinking, Berechtigung, Anhänge, Freigaben, Key-Felder, Abo-Zustand, Kosten |
| Knopf | `frontend/src/shared/ui/DarkmaButton.tsx`, `darkma.css` | klein | ✦ AI oben rechts, öffnet das Fenster |
| Vom Fenster direkt genutzt | `frontend/src/core/realtime/bscControl.ts`, `bscQuery.ts`, `features/bsc/api/*`, `features/bsc/pages/useBscQuery.ts`, `useOwnerVersion.ts`, `useNowMs.ts`, `OriginReceipt.tsx`, `OptimizerSelection.tsx`, `V8.tsx`, `model/training.ts`, `health.ts`, `imports.ts`, `shared/ui/SecretField.tsx`, `graphite/tokens.css`, `app/projectRegistry.ts` | – | Befehle senden, Abfragen, Zustand, Stylesheet. Diese Dateien ziehen ihrerseits weitere Teile der DarkBot-App nach; mitgeliefert ist nur die erste Ebene. |
| Vertrag | `protocol/schemas/darkbot/bsc/v1/ai.proto` (+ `common.proto`), generiert `frontend/src/core/generated/darkbot/bsc/v1/ai_pb.ts` | 990 Zeilen, 52 Nachrichten | Zustand `bsc.ai.state`, Abfragen, Befehle `bsc.ai.*` |
| Native Owner | `bsc/engine/crates/execution/src/ai/` | rund 13.000 Zeilen mit Tests | Key-Datei, Einstellungen, Sitzungen und Verlauf, Kosten und Monatslimit, Programm-Gedächtnis, Freigaben, Anhänge, Rezepte, Terminal-Befehle `bsc ai …` |
| MCP-Server | `bsc/engine/crates/execution/src/mcp.rs` | 1.658 Zeilen | eigener stdio-Server; jedes Werkzeug ist ein Terminal-Aufruf; schreibende Werkzeuge nur mit Freigabe |
| AI-Dienst | `bsc/ai-service/` | rund 1.700 Zeilen ohne Tests | eigener Prozess: Key-Durchreichung auf Loopback, Harness-Worker mit Claude Code |
| Status | `bsc/engine/crates/qualification/src/status/ai.rs` | 729 Zeilen | baut `bsc.ai.state` und die Abfrage-Antworten für die GUI |
| Konfiguration | `bsc/config/ai.public.env` | – | alle Grenzen, Modelle, Ports, Harness-Version; kein Geheimnis |
| Gateway | `gateway/src/control.rs`, `http.rs`, `config.rs` | ganze Dateien als Referenz | Erlaubnisliste der 21 Aktionen `bsc.ai.*`, Geheimnis über die Standardeingabe, Anhänge; Stellen mit `grep -n "bsc.ai"` finden |
| Betrieb | `ops/darkbotctl`, `ops/bsc-control.sh` | als Referenz | Bau des AI-Dienstes, Start und Stopp als eigener launchd-Job |
| Entscheidungen | `bsc/docs/6_VORSCHLAEGE/ai_k04_harness_claude_code.md`, `ai_k10_mehrere_api_keys.md`, `ai_k19_code_haertung.md` | – | Harness und Abo-Regeln, mehrere API-Keys, Härtung |
| Plan | `plan/sniper_ai_optimizer_v3.md`, `plan/sniper_ai_optimizer_v3.html`, `repo/frontend/design/reference/bsc_sniper_ai_optimizer_v3_approved_20261121.html` | – | Bauplan v3.2 und freigegebene Klick-Vorlage |

## 3. Wie es zusammenhängt

```
GUI (React)  ──Befehl bsc.ai.* als Protobuf──▶  Gateway  ──Standardeingabe──▶  darkbotctl bsc ai …  ──▶  native Owner (<state>/ai/, binäre Records)
     ▲                                                                                                        │
     └──── Zustand bsc.ai.state über WebSocket ◀── Status-Reporter (status/ai.rs) liest die Owner ◀───────────┘

AI-Dienst (eigener Prozess, launchd)
  ├─ Harness-Worker: startet je Anfrage  claude -p --output-format stream-json --model … --mcp-config … --permission-mode …
  │     mit eigenem CLAUDE_CONFIG_DIR; einziger MCP-Server: darkbotctl bsc mcp <Sitzung>
  └─ Key-Durchreichung auf 127.0.0.1:BSC_AI_PASS_THROUGH_PORT (18781): setzt den API-Key ein, zählt die Kosten, prüft das Monatslimit
```

- **Jede Änderung ist ein Befehl** mit Anfrage-ID, erwarteter Version und Quittung. GUI, Terminal und MCP nutzen dieselben Befehle.
- **Die GUI rechnet nichts selbst.** Alle Werte (Kosten, Limit, Zustand) kommen aus den nativen Ownern.

## 4. API, Abo und Ollama

**Abo (Standard, `BSC_AI_DEFAULT_HARNESS_AUTH=SUBSCRIPTION_ONLY`)**
- Angemeldet wird im unveränderten Claude-Code-Binary von Anthropic (Version in `BSC_AI_HARNESS_VERSION`), nicht in der App: `darkbotctl bsc ai login` startet nur `claude auth login` mit eigenem `CLAUDE_CONFIG_DIR`. Das Token legt Claude Code selbst in den macOS-Schlüsselbund; App, Gateway und Dienst sehen es nie.
- Die App zeigt nur den Zustand (angemeldet, nicht angemeldet, läuft ab am …), gelesen aus `claude auth status`.
- **Regeln von Anthropic, auch für die andere App:** kein eigenes Anmeldefenster, kein Sammeln oder Durchreichen von Abo-Tokens, keine Abo-Nutzung für andere Personen. Ist die andere App für andere Nutzer gedacht, gilt dort nur der Weg mit API-Key. Einzelheiten und Quellen: `ai_k04_harness_claude_code.md`.

**API-Key**
- Liegt nur in einer privaten Datei (Rechte 0600, außerhalb des Repos), gesetzt über die Standardeingabe; er erscheint in keinem Record, Log oder Fehler (`ai/key.rs`).
- Bis zu `BSC_AI_KEY_SLOTS` (4) Keys; ist einer ohne Guthaben oder abgelehnt, geht dieselbe Anfrage mit dem nächsten (`ai_k10_mehrere_api_keys.md`).
- Die Durchreichung lässt nur `POST /v1/messages` und `GET /v1/models` durch und prüft vor jeder Anfrage das Monatslimit.
- Preise je Modell und Stand in `ai.public.env` (`BSC_AI_PRICES_AS_OF`) und `ai/cost.rs`.

**Ollama:** als zweiter Anbieter in den Einstellungen vorgesehen (`BSC_AI_OLLAMA_PORT`, `ai/settings.rs`).

## 5. Was eine andere App für Weg A zusätzlich braucht

- Rust-Crates `darkbot-bsc-record` (binäre Records) und `darkbot-bsc-execution` (Feature `runtime`); der AI-Dienst hängt per Pfad daran (`bsc/ai-service/Cargo.toml`).
- Das Terminal-Programm `darkbotctl` und den Status-Reporter.
- Das Gateway mit Erlaubnisliste und Geheimnis-Weg.
- Die DarkBot-Echtzeitschicht im Frontend (Topics, Abfragen, Befehle, Versionen) und das Graphite-Stylesheet.
- macOS (launchd, Schlüsselbund) und das Claude-Code-Binary in der festgelegten Version.

Ohne diese Teile übersetzt der Code nicht. Für Weg B ersetzt man sie durch die eigenen Schichten der anderen App.

## 6. Nicht im Export

- Keine Keys, keine Abo-Tokens, keine Sitzungsverläufe, keine Anhänge, keine Zustandsordner. In den Tests stehen nur Platzhalter-Keys wie `sk-ant-TESTKEY-…`.
- Kein Claude-Code-Binary, keine `node_modules`, keine Build-Ergebnisse.
- Die übrigen Teile der DarkBot-App, die die mitgelieferten Hilfsdateien nachziehen.
