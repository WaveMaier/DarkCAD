# DarkBot-Architektur: Protobuf vom Backend bis zur GUI, ohne Polling

Stand: DarkBot `main` `e346ebce`, 01.12.2026. Der Code unter `code/` liegt an denselben Pfaden wie im DarkBot-Repo.

## 0. Kurzfassung

Ein natives Backend hält jeden Zustand bei genau einem Besitzer. Ein Reporter macht daraus eine öffentliche Protobuf-Projektion und schiebt sie über einen Unix-Socket an ein Gateway. Das Gateway hält je Thema nur den letzten Wert und schiebt ihn über **eine** WebSocket-Verbindung an alle Browser, die das Thema abonniert haben. Der Browser fragt nie von sich aus nach.

Befehle gehen den umgekehrten Weg als einzelner HTTP-POST mit Protobuf-Körper. Ihr Ergebnis kommt als Quittung zurück und erscheint danach im nächsten Zustand. Große oder blätternde Daten holt die GUI mit einer Abfrage, aber nur dann, wenn sich die Version des zuständigen Besitzers geändert hat.

```
 natives Backend          Reporter                   Gateway (Rust, axum)                Browser (React)
 ───────────────          ────────                   ────────────────────                ───────────────
 Besitzer schreibt  ──▶   liest Besitzer-Dateien ──▶ Unix-Socket: EngineFrame   ──▶ Hub: 1 Wert je Thema ──WebSocket──▶ TopicState ─▶ Adapter ─▶ Store ─▶ Seite
 typisierte Records       baut Protobuf-Projektion   (Hello, StateFull)              (send_if_modified)   StateFull     Apply-Regel   fromBinary   zustand
                                                                                                                     
 Besitzer entscheidet ◀── Controller (darkbotctl) ◀── POST /api/v1/command  ◀──────────────────────────────────────── Befehl (CommandRequest)
 schreibt Quittung        feste Argumente, stdin      Sitzung, CSRF, Allowlist                                          Antwort (CommandResponse)

 Besitzer-Dateien   ◀──   Reporter --query      ◀──  POST /api/v1/<projekt>/query  ◀──────────────────────────────── Abfrage, nur bei neuer Besitzer-Version
```

## 1. Grundregeln

1. **Protobuf ist der einzige Vertrag zwischen Backend und GUI.** Rust und TypeScript werden aus denselben `.proto`-Dateien erzeugt; handgeschriebene Codecs sind verboten. Kein JSON auf diesem Weg, kein `google.protobuf.Any`.
2. **Kein Polling im Browser.** Zustand kommt per Push. Abfragen laufen nur auf eine Bedienung des Nutzers, beim Öffnen einer Ansicht oder wenn sich eine Besitzer-Version ändert, nie auf einen Timer.
3. **Ein Besitzer je Zustand.** Nur der native Besitzer schreibt und entscheidet. Reporter und Gateway lesen, rechnen nichts Fachliches und entscheiden nichts.
4. **GUI = Terminal.** Jeder Befehl der GUI ist ein fester Aufruf des Terminal-Programms. Was die GUI kann, kann man auch im Terminal.
5. **Jede Änderung ist ein Befehl** mit Anfrage-ID (UUID), erwarteter Version (Compare-and-Swap) und Quittung. Dieselbe ID noch einmal liefert dieselbe Quittung, keine zweite Ausführung.
6. **Die GUI rechnet nichts selbst.** Jeder angezeigte Wert stammt aus der Projektion des Besitzers.
7. **Keine Geheimnisse im Browser.** Schlüssel liegen in privaten Dateien beim Backend; ein Geheimnis geht nur über die Standardeingabe an den Controller.
8. **Kein Mock, keine Parallelarchitektur, kein Hardcoding.** Grenzen und Werte kommen aus der Konfiguration des Besitzers.

## 2. Der Protobuf-Vertrag

### 2.1 Pakete

| Paket | Inhalt | Pfad |
|---|---|---|
| `darkbot.control.v1` | Transport: Handshake, Themen, STATE und EVENT, Befehle, Engine-Feed, Zahlenformate | `code/protocol/schemas/darkbot/control/v1/` |
| `darkbot.clock.v1` | kleines Beispiel eines globalen Themas (`system.clock`) | `code/protocol/schemas/darkbot/clock/v1/` |
| je Projekt ein Paket, z. B. `darkbot.bsc.v1` | Projektionen (Zustand), Abfragen, Befehlsparameter des Projekts | im DarkBot-Repo; **euer Paket kommt hier hinzu** |

