# DarkBot-Architektur-Kit – Auswahl als Vorlage für den Aufbau von DarkCAD

Quelle: DarkBot-Architektur-Kit vom 01.12.2026 (DarkBot `main` `e346ebce`).

`ARCHITEKTUR.md` ist die Anleitung. Sie gilt für DarkCAD: Protobuf als einziger Vertrag zwischen Kern und Oberfläche, Zustand per Push, kein Polling, jede Änderung als Befehl mit Quittung. Wie DarkCAD sie umsetzt, steht im Plan, Abschnitt 4.

Hier liegt nur die Auswahl, die die Anleitung als allgemein verwendbar nennt. Die Teile, die zu DarkBot gehören, liegen nicht im Repo, weil das Repo öffentlich ist. Die Anleitung nennt deshalb auch Dateien, die hier fehlen.

Die Dateien sind unverändert und liegen am selben Pfad wie im DarkBot-Repo. **Sie übersetzen so nicht.** Was dafür zu ändern ist, steht in `ARCHITEKTUR.md` §12. Daraus entsteht in Phase 0 das Gerüst von DarkCAD.

## Was hier liegt

| Teil | Pfad unter `code/` | Wofür in DarkCAD |
|---|---|---|
| Transportvertrag | `protocol/` (`control/v1`, `clock/v1`, buf-Konfiguration, Skripte) | Handshake, Themen, Zustand, Befehle. Dazu kommt das Paket `darkcad/v1`. |
| Gateway | `gateway/` ohne `control.rs`, `overview.rs`, `clock.rs` | Verbindung zum Browser, Sitzung, CSRF, letzter Wert je Thema, Anbindung der Quelle über Unix-Socket |
| Echtzeitschicht | `frontend/src/core/realtime/` (Verbindung, Themen, Apply-Regel, Hooks) | unverändert übernehmen |
| Stylesheet und Bausteine | `frontend/src/shared/` | Graphite-Stylesheet und React-Bausteine. Die Vorlage `DarkCAD.html` benutzt dasselbe Stylesheet. |
| Rahmen der App | `frontend/src/app/`, `main.tsx`, `index.css` | Router und Provider, auf DarkCAD umzustellen |
| Konfiguration und Prüfskripte | `frontend/package.json`, Vite, TypeScript, ESLint, Tailwind, `frontend/scripts/` | Grenzen zwischen Projekten, Design-Freeze, CSS-Prüfung |
| Muster eines Projekts | `frontend/src/features/bsc/api/bscAdapter.ts`, `store/bscStore.ts`, `pages/useBscQuery.ts`, `pages/useOwnerVersion.ts`, `core/realtime/bscQuery.ts` | so sehen Adapter, Store und Abfrage aus |
| Transport im Wortlaut | `frontend/docs/GATEWAY_WIRE_PROTOCOL_V1_3.md` | maßgeblicher Text zum Transport |

## Was fehlt und warum

- Aus dem Gateway: `control.rs` (DarkBots Aktionen), `overview.rs`, `clock.rs` mit Tests. Für DarkCAD wird nur das Prinzip gebraucht: Sitzung, CSRF, Erlaubnisliste, fester Aufruf der Kommandozeile, Quittung. Es steht in `ARCHITEKTUR.md` §4.
- Der Uhr-Dienst (`clock/`) und die Reporter von Sniper. Das Format der Rahmen steht in `protocol/.../engine_feed.proto`, die Gegenseite in `gateway/src/feeds/unix_socket.rs`.
- Aus dem Frontend: die Befehls- und Abfrage-Dateien der DarkBot-Projekte, das Projekt-Register, die Sniper-Seite mit ihrem Stylesheet und die Design-Vorlage von Sniper.
- `overview.proto` und sein erzeugter Code.
- Die Dokumente zu Governance und zum DarkBot-Frontend.

## Hinweis zu den Themen

`topics.proto`, `gateway/src/topics.rs` und `frontend/src/core/realtime/topicTable.ts` enthalten die Themen von DarkBot. DarkCAD bekommt dort einen eigenen Nummernraum und trägt nur seine eigenen Themen ein.
