# Abschluss Phase 0 – Grundlage

Stand 02.12.2026. Phase 0 ist das Gerüst: Kern, Gateway, Oberfläche und App-Fenster laufen zusammen, auf Linux, Mac und Windows.

## Was gebaut ist

| Teil | Inhalt |
|---|---|
| `protocol/` | Transportvertrag aus dem Kit, das Paket `darkcad/v1` mit dem ersten Thema (Zustand des Kerns), Schema-ID, feste Beispiel-Bytes |
| `core/` | `darkcad dienst`: meldet den Zustand des Kerns über die Standardausgabe, nur bei Änderung, und endet mit seinem Elternprozess |
| `gateway/` | Gateway aus dem Kit, ohne DarkBot-Teile: startet den Dienst als Kindprozess, hält je Thema den letzten Wert, reicht ihn über eine WebSocket-Verbindung weiter. Sitzung nur mit dem Geheimnis der App, CSRF, Prüfung von Host und Herkunft |
| `frontend/` | Rahmen der Oberfläche nach der Vorlage, Echtzeitschicht aus dem Kit, Hinweiszeile für den Zustand |
| `app/` | Tauri-Fenster: eine App, startet Gateway und Dienst, zeigt die Oberfläche, räumt beim Ende auf |
| `checks/` | maschinelle Prüfung der Bauregeln, Gegenprobe |
| `.github/workflows/ci.yml` | sieben Läufe, die meisten auf drei Systemen |

## Abnahmetests

Alle Tests laufen im CI bei jedem Stand.

| Test aus dem Plan | Wo |
|---|---|
| Alle drei Läufe grün: Linux, Mac, Windows | CI, Läufe Kern, Oberfläche, Gateway, App, Ende zu Ende |
| Das Gateway startet, die Oberfläche verbindet sich und zeigt den Zustand des Kerns per Push | `frontend/tests/core-state.spec.ts`, Test 1: Der Hinweis folgt dem Ordner der Ablage, ohne eine einzige Anfrage der Seite. In Chromium und WebKit. Dazu `app/tests/app.rs` im echten Fenster |
| Ein absichtlicher Verstoß gegen jede maschinell geprüfte Bauregel bricht den Lauf ab | `checks/gegenprobe.py` (Lauf „Gegenprobe“), `checks/tests/test_bauregeln.py` |
| Je Testart ein absichtlich roter Test: Der Lauf wird rot | `checks/gegenprobe.py`: pytest, vitest, cargo test, playwright |
| Anfrage ohne Geheimnis, mit falschem Host, mit falscher Herkunft, ohne CSRF-Token wird abgelehnt | `gateway/tests/gateway/access.rs`, dazu Test 4 Ende zu Ende |
| Dienst beenden: Hinweis innerhalb der Frist, nach dem Neustart höhere Generation | Test 3 Ende zu Ende, `gateway/tests/gateway/stream.rs` |
| Gateway neu starten: Die Oberfläche verbindet neu und zeigt den aktuellen Stand | Test 5 Ende zu Ende |
| Ein Rahmen mit kleinerer Generation wird verworfen. Ein Empfänger, der nicht liest, lässt den Speicher nicht wachsen | `gateway/tests/gateway/stream.rs`, `frontend/src/core/realtime/TopicState.test.ts` |
| Die App ein zweites Mal starten: Es bleibt bei einer. Hart beenden: Kein Prozess bleibt zurück | `app/tests/app.rs` |
| Der Bau gelingt ohne `referenz/` | Jeder CI-Lauf löscht `referenz/` vor dem Bau |
| Keine Themen, Aktionen und Typen von DarkBot-Projekten außerhalb von `referenz/` | `checks/bauregeln.py` |
| Kein Polling | Test 2 Ende zu Ende (keine Anfrage im Leerlauf), `core/tests/test_reporter_service.py` (kein Rahmen ohne Änderung), ESLint-Regel gegen Timer |

## Durchsicht der Bauregeln