`control/v1` importiert kein Projektpaket. Die Nutzdaten eines Themas sind `bytes`; welcher Typ darin steckt, legt die Themen-Tabelle fest.

### 2.2 Themen (Topics)

- **STATE:** ein vollständiger, kleiner Wert (höchstens 256 KiB). Es gilt immer der letzte Wert. Ordnung über `(generation, seq)`.
- **EVENT:** ein dauerhaftes Journal-Ereignis mit Cursor `(journal_epoch, durable_cursor)`, mindestens einmal zugestellt. Im Betrieb nutzt DarkBot heute nur STATE.
- **Nummernräume** in `topics.proto`: 1–9 global, 10–29 Project_0, 30–49 BSC, 50–69 Solana, 70–89 DarkNode. Eine Nummer wird nie wiederverwendet; entfernte Nummern stehen als `reserved`.
- **Dieselbe Tabelle steht an drei Stellen und muss übereinstimmen:** `topics.proto` (Nummer), `gateway/src/topics.rs` (`TopicSpec`: Klasse, Projekt, Wire-Name, Payload-Typ) und `frontend/src/core/realtime/topicTable.ts` (`TopicBinding`). Das Gateway schickt seine Tabelle im `Welcome`; der Client vergleicht sie mit seiner eigenen und sperrt ein Thema mit anderer Bindung.

### 2.3 Nachrichten zwischen Browser und Gateway (`stream.proto`)

Genau vier vom Client (`Hello`, `Subscribe`, `Unsubscribe`, `Pong`) und sieben vom Server (`Welcome`, `ControlAck`, `StateFull`, `Event`, `CatchupComplete`, `Heartbeat`, `Error`). Jede WebSocket-Binärnachricht ist genau eine `ClientMessage` oder `ServerMessage`. Es gibt keine Deltas und keine Bestätigung je Datenrahmen.

**Apply-Regel für STATE** (umgesetzt in `TopicState.ts`):
- `generation` größer als bisher: übernehmen.
- gleiche `generation` und `seq` mindestens so groß wie bisher: übernehmen.
- kleinere `generation`: verwerfen.
- Lücken in `seq` sind normal und kein Verlust.

`generation` muss je Thema über Neustarts streng steigen. Der BSC-Reporter speichert sie dafür in einer Datei und erhöht sie bei jedem Start.

**Qualität:** `OK`, `STALE` (Quelle liefert, Projektion aber zu alt), `SOURCE_DETACHED` (Gateway hat die Quelle verloren; der Wert ist nur der letzte bekannte), `NOT_CONNECTED`, `UNKNOWN`. Den Wert `OK` setzt der Reporter; `STALE` und `SOURCE_DETACHED` legt das Gateway selbst darüber und schiebt sie sofort.

**Lebenszeichen:** Das Gateway schickt alle `heartbeat_interval_ms` einen `Heartbeat` mit Wasserzeichen je Thema. Der Client antwortet mit `Pong`. Fehlen Antworten, schließt das Gateway die Verbindung; der Client verbindet neu und abonniert neu.

### 2.4 Versionierung

- `protocol_major` und `protocol_minor` stehen nur im Handshake. Andere Hauptversion: Verbindung bleibt gesperrt.
- Kleinere Versionen dürfen nur optionale Felder hinzufügen. Feldnummern werden nie wiederverwendet; entfernte Felder bekommen `reserved`.
- `schema_id` ist ein SHA-256 über alle Schema-Dateien (`protocol/scripts/schema-id.sh`, Ergebnis in `protocol/schema_id.txt`). Er dient der Diagnose; ein anderer Wert allein sperrt nicht.
- **Golden-Tests:** feste Byte-Folgen je Nachricht (DarkBot: `protocol/golden/`), die Rust und TypeScript gleich lesen müssen.

### 2.5 Code-Erzeugung

- **TypeScript:** `buf generate` mit `buf.build/bufbuild/es` (`code/protocol/buf.gen.yaml`), Ausgabe nach `frontend/src/core/generated/`. Diese Dateien werden nie von Hand geändert.
- **Rust:** im Gateway `build.rs` mit `protox` und `prost-build`, ohne `protoc` (`code/gateway/build.rs`). Der Reporter erzeugt seine Typen genauso.
- **Lint und Bruchprüfung:** `buf lint` und die Regeln in `code/protocol/buf.yaml`.

## 3. Weg eines Zustands (Push)

1. **Besitzer schreibt.** Ein nativer Besitzer legt seinen Zustand als typisierten Record ab (DarkBot: eigenes Binärformat mit Prüfsumme). Jeder Besitzer zählt seine Version hoch.
2. **Reporter projiziert.** Ein eigener Prozess liest die Besitzer-Dateien nur und baut daraus die Protobuf-Projektion je Thema. Beispiel: `code/bsc/engine/crates/qualification/src/status/publisher.rs`.
   - Er lauscht auf einem Unix-Socket. Das Gateway verbindet sich als Client.
   - Erster Rahmen: `EngineHello` mit Projekt, `schema_id`, `source_id`, `generation` und der Liste seiner Themen.
   - Danach je Thema `StateFull` mit derselben `source_id` und `generation`, `seq` steigend, Qualität `OK`.
   - Ist eine Projektion größer als die Grenze, schickt er `StateTooLarge` statt eines abgeschnittenen Werts; nur dieses Thema wird dann als zu groß gemeldet.
   - Rahmenformat: `EngineFrame` aus `engine_feed.proto`.
3. **Gateway hält den letzten Wert.** `code/gateway/src/hub.rs`: je STATE-Thema ein Speicherplatz (`tokio::sync::watch`). Ein neuer Wert wird nur übernommen, wenn `(generation, seq)` neuer ist (`send_if_modified`); ältere und doppelte Werte fallen weg. Es gibt keinen Ring und keine Warteschlange: Ein langsamer Browser bekommt beim nächsten Senden einfach den neuesten Wert.
   - Quellen und Neuverbinden: `code/gateway/src/engine.rs` (Supervisor je Quelle) und `code/gateway/src/feeds/unix_socket.rs`.
   - Verliert das Gateway die Quelle, setzt es `SOURCE_DETACHED` auf alle ihre Themen.
4. **WebSocket zum Browser.** `code/gateway/src/ws.rs`, Route `/ws/v1/gateway`. Ablauf: `Hello`, `Welcome` mit Grenzen und Themen-Tabelle, dann `Subscribe` je Thema. Das Gateway schickt sofort den aktuellen Wert und danach jeden neuen. Höchstens 16 Browser gleichzeitig; ein Browser, der nicht mehr liest, wird nach der Lebenszeichen-Frist getrennt.
5. **Browser übernimmt.**
   - `GatewayConnection.ts`: genau eine WebSocket-Verbindung für die ganze App, mit Handshake, Lebenszeichen, Sichtbarkeit des Tabs und Neuverbinden.
   - `TopicSubscriptions.ts`: zählt, wie viele Komponenten ein Thema brauchen. Es meldet ab, wenn keine mehr da ist, mit Wartezeit (`unsubscribe_grace_ms`), und abonniert nach einem Neuverbinden alles wieder.
   - `TopicState.ts`: die Apply-Regel aus §2.3, ohne Browser testbar.
   - `codec.ts`: der einzige Ort, an dem Bytes in Nachrichten übersetzt werden.
6. **Projekt-Adapter decodiert.** `code/frontend/src/features/bsc/api/bscAdapter.ts`: je Thema `fromBinary(<Typ>Schema, bytes)` in einen eigenen Store (`zustand`, `code/frontend/src/features/bsc/store/bscStore.ts`). Jedes Thema ist dort ein Abschnitt mit Projektion, Transport-Metadaten und Status. Erzeugte Typen dürfen nur in `core/realtime/**` und `features/*/api/*Adapter.ts` importiert werden (ESLint-Grenzen, `code/frontend/eslint.boundaries.js`).
7. **Seite liest.** Eine Komponente ruft `useTopic(TopicId.X)` (`code/frontend/src/core/realtime/hooks.ts`): Das hält das Abonnement, solange die Komponente sichtbar ist. Die Werte liest sie aus dem Store.