| Regel | Ergebnis |
|---|---|
| B1 Drei Teile, kein gemeinsamer Quelltext | maschinell: Importregeln im Kern und in der Oberfläche. Die App benutzt vom Gateway nur dessen öffentliche Schnittstelle. |
| B2 Übergabe nur als Protobuf | maschinell. Erzeugte Typen stehen im Kern nur in `cli` und `reporter`, in der Oberfläche nur in Echtzeitschicht und Adapter. |
| B3 Fachlogik nur im Kern | Durchsicht: Gateway, Oberfläche und App enthalten keine. |
| B4 Kein Polling | maschinell und per Test |
| B5 Abhängigkeiten in eine Richtung | maschinell: Schichtenregel |
| B6 Kleine öffentliche Schnittstelle | Durchsicht: Im Gateway war mehr öffentlich als nötig. Behoben. |
| B7 Jeder Teil lässt sich herauslösen | maschinell. Der Name des Kopffelds für das Geheimnis nannte das Produkt in einem allgemeinen Teil. Behoben: Es heißt jetzt `x-app-secret`. |
| B8 Flach, keine Sammelordner | maschinell |
| B9 Keine Abstraktion für einen Fall | Durchsicht: keine gefunden |
| B10 Nichts auf Vorrat | maschinell in allen drei Sprachen. Durchsicht: ungelesene Felder im Store der Oberfläche, ungenutzte Einstellungen des Gateways, ungenutzte Schalter in den Tests. Behoben. |
| B11 Kleine Einheiten | maschinell in allen drei Sprachen |
| B12 Ein Wert, eine Quelle | maschinell: Themen-Tabellen in jedem Wert, eine Versionsnummer. Durchsicht: Der Zustand des Themas stand in der Oberfläche an zwei Stellen. Behoben. |
| B13 Ein Begriff, eine Bedeutung | `docs/begriffe.md` |
| B14 Fehler sind Teil der Schnittstelle | Durchsicht: Ein fehlgeschlagener Start der App war nur im Protokoll zu sehen, ein ausgefallener Teil des Dienstes gar nicht. Behoben. |
| B15 Feste Abhängigkeiten | maschinell: `uv.lock`, `package-lock.json`, `Cargo.lock`. Dazu Rust in fester Version und die CI-Bausteine auf festem Stand. |
| B16 Kommentare erklären das Warum | Durchsicht: fünf falsche oder veraltete Kommentare. Behoben. |

## Unabhängige Durchsicht

Eine zweite, unabhängige Durchsicht des gesamten Codes hat 21 Befunde ergeben. Eine Lücke im Zugriffsschutz war nicht darunter.

Behoben:

- Eine Ablage unter einem Ordner ohne Zugriffsrecht brachte den Dienst zum Absturz. Sie gilt jetzt als „nicht lesbar“.
- Die Überwachung der Ablage blieb tot, wenn der überwachte Ordner entfernt und neu angelegt wurde. Ein eigener Test hat das bestätigt. Sie wird jetzt bei jedem Ereignis neu gesetzt.
- Fiel ein Teil des Dienstes aus, lief er stumm weiter und meldete nichts mehr. Er beendet sich jetzt sofort, und das Gateway startet ihn neu.
- Der erste Ende-zu-Ende-Test bestand auch auf einer leeren Seite. Er beweist jetzt den Push.
- Die Suche nach DarkBot-Projekten übersah die Namen in Bezeichnern. Prüfungen bestanden, wenn ihre Dateien fehlten. Der Vergleich der Themen-Tabellen sah nur die Nummern.
- Die App las alle Einstellungen des Gateways aus der Umgebung, auch Port und erlaubte Herkünfte. Sie liest jetzt nur noch die drei Orte, die sie ohne Bundle braucht.
- Zwei Tests bewiesen weniger, als ihr Name sagt (zweiter Start der App, Empfänger, der nicht liest).
- Rust und die CI-Bausteine waren nicht auf eine Version festgelegt.

Offen geblieben und im Befundregister des Plans eingetragen: Befunde 35 bis 37.

## Neu in der Oberfläche

Die Vorlage ist eingefroren. Drei Hinweistexte sind dazugekommen, alle in der vorhandenen Hinweiszeile:

| Text | Wann |
|---|---|
| „Die Ablage fehlt.“ / „Die Ablage ist nicht lesbar.“ | Der Kern meldet, dass er den Ordner der Ablage nicht erreicht. |
| „Zustand der Ablage unbekannt.“ | Der Kern meldet einen Wert, den diese Oberfläche nicht kennt. |
| „Zustand nicht verfügbar (Grund).“ | Die Verbindung steht, aber das Thema lässt sich nicht lesen. |

Die ersten beiden stehen als erlaubte Abweichung im Plan, Abschnitt 6.

## Abweichungen vom Plan

- Die Verbindung zum Dienst läuft über die Standardausgabe eines Kindprozesses statt über einen Unix-Socket. Das steht so im Plan (4.8).
- Das App-Fenster ist schon in Phase 0 vollständig gebaut, nicht erst in Phase 5. Phase 5 packt es nur noch zum Bundle.
- Das Kopffeld für das Geheimnis der App heißt `x-app-secret`.