**Wie oft der Reporter sendet:** Der BSC-Reporter baut seine Projektion heute in einer Schleife alle 2 Sekunden neu und schickt sie mit neuer `seq`. Der Browser bekommt das als Push; er fragt nie selbst. Für ein neues Projekt besser: nur bei Änderung senden. Entweder den Besitzer-Ordner mit `kqueue` überwachen, wie es das Thema `system.clock` tut (`code/gateway/src/clock.rs`, `code/clock/`), oder die neue Projektion vor dem Senden mit der letzten vergleichen.

## 4. Weg eines Befehls

1. **Sitzung:** Beim Start holt die App `GET /api/v1/session`. Das Gateway setzt ein Sitzungs-Cookie (`HttpOnly`, `SameSite=Strict`) und gibt den CSRF-Token in der Kopfzeile `x-csrf-token` zurück (`code/gateway/src/session.rs`).
2. **Senden:** `POST /api/v1/command`, `Content-Type: application/x-protobuf`, Körper `CommandRequest` (`commands.proto`), Kopfzeile `X-CSRF-Token`. Felder:
   - `request_id`: neue UUID je Nutzeraktion;
   - `action`: fester Name aus der Allowlist des Gateways, z. B. `bsc.strategy.set`;
   - `resource_id`;
   - `expected`: die Version aus dem zuletzt angezeigten Zustand (Compare-and-Swap);
   - `params`: typisierte Parameter aus dem Projektpaket;
   - `issued_at_unix_ns`.

   Beispiel im Frontend: `code/frontend/src/core/realtime/bscControl.ts`.
3. **Gateway prüft:** Sitzung, Herkunft, Host, CSRF, Uhrzeitfenster und ob die Aktion auf der Allowlist steht. Dann ruft es den Controller mit **festen** Argumenten auf. Ein Geheimnis geht nur über die Standardeingabe, nie als Argument. Code: `code/gateway/src/control.rs`; der Kopf der Datei beschreibt das Prinzip, der Rest sind DarkBots Aktionen.
4. **Besitzer entscheidet:** Der Controller (DarkBot: `darkbotctl`) gibt den Auftrag an den nativen Besitzer. Der wendet ihn an oder lehnt ab und schreibt eine Quittung.
5. **Antwort:** `CommandResponse` mit `ACCEPTED`, `REJECTED` (mit Grund, z. B. `VERSION_CONFLICT`) oder `NOT_IMPLEMENTED`, dazu bei Annahme die neue Version. `ACCEPTED` heißt „angenommen", nicht „fertig". Das Ergebnis zeigt der nächste Zustand.
6. **Verlorene Antwort:** einmal `GET /api/v1/command?project=…&request_id=…` nachfragen. Kein wiederholtes Nachfragen.
7. **Große Inhalte** (z. B. Bilder): eigene Route `POST /api/v1/command/content` mit eigener Größengrenze.

Dieselbe `request_id` mit derselben Nutzlast ergibt dieselbe Quittung, mit anderer Nutzlast eine Ablehnung.

## 5. Weg einer Abfrage

Für Daten, die nicht in einen kleinen Zustand passen (Listen, Seiten, Auswertungen):

1. `POST /api/v1/<projekt>/query` mit Protobuf-Anfrage, gleiche Sitzungs- und CSRF-Prüfung wie bei Befehlen (`code/frontend/src/core/realtime/bscQuery.ts`).
2. Das Gateway startet den Reporter mit `--query`, gibt ihm die Anfrage über die Standardeingabe und begrenzt Zeit, Antwortgröße und Zahl gleichzeitiger Abfragen. Die Antwort kommt als Protobuf zurück.
3. **Wann neu gefragt wird:** Jeder Besitzer meldet seine Version in einem Zustandsthema (BSC: `BscMonitoringState.owner_versions`). Der Hook `useOwnerVersion` (`code/frontend/src/features/bsc/pages/useOwnerVersion.ts`) setzt daraus einen Schlüssel aus Verbindung, Laufzeit-Epoche und Version zusammen. Die Seite fragt genau dann neu, wenn sich dieser Schlüssel ändert. So wird nach einem Neuverbinden oder Neustart einmal neu gelesen und sonst nur bei echter Änderung.
4. Eine fehlgeschlagene Abfrage ist eine Antwort („nicht verfügbar" mit Grund), keine Wiederholung.

## 6. Kein Polling: die Regeln auf einen Blick

| Was | Wodurch aktualisiert | Nie |
|---|---|---|
| Zustand | Push über den WebSocket | Timer im Browser |
| Ergebnis eines Befehls | nächster Zustand; einmal Nachfragen nur bei verlorener Antwort | wiederholtes Nachfragen |
| Listen und Seiten | Abfrage bei Bedienung, beim Öffnen oder bei neuer Besitzer-Version | Abfrage auf Timer |
| Verbindung | Lebenszeichen vom Gateway, Neuverbinden mit Wartezeit und Zufall | Abfragen, ob der Server noch da ist |
| Uhr (`system.clock`) | Dateiüberwachung mit `kqueue` im Gateway | Abfrage der Uhr |

## 7. Aufbau des Frontends

```
frontend/src/
  main.tsx, index.css            Einstieg, globale Grundstile
  app/                           Router, Provider, Projekt-Register (welche Projekte es gibt)
  core/
    realtime/                    Verbindung, Themen, Apply-Regel, Hooks, Befehle, Abfragen   ← generisch
    generated/                   von buf erzeugter Code, nie bearbeiten
  shared/
    ui/                          Bausteine und Stylesheets (graphite/)                         ← generisch
    layout/                      App-Rahmen
  features/<projekt>/            ein Ordner je Projekt                                          ← euer Teil
    api/<projekt>Adapter.ts      decodiert die Themen in den Store (einzige Stelle mit erzeugten Typen)
    store/<projekt>Store.ts      zustand-Store, je Thema ein Abschnitt
    model/                       Umformung für die Anzeige, ohne Fachlogik
    pages/, components/          Seiten
    <projekt>.css                eigenes Stylesheet des Projekts
```

- **Technik:** React 18, TypeScript, Vite, `zustand`, `@bufbuild/protobuf` (protobuf-es v2), `react-router-dom`, Tests mit `vitest` und `playwright`. Vollständige Liste: `code/frontend/package.json`.
- **Projekte sind getrennt:** Ein Projekt importiert nichts aus einem anderen; die ESLint-Grenzen prüfen das (`npm run lint:boundaries`).
- **Entwicklung:** `vite` mit Proxy auf das Gateway (`code/frontend/vite.config.ts`); im Betrieb liefert das Gateway die gebaute App selbst aus (`code/gateway/src/http.rs`, Rückfall auf `index.html`).

## 8. Das Stylesheet

### 8.1 Dateien

| Datei | Inhalt |
|---|---|
| `shared/ui/graphite/tokens.css` | **alle Farben, Radien, Abstände und Schriften als CSS-Variablen.** Zwei Familien: `--g-*` (Graphite, ältere Flächen) und `--v8-*` (das heutige DarkBot-Design) |
| `shared/ui/graphite/v8.css` | die gemeinsamen Bausteine des Designs, alle unter `.v8-app`: Seitenleiste, Karten, Kennzahlen, Tabellen, Schalter, Drawer, Zustandsabzeichen, Formularfelder |
| `shared/ui/graphite/graphite.css`, `control-dialog.css` | Grundflächen (`.g-shell`, `.g-panel`) und Bestätigungsdialog |
| `shared/ui/graphite/V8.tsx`, `Rows.tsx`, `Tabs.tsx`, `Notice.tsx` | React-Bausteine zu diesen Stilen |
| `features/bsc/bsc.css` | das eigene Stylesheet des Projekts Sniper (BSC), als Beispiel für ein Projekt-Stylesheet |
| `design/reference/bsc_graphite_v8_approved.html` | die freigegebene HTML-Vorlage, aus der das Design stammt |

### 8.2 Die Farben (`--v8-*`, dunkles Design)

| Rolle | Variable | Wert |
|---|---|---|
| Hintergrund | `--v8-bg` | `#0f1215` |
| Seitenleiste | `--v8-side` | `#13171a` |
| Karte | `--v8-panel`, `--v8-panel2` | `#191e22`, `#20262a` |
| Linien | `--v8-edge`, `--v8-edge2` | `#2c3439`, `#252d31` |
| Text | `--v8-text` | `#eef1f0` |
| gedämpft | `--v8-muted`, `--v8-faint` | `#9aa5aa`, `#758288` |
| Akzent (Mint) | `--v8-mint`, `--v8-mint2`, `--v8-mintbg` | `#a5ddbc`, `#7fc99c`, `#22352b` |
| Fehler | `--v8-red`, `--v8-redbg` | `#eda6a0`, `#402a2c` |
| Warnung | `--v8-amber`, `--v8-amberbg` | `#e9c391`, `#413529` |
| Hinweis | `--v8-blue`, `--v8-bluebg` | `#b8cee9`, `#293849` |
| Radius | `--v8-rad` | `14px` |
| Schrift | `--v8-font` | Inter, danach Systemschrift |

Fokus: 2 px Umriss in `--v8-mint` mit 3 px Abstand. Die volle Liste mit allen Feinwerten steht in `tokens.css`.

### 8.3 Regeln

1. **Farben nur als Variablen** aus `tokens.css`, nie als feste Werte in einer Komponente. `npm run lint:css` prüft das (`code/frontend/scripts/check-graphite-css.mjs`).
2. **Erst die Vorlage, dann der Code.** Jede Ansicht hat eine freigegebene HTML-Vorlage unter `design/reference/`. Gebaut wird genau diese Vorlage: dieselben Abschnitte, dieselbe Reihenfolge, dieselben Bedienelemente, nichts dazu.
3. **Freigegebene Vorlagen sind eingefroren.** Ihre SHA-256 stehen in `design/reference/FREEZE_SHA256`; `npm run check:freeze` prüft sie. Eine Änderung ist eine neue Datei mit neuer Freigabe.
4. **Ein Baustein, der an mehreren Stellen vorkommt, ist eine Komponente,** die überall eingebunden wird, keine Kopie.
5. **Texte in der GUI kurz:** Beschriftungen, Werte, Zustände; keine Erklär-Absätze. Die GUI ist englisch.

## 9. Aufbau des Backends (Prinzip)

- **Besitzer:** Je Zustand ein Modul, das als Einziges schreibt. Jede Schreibanfrage hat Anfrage-ID, erwartete Version und Quittung. Gespeichert wird typisiert und mit Prüfsumme.
- **Controller:** ein Terminal-Programm als einziger Eingang. Das Gateway ruft genau dieselben Befehle auf, die man auch im Terminal tippt.
- **Reporter:** ein Prozess je Projekt, nur lesend. Er baut die Projektionen, schiebt sie ans Gateway und beantwortet Abfragen (`--query`).
- **Prozesse:** jeder Dienst als eigener Job (DarkBot: macOS `launchd`). Das Gateway liest den Prozesszustand nur ab.

## 10. Euer Teil: was ihr für ein neues Projekt baut

Generisch und zum Übernehmen sind: `control/v1`, das Gateway ohne die DarkBot-Aktionen, `core/realtime` ohne die projektbezogenen `*Control.ts` und `*Query.ts` sowie `shared/ui` mit dem Stylesheet. Euer Teil:

1. **Protobuf-Paket** `<euer>.v1` anlegen: Zustandsnachrichten je Thema, Abfragen, Befehlsparameter. Einen eigenen Nummernraum in `topics.proto` belegen und ein `ProjectId` ergänzen. `schema-id.sh` und `buf generate` laufen lassen.
2. **Thema registrieren** an allen drei Stellen: `topics.proto`, `gateway/src/topics.rs`, `frontend/src/core/realtime/topicTable.ts`. Den Payload-Typ voll qualifiziert eintragen.
3. **Reporter schreiben:** Unix-Socket öffnen, `EngineHello` mit euren Themen, dann `StateFull` je Thema; `generation` dauerhaft hochzählen. Vorlage: `publisher.rs`. Besser nur bei Änderung senden (§3).
4. **Gateway auf den Socket zeigen:** einen Eintrag in seiner Feed-Liste (`code/gateway/src/config.rs`, `feeds`, und `code/gateway/src/main.rs`).
5. **Adapter und Store** im Frontend: `features/<euer>/api/<euer>Adapter.ts` decodiert mit `fromBinary` in `store/<euer>Store.ts`.
6. **Seiten:** `useTopic(...)` zum Abonnieren, Werte aus dem Store, Stil über `.v8-app` und die Bausteine aus `shared/ui`.
7. **Befehle:** Aktionsnamen in der Allowlist des Gateways ergänzen und jeweils auf einen festen Controller-Aufruf abbilden. Im Frontend senden wie in `bscControl.ts` (Sitzung, CSRF, `CommandRequest`).
8. **Abfragen (falls nötig):** Route `/api/v1/<euer>/query` im Gateway, `--query` im Reporter, Versionen eurer Besitzer in einem Zustandsthema melden, Hook wie `useOwnerVersion`.

## 11. Was im Kit liegt

| Pfad unter `code/` | Art | Hinweis |
|---|---|---|
| `protocol/` (README, buf-Konfiguration, `schema-id.sh`, `control/v1`, `clock/v1`) | **übernehmen** | Transportvertrag |
| `gateway/` | **übernehmen, anpassen** | generisch: `hub.rs`, `ws.rs`, `session.rs`, `topics.rs`, `engine.rs`, `feeds/`, `http.rs`, `config.rs`, `proto.rs`, `lifecycle.rs`, `main.rs`, `lib.rs`. DarkBot-spezifisch: `control.rs` (Aktionen), `overview.rs`, `clock.rs` |
| `clock/` | Beispiel | Messdienst hinter `system.clock`; das Gateway hängt per Pfad daran |
| `bsc/engine/crates/qualification/src/status/publisher.rs`, `…/bin/bsc-status-reporter.rs` | Muster | ein Reporter, der ans Gateway sendet |
| `frontend/` Konfiguration (`package.json`, Vite, TypeScript, ESLint, Tailwind, PostCSS), `scripts/` (Grenzen, Freeze, CSS-Prüfung) | **übernehmen** | |
| `frontend/src/core/realtime/` | **übernehmen** | generisch: `GatewayConnection`, `TopicSubscriptions`, `TopicState`, `hooks`, `codec`, `topicTable`, `index`, `schemaId`, `useRealtimeStatus`, `systemClock`. Muster: `bscControl.ts`, `bscQuery.ts` und die anderen `*Control` und `*Query` |
| `frontend/src/core/generated/darkbot/control`, `…/clock` | erzeugt | wird mit `buf generate` neu erzeugt |
| `frontend/src/shared/`, `frontend/src/app/`, `main.tsx`, `index.css` | **übernehmen, anpassen** | Stylesheet und Bausteine; Router und Projekt-Register auf eure Projekte umstellen |
| `frontend/src/features/bsc/…` (Adapter, Store, `useOwnerVersion`, `useBscQuery`, `BscPage.tsx`, `bsc.css`) | Muster | so sieht ein Projekt aus |
| `frontend/design/reference/` (README, `FREEZE_SHA256`, V8-Vorlage) | Muster | freigegebene Vorlage des Designs |
| `frontend/docs/GATEWAY_WIRE_PROTOCOL_V1_3.md`, `GOVERNANCE_UND_SICHERHEIT.md`, `frontend/README.md` | Vertrag | die maßgeblichen Texte zu Transport und Sicherheit |

## 12. Grenzen dieses Kits

- **Nicht ohne Anpassung übersetzbar.**
  - Das Gateway erzeugt in `build.rs` auch die Projekt-Schemas von DarkBot (BSC, Project_0); die liegen nicht im Kit.
  - `control.rs` und `overview.rs` gehören zu DarkBot.
  - Im Frontend verweisen `app/` und einige `shared/ui`-Dateien auf DarkBot-Projekte.

  Für den eigenen Start: in `build.rs` nur `control/v1`, `clock/v1` und euer Paket eintragen; in `http.rs` die DarkBot-Routen und in `topics.rs` und `topicTable.ts` die DarkBot-Themen entfernen; aus `control.rs` nur die Sitzungs-, CSRF-, Quittungs- und Controller-Aufrufe behalten.
- **Plattform:** Gebaut und betrieben auf macOS (Apple Silicon). `lifecycle.rs` liest `launchd`; Unix-Sockets setzen ein Unix-System voraus.
- **Nicht im Kit:** die Fachlogik von DarkBot, Schlüssel, Zustandsdaten, `node_modules` und Build-Ergebnisse. In Tests stehen nur Platzhalter-Schlüssel.
