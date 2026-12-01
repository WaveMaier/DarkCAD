# DarkCAD – Phasenplan v2

Stand: 01.12.2026. Ersetzt den Plan v1. Der steht im Verlauf des Repos.

Grundlage: die Design-Vorlage `DarkCAD.html` (eingefroren am 01.12.2026), der Plan v1 und der Quelltext der Robust MCP Bridge (`spkane/freecad-addon-robust-mcp-server`, Stand 25.11.2026, Server und Workbench 0.8.0) und die Quellen der heutigen FreeCAD KI (`referenz/freecad-ki/`, Stand 28.11.2026: `fc-mcp`, `fc-connect`, App „FreeCAD KI“) und der Export deines Darkma-AI-Terminals aus DarkBot (Stand 01.12.2026, Auswahl in `referenz/darkma-ai-terminal/`) sowie das DarkBot-Architektur-Kit (Stand 01.12.2026, Auswahl in `referenz/darkbot-architektur/`).

---

## 1. Ziel und Grundsätze

DarkCAD ist die einzige Tür zwischen KI und Konstruktionsprogramm. Die KI arbeitet nur über DarkCAD. DarkCAD gibt ihr die Regeln, lässt nur Arbeit im offenen Projekt zu, schreibt die Historie und erzeugt bei CAD Lock immer dieselben Unterlagen.

1. **Jetzt nur FreeCAD.** KiCad, Qucs und Altium kommen später als eigene Anschlüsse. Sie stehen nicht in diesem Plan.
2. **Das Design ist fixiert.** Die App sieht aus und verhält sich wie `DarkCAD.html`. Die wenigen inhaltlichen Abweichungen stehen in Abschnitt 6. Jede weitere braucht dein Ja.
3. **Kern und Anschluss sind getrennt.** Der Kern kennt Projekte, Regeln, Historie, Tür und Sperre. Er kennt kein FreeCAD. Alles, was FreeCAD betrifft, liegt im Anschluss FreeCAD.
4. **Jede Aufgabe gibt es genau einmal.** Projekt anlegen, öffnen, speichern, CAD Lock und Entsperren sind je eine Funktion im Kern. KI, App und Kommandozeile rufen dieselbe Funktion auf.
5. **Die Ablage ist die Wahrheit.** Projekte, Regeln, Historie und Sperrzustand stehen als Dateien und Ordner in der Ablage. DarkCAD führt keine zweite Liste daneben.
6. **Jede Phase endet mit einem Test.** Die nächste Phase beginnt erst, wenn der Test grün ist.
7. **Ehrlich bleiben.** Was DarkCAD technisch erzwingt und was nur die KI befolgt, steht getrennt in Abschnitt 9.
8. **Gebaut wie DarkBot.** Protobuf ist der einzige Vertrag zwischen Kern und Oberfläche. Zustand kommt per Push, die Oberfläche fragt nie auf einen Timer. Die Oberfläche rechnet nichts selbst. Jeder Knopf ist ein fester Aufruf der Kommandozeile. Einzelheiten in Abschnitt 4.
9. **Sauber und schlank.** Backend und Oberfläche sind strikt getrennt, die einzige Übergabe ist Protobuf. Jeder Teil hat eine Aufgabe und lässt sich herauslösen. Nichts ist verschachtelt, nichts ist auf Vorrat gebaut. Die Regeln dazu stehen in 4.7 und werden im CI geprüft.
10. **Mac zuerst, Windows vorbereitet.** Die erste Version läuft auf dem Mac mit Apple Silicon (M4). Danach wird dasselbe Programm auf einem Windows-Rechner zu einer `.exe` übersetzt. Das soll ein Übersetzen sein und kein Umbau, siehe 4.8.

---

## 2. Was die Prüfung ergeben hat

Diese Punkte sind am Quelltext der Bridge belegt. Sie ändern den Plan gegenüber v1.

| Nr | Tatsache | Folge |
|---|---|---|
| T1 | Die Bridge fragt bei drei Aktionsarten nach: Python, Makro, Dateizugriff. Öffnen, Speichern, Import und Export zählen als Dateizugriff. Speichern fragt immer nach, auch ohne neuen Pfad. | Die Nachfrage käme schon beim Öffnen und Speichern, nicht erst bei Python. |
| T2 | In den Einstellungen der Bridge gibt es drei Schalter: Python-Prüfung, Datei-Prüfung, Zeitfreigabe erlauben. Für Makros gibt es keinen Schalter, nur die Freigabe einer genauen Version. | E2 wird neu gefasst. |
| T3 | Die Zeitfreigabe gilt pro Aktionsart, höchstens 8 Stunden. Der Dialog schlägt 15 Minuten vor. Sie endet, wenn FreeCAD oder die Bridge neu startet. | Die Zeitfreigabe wäre ein Klick pro Aktionsart und FreeCAD-Sitzung. Sie wird nicht benutzt, siehe E2. |
| T4 | `execute_python` und die Makro-Werkzeuge gibt es nur, wenn der Server mit dem Profil „unsafe“ startet. | DarkCAD startet den Server passend zu E2. |
| T5 | Python läuft in FreeCAD ohne Sandbox, mit allen Rechten deines Benutzers. | „Ein Modell pro Projekt“ lässt sich bei Python nur nachprüfen, nicht vorab erzwingen. |
| T6 | Der Server hat 175 Werkzeuge, darunter 23 für CAM, 10 für Tabellen und 6 für Makros. Viele davon schreiben Dateien. | Die Tür braucht eine Erlaubnisliste. Unbekannte Werkzeuge sind gesperrt. |
| T7 | Der Kopplungsschlüssel liegt als Datei in deinem Benutzerordner (`~/.freecad-robust-mcp/`). Jedes Programm deines Benutzers kann ihn lesen. | Die Tür ist per Einrichtung zu, nicht technisch verriegelt. Siehe Abschnitt 9. |
| T8 | Die Bridge nimmt bis zu 32 Verbindungen gleichzeitig an. | Mehrere KIs können gleichzeitig verbunden sein. DarkCAD regelt, wer arbeiten darf. |
| T9 | Die Bridge verlangt FreeCAD 1.0.2 oder neuer und empfiehlt 1.1.4. | DarkCAD prüft die Version beim Verbinden. |

Aus den Dateien im Repo:

| Nr | Tatsache | Folge |
|---|---|---|
| T10 | Die Beispiel-Explosionszeichnung entsteht mit Chrome (Playwright). Stückliste, Material und Positionsnummern sind für drei Teile fest eingetragen. | Für beliebige Modelle braucht es eine feste Regel (E5) und eine PDF-Erzeugung ohne Browser. |
| T11 | In der Vorlage sind bei einem gesperrten Projekt auch „+ Datei“ und die Projektregeln gesperrt. | Die Sperre umfasst `Inputs/`, `FreeCAD/`, `Outputs/` und `Rules/`. v1 nannte nur zwei Ordner. |
| T12 | In der Vorlage sind die Regeln „Zeichnungen“ frei änderbar. CAD Lock erzeugt aber fest 8 Dateien. | E7. |
| T13 | Für das Fenster einer Tauri-App gibt es auf macOS keine Testfernsteuerung. | Der Klicktest läuft gegen die Oberfläche mit echtem Kern, nicht gegen die fertige App. Die App bekommt einen eigenen Starttest. |

Aus den Quellen der FreeCAD KI:

| Nr | Tatsache | Folge |
|---|---|---|
| T14 | Der Server der Bridge beendet sich, wenn FreeCAD zu ist. `fc-mcp` fängt das ab: Es startet sofort, hält die Werkzeugliste vor, startet FreeCAD bei Bedarf und verbindet nach einem Neustart neu. | DarkCAD-MCP übernimmt genau dieses Verhalten, siehe 4.6. |
| T15 | `fc-connect` kennt Ort und Format der Einträge aller fünf KIs und ist an Kopien der echten Konfigurationen getestet. Die App „FreeCAD KI“ trägt `freecad` bei jedem Start wieder ein. | DarkCAD übernimmt Orte und Formate unverändert. „FreeCAD KI“ darf neben DarkCAD nicht mehr gestartet werden. |
| T16 | Laut Anleitung laufen bei dir FreeCAD 1.1.4, Server 0.8.0 und Werkbank 0.8.0. Kopplung und Auto-Start der Bridge sind eingerichtet. Der Betrieb mit den echten KI-Apps ist bisher nicht getestet. | Die Versionen im Plan passen dazu. Der Test mit den echten KIs steht in Phase 3. |

Aus dem Export des Darkma-AI-Terminals und der Doku von Anthropic (gelesen am 01.12.2026):

| Nr | Tatsache | Folge |
|---|---|---|
| T17 | Dein AI-Terminal ist kein eigenständiger Baustein. Es ist quer durch DarkBot gebaut (React, Protobuf, Gateway, Rust-Kern, eigener Dienst). Die Integrationsanleitung empfiehlt für eine anders gebaute App: Oberfläche als Vorlage, Unterbau dünn neu. | DarkCAD übernimmt die Oberfläche und schreibt den Unterbau im Kern neu, siehe 5.5. |
| T18 | Das Terminal nimmt Bilder an (PNG, JPEG, GIF, WebP) und reicht sie als echte Bilder an Claude weiter, über Büroklammer, Einfügen und Hineinziehen. Heute bis 3,5 MB je Datei. | Die Bildannahme fehlt nicht. Die Grenze wird auf 20 MB angehoben, siehe 5.5. |
| T19 | Anthropic nimmt je Bild höchstens 10 MB nach Kodierung an, das sind rund 7,5 MB Datei, und höchstens 8000 Pixel Kantenlänge. Größere Bilder werden vor der Verarbeitung ohnehin verkleinert. | Ein Bild über dieser Grenze muss DarkCAD vor dem Senden verkleinern. |
| T20 | Die Abo-Anmeldung ist laut Anthropic nur im unveränderten Claude-Code-Programm erlaubt, über Anthropics eigenen Ablauf. Eine fremde App darf kein eigenes Anmeldefenster haben, keine Tokens sammeln oder durchreichen und das Abo nicht für andere Personen nutzen. | DarkCAD startet das unveränderte Claude Code und meldet nie selbst an. Für andere Personen ginge nur der Weg mit API-Key. |

Aus dem DarkBot-Architektur-Kit:

| Nr | Tatsache | Folge |
|---|---|---|
| T21 | In DarkBot kommt Zustand per Push über eine einzige WebSocket-Verbindung. Ein Befehl ist ein einzelner POST mit Protobuf und Quittung. Eine Abfrage läuft nur bei Bedienung oder bei neuer Version des Besitzers. Allgemein verwendbar sind der Transportvertrag, das Gateway ohne DarkBots Aktionen, die Echtzeitschicht des Frontends sowie Stylesheet und Bausteine. | DarkCAD übernimmt diese Teile und baut nur seinen eigenen Teil, siehe Abschnitt 4. |
| T22 | Das Kit übersetzt nicht ohne Anpassung. Im Gateway stecken DarkBots Aktionen und Schemas. | In Phase 0 entsteht daraus ein Gerüst ohne DarkBot-Teile, das übersetzt. |
| T23 | Die Vorlage `DarkCAD.html` benutzt schon dasselbe Stylesheet wie die Bausteine des Kits (`tokens.css`, `v8.css`, Klasse `.v8-app`). | Die Seiten lassen sich mit den Bausteinen genau nach der Vorlage bauen. |
| T24 | Das Gateway liefert die Oberfläche selbst über HTTP aus. | Klicktests laufen im normalen Browser gegen echtes Gateway und echten Kern. Das löst T13. |
| T25 | Dein AI-Terminal hängt an genau dieser Echtzeitschicht. | Mit derselben Schicht in DarkCAD wird das KI-Fenster mit weniger Änderungen übernommen. Die ganze App hat dann eine Technik. |
| T26 | Das Kit ist für macOS gebaut: Unix-Sockets und Prozesszustand über launchd. | DarkCAD benutzt beides nicht, damit Windows später kein Umbau wird, siehe 4.8. |

---

## 3. Entscheidungen

Alle Entscheidungen sind getroffen (Stand 01.12.2026). E1 steht wie in v1. E2, E3 und E4 sind neu gefasst. E5 bis E10 sind neu.

| Nr | Frage | Entscheidung |
|---|---|---|
| E1 | Wo liegt die Ablage? | Fest vorgegeben, ohne Dialog: `11_DarkCAD/` auf deinem Mac, lokal, nicht in iCloud. Darin liegen nur `Rules/` und `Projects/`. Der Ort steht einmal im Programm und lässt sich in der App nicht ändern. Nur die automatischen Tests benutzen einen eigenen Übungsordner. Kundendaten kommen nie ins Repo. |
| E2 | Wie gibt die Bridge frei? | **Von dir bestätigt am 01.12.2026: beide Prüfungen aus, kein Klick in FreeCAD.** Du nimmst in FreeCAD einmal zwei Haken heraus (Einstellungen der Robust MCP Bridge, Gruppe „Local review“: „Review supported MCP Python requests in FreeCAD“ und „Review supported MCP file operations in FreeCAD“) und startest die Bridge neu. Danach fragt FreeCAD nie wieder nach, auch nicht nach einem Neustart. DarkCAD prüft beide Haken beim Verbinden und sagt, wenn einer wieder gesetzt ist. DarkCAD ändert die Einstellungen der Bridge nicht selbst. Folge: Python der KI läuft ohne Rückfrage mit den Rechten deines Benutzers, wie bei Claude Code im Terminal. Die Sicherung liegt deshalb bei DarkCAD: Erlaubnisliste, Nachprüfung nach jedem Python-Aufruf, Wortlaut in der Historie. |
| E3 | Claude in DarkCAD? | **Ja, als eigenes KI-Fenster.** Oben rechts sitzt der Knopf „✦ AI“. Er öffnet ein eigenes Fenster, in dem du mit Claude schreibst. Vorlage ist dein Darkma-AI-Terminal aus DarkBot: Die Oberfläche wird übernommen, der Unterbau im Kern von DarkCAD neu geschrieben. Claude läuft über das unveränderte Claude-Code-Programm von Anthropic mit deinem Abo. Einzelheiten in 5.5. Andere KIs arbeiten weiter von außen über die Tür. |
| E4 | Technik | Nach der DarkBot-Architektur. Oberfläche: React und TypeScript, mit der Echtzeitschicht und den Graphite-Bausteinen aus dem Kit. Gateway: Rust, aus dem Kit, ohne DarkBot-Teile. Vertrag: Protobuf, mit dem Paket `darkcad/v1`. Kern, Tür und Anschluss: Python, wie heute `fc-mcp`, weil der Server der Bridge und die FreeCAD-Skripte ohnehin Python sind. Fenster: Tauri 2. Es startet Gateway und Hintergrunddienst und zeigt die Oberfläche. Alles Python steckt in einem Programm `darkcad`, das die App mitbringt, samt dem Server der Bridge in fester Version (0.8.0). Ein eigenes Python und `uv tool install freecad-robust-mcp` sind dann nicht mehr nötig. Die Werkbank in FreeCAD und die Kopplung bleiben Voraussetzung. DarkCAD prüft beide beim Verbinden. |
| E5 | Wie entsteht die Explosionszeichnung bei beliebigen Modellen? | Feste Regel, siehe Abschnitt 5.4: Jeder sichtbare Körper ist ein Teil. Die Explosion läuft entlang Z. Das Material steht am Teil im Modell. Vorgabeteile aus `Inputs/` erscheinen in der Explosionszeichnung, aber nicht in STEP und DXF. So zeigt es dein Beispiel. |
| E6 | Darf CAD Lock aus der App ohne KI laufen? | Ja. Der Knopf erzeugt die Ausgaben und sperrt. In der Historie steht dann „CAD Lock durch Nutzer, ohne Regelbestätigung der KI“. Über die KI geht CAD Lock nur mit Bestätigung jeder einzelnen Regel. |
| E7 | Regeln „Zeichnungen“ | Sie bleiben änderbar wie in der Vorlage. Nichts ist fest eingetragen. Jede Zeile ist eine Regel für die KI und wird bei CAD Lock einzeln bestätigt, wie jede andere Regel. Unabhängig davon erzeugt CAD Lock immer STEP, Explosionszeichnung und 6 DXF. |
| E8 | Namen mit Umlaut | Ordner und Regeldatei heißen genau wie die Rubrik in der Vorlage: `Projects/Abschirmkäfig/` und `Rules/Abschirmkäfig.md`. v1 schrieb `Abschirmkaefig.md`. DarkCAD schreibt Namen immer in derselben Unicode-Form (NFC) und vergleicht unabhängig davon. |
| E9 | Signieren der Mac-App | Ohne Apple Developer ID, wie heute bei „FreeCAD KI“. Installiert wird mit einem Befehl: Er lädt die Version von GitHub, prüft die Prüfsumme und legt die App nach `/Applications`. So fragt macOS nicht nach. Wer stattdessen die DMG im Browser lädt, muss die App je Version einmal in den Systemeinstellungen freigeben. Eine Developer ID lässt sich später ohne Umbau ergänzen. |
| E10 | Repo öffentlich oder privat? | Öffentlich. Die Mac-Tests bei GitHub sind damit kostenlos. Quelltext und DarkBot-Stylesheet sind für jeden sichtbar. Ins Repo kommen deshalb nie Kundendaten, Schlüssel oder Passwörter. |

---

## 4. Aufbau

### 4.1 Wer mit wem spricht

Die Oberfläche und der Kern, nach der DarkBot-Architektur:

```
Oberfläche (React) ◀─ Zustand per Push, eine WebSocket-Verbindung ─ Gateway (Rust) ◀─ Rahmen ─ Reporter im Hintergrunddienst
      │                                                                 │                             liest Ablage und Zustand,
      ├─ Befehl: ein POST mit Protobuf, Antwort ist eine Quittung ─────▶├─ fester Aufruf: darkcad …   sendet nur bei Änderung
      └─ Abfrage: nur bei Bedienung oder neuer Version ────────────────▶└─ darkcad … --query
                                                                                  │
                                                                                  ▼
                                                                Kern ──▶ Ablage (Rules/, Projects/)
```

Die KIs und FreeCAD, unverändert:

```
KI von außen (Claude Code, Claude Chat, Codex, Cursor, VS Code)
   │  MCP
   ▼
darkcad mcp ── Tür ──▶ freecad-mcp (fest eingebaute Version) ──▶ Bridge in FreeCAD
   │
   ▼
 Kern ──▶ freecadcmd ohne Fenster ──▶ Outputs/  (nur bei CAD Lock und beim Anlegen des Modells)
```

Das KI-Fenster in DarkCAD:

```
Knopf „✦ AI“ ──▶ KI-Fenster ──▶ Gateway ──▶ Hintergrunddienst ──▶ Claude Code (unverändert, dein Abo, ohne eigene Werkzeuge)
                                                                       │  MCP, einziger Server
                                                                       ▼
                                                                  darkcad mcp ── Tür ──▶ wie oben
```

- **Ein Besitzer je Zustand.** Nur der Kern schreibt in die Ablage und entscheidet. Gateway und Reporter lesen und entscheiden nichts.
- **Oberfläche gleich Kommandozeile.** Jeder Knopf ist ein fester Aufruf von `darkcad`. Was die Oberfläche kann, geht auch im Terminal.
- **Jede Änderung ist ein Befehl** mit Anfrage-ID, erwarteter Version und Quittung. Dieselbe Anfrage-ID noch einmal liefert dieselbe Quittung und keine zweite Ausführung.
- **Kein Polling.** Der Reporter überwacht Ablage und Zustand und sendet nur bei Änderung. So erscheint auch die Arbeit der KI ohne Neuladen.
- **Geheimnisse** wie das Passwort zum Entsperren gehen nur über die Standardeingabe an `darkcad`, nie als Argument und nie in den Browser zurück.
- **Der Hintergrunddienst** ist ein Prozess von `darkcad` mit zwei getrennten Teilen: dem Reporter, der nur liest, und den Läufen des KI-Fensters. Die App startet ihn als Kindprozess und beendet ihn mit sich. Seine Rahmen liest das Gateway von seiner Standardausgabe. Das Format der Rahmen ist das aus dem Kit.
- Jede KI startet ihr eigenes `darkcad mcp`. Die KI braucht die App nicht. Die Tür arbeitet auch, wenn die App zu ist.
- Claude im KI-Fenster geht durch dieselbe Tür wie jede KI von außen. Es gibt keinen zweiten Weg zu FreeCAD.

### 4.2 Schichten

Eine Schicht darf nur die Schichten über ihr in dieser Tabelle kennen. Ein Test im CI bricht ab, wenn ein Import diese Regel verletzt.

| Schicht | Aufgabe | Kennt FreeCAD? |
|---|---|---|
| `domain` | Begriffe und Regeln ohne Dateizugriff: Projekt, Rubrik, Revision, Regel, Namensregeln, Werkzeugklassen | nein |
| `store` | Ablage lesen und schreiben: Ordner, Regeldateien, Historie, Schreibschutz. Schreibt immer ganz oder gar nicht. | nein |
| `state` | Gemeinsamer Zustand in den App-Daten: Sitzungen der KIs, aktives Projekt, Dateisperren | nein |
| `gate` | Die Tür: entscheidet für jeden Werkzeugaufruf erlaubt oder abgelehnt, mit Begründung im Klartext | nein |
| `connectors/base` | Die Schnittstelle, die jeder Anschluss erfüllt | nein |
| `connectors/freecad` | FreeCAD starten und prüfen, Werkzeuge durchreichen, Erlaubnisliste, Modell anlegen, Ausgaben erzeugen | ja |
| `agents/claude_code` | Claude Code für das KI-Fenster starten und sperren, Anmeldezustand lesen, laufende Ausgabe lesen | nein |
| `services` | Die Aufgaben: Projekt anlegen, öffnen, speichern, Regeln ändern, CAD Lock, Entsperren, KI eintragen, Sitzungen und Anhänge des KI-Fensters | nein |
| `mcp`, `cli`, `reporter` | Dünne Zugänge. `mcp` ist die Tür für KIs. `cli` ist der einzige Eingang für Befehle, für die Oberfläche wie für das Terminal. `reporter` baut die Projektionen für die Oberfläche und beantwortet Abfragen. Alle rufen nur `services` auf. | nein |

Ein späterer Anschluss (KiCad, Qucs, Altium) ist ein weiterer Ordner unter `connectors/`. Der Rest bleibt unverändert. Mehr Vorbereitung dafür gibt es jetzt nicht.

**Was ein Anschluss liefert:**

| Teil | Bei FreeCAD |
|---|---|
| Rubriken | Coverplate, Blech, Abschirmkäfig, Housing, Others |
| Modellordner und Datei | `FreeCAD/<Ordner>.FCStd` |
| Prüfung der Verbindung | vier Schritte, siehe Phase 3 |
| Werkzeuge mit Einstufung | Erlaubnisliste, siehe 5.2 |
| Ausgaben bei CAD Lock | STEP, Explosionszeichnung, 6 DXF |

### 4.3 Repo

```
DarkCAD/
├── README.md
├── phasenplan_v2.md             der eine Plan
├── DarkCAD.html                 Design-Vorlage, eingefroren
├── design/                      Quelle der Vorlage, Stylesheet, Beispiele, Klicktests (eingefroren)
├── referenz/freecad-ki/         Quellen der heutigen FreeCAD KI, nur zum Nachlesen
├── referenz/darkma-ai-terminal/ Auswahl aus deinem AI-Terminal, Vorlage für das KI-Fenster
├── referenz/darkbot-architektur/ Auswahl aus dem Architektur-Kit, Vorlage für Gateway und Oberfläche
├── core/                        Python-Paket „darkcad“
│   ├── pyproject.toml, uv.lock
│   ├── src/darkcad/             domain, store, state, gate, connectors, agents, services, mcp, cli, reporter
│   └── tests/                   unit, vertrag, tuer, freecad
├── protocol/                    Protobuf-Vertrag: Transport aus dem Kit und das Paket darkcad/v1
├── gateway/                     Rust, aus dem Kit, ohne DarkBot-Teile, mit den Aktionen von DarkCAD
├── frontend/                    React-Oberfläche nach dem Kit
│   ├── src/core/realtime/       Echtzeitschicht aus dem Kit
│   ├── src/shared/ui/           Stylesheet und Bausteine aus dem Kit
│   ├── src/features/darkcad/    Adapter, Store und die Seiten Projekte, Regeln, Settings
│   ├── src/features/ai/         KI-Fenster aus dem Darkma-AI-Terminal
│   └── tests/                   Klicktests und Bildvergleich mit der Vorlage
├── app/                         Tauri: Fenster, Start von Gateway und Hintergrunddienst. Keine Fachlogik.
├── packaging/                   Bau von darkcad als Programm, DMG, Signatur
├── docs/                        architektur.md, tuer.md, entscheidungen/
└── .github/workflows/           ci.yml, release.yml
```

Fachlogik steht nur in `core/`. Im Gateway und in der Oberfläche steht keine. Die Oberfläche zeigt nur an, was der Kern liefert. Einzige Ausnahme: Die Oberfläche zeigt beim Tippen sofort den Ordnernamen, wie in der Vorlage. Der Kern prüft denselben Namen noch einmal. Eine gemeinsame Tabelle mit Prüffällen stellt sicher, dass beide gleich rechnen.

### 4.4 Ablage und App-Daten

```
11_DarkCAD/
├── Rules/
│   ├── Coverplate.md   Blech.md   Abschirmkäfig.md   Housing.md      Others hat keine
│   └── Zeichnungen.md
└── Projects/<Rubrik>/<Nr>_<Name>_Rev<X>_<Y>/
    ├── Inputs/
    ├── FreeCAD/<Ordner>.FCStd
    ├── Outputs/
    ├── Rules/Projektregeln.md
    └── Historie/<Datum>_<Uhrzeit>_<KI>.md      dazu Anhänge/ für Bilder und Texte aus dem KI-Fenster
```

- **Regeldatei:** eine Regel pro Zeile, UTF-8. Die Reihenfolge der Zeilen ist die Nummer der Regel.
- **Namen:** Es gelten die Namensregeln der Vorlage (`cleanName`, `cleanRev`, laufende Nummer, kein doppelter Name mit gleicher Revision). Die Nummer zählt Ordner. Eine neue Revision ist ein neuer Ordner mit neuer Nummer. DarkCAD löscht nie ein Projekt. Der Kern lehnt zusätzlich Namen ab, die unter Windows nicht gehen. So lässt sich eine Ablage vom Mac später unverändert unter Windows benutzen.
- **Geändert:** Das Datum in der Projektliste kommt aus den Dateien des Projekts, nicht aus einer eigenen Liste.

App-Daten liegen außerhalb der Ablage in `~/Library/Application Support/DarkCAD/`: Einstellungen (Ort von FreeCAD), der Hash des Passworts, die Sitzungen der KIs, das Protokoll sowie für das KI-Fenster der eigene Konfigurationsordner und die feste Version von Claude Code.

### 4.5 Gemeinsamer Zustand

- **Sitzung:** Jedes `darkcad mcp` schreibt eine kleine Datei: welche KI (`clientInfo`), seit wann, letzter Aufruf, offenes Projekt. Die App liest diese Dateien für „Verbunden“. Endet der Prozess, gilt die Sitzung als beendet.
- **Aktives Projekt:** In FreeCAD ist immer höchstens ein Projekt aktiv. Öffnet eine zweite KI ein anderes Projekt, lehnt DarkCAD ab und sagt, wer gerade woran arbeitet. Du hast in der App immer Vorrang: „In FreeCAD öffnen“ übernimmt. Die KI erfährt es beim nächsten Aufruf.
- **Versionen:** Jede Regeldatei und jedes Projekt hat eine Version, berechnet aus dem Inhalt. Ein Befehl nennt die Version, die er gesehen hat. Hat sich inzwischen etwas geändert, auch von Hand oder durch eine KI, lehnt der Kern ab, und die Oberfläche zeigt den neuen Stand.
- **Nummern und Schreiben:** Neue Projektnummern vergibt DarkCAD unter einer Dateisperre. So bekommen zwei gleichzeitige Anlagen nie dieselbe Nummer.

### 4.6 Was DarkCAD von der FreeCAD KI übernimmt

| Heute | In DarkCAD |
|---|---|
| `fc-mcp` startet sofort und stürzt nicht ab, auch wenn FreeCAD zu ist. | gleich |
| Die Werkzeugliste kommt bei geschlossenem FreeCAD aus einem Zwischenspeicher. | Die Liste liegt DarkCAD bei, erzeugt aus der eingebauten Server-Version. Ein Zwischenspeicher ist nicht nötig. |
| FreeCAD startet erst beim ersten Werkzeug-Aufruf. | FreeCAD startet bei `darkcad_projekt_oeffnen` oder bei „MCP verbinden“, nicht schon beim Start der KI. |
| Nach einem Neustart von FreeCAD verbindet `fc-mcp` neu. | gleich. DarkCAD öffnet dazu das Projekt wieder. |
| „Verbunden“ heißt: Der Port der Bridge ist offen. | echte Prüfung in fünf Schritten, siehe Phase 3 |
| `fc-connect` trägt `freecad` bei fünf KIs ein, mit Sicherungskopie neben der Datei, bei Claude Code über `claude mcp add`. | gleiche Orte, gleiche Formate, gleiche Sicherung. Eingetragen wird `darkcad`, entfernt wird `freecad`. |
| Die KIs starten eine Kopie in `~/.local/bin`, keinen Verweis. | gleich, siehe Phase 7 |
| Regel in der Anleitung: immer nur eine KI gleichzeitig. | DarkCAD setzt das durch, siehe 4.5. |
| FreeCAD fragt vor jedem Python nach. | keine Nachfrage mehr, siehe E2 |

### 4.7 Bauregeln

Das Programm soll so gebaut sein, wie es ein sehr guter Programmierer von Hand bauen würde: klar getrennt, flach, ohne Ballast. Jede Regel hat eine Prüfung. Wo die Prüfung im CI läuft, bricht ein Verstoß den Stand ab.

**Trennung von Backend und Oberfläche**

| Nr | Regel | Prüfung |
|---|---|---|
| B1 | Drei Teile, drei Ordner: `core/` ist das Backend, `gateway/` die Übergabe, `frontend/` die Oberfläche. Kein Teil benutzt Quelltext eines anderen. Gemeinsam ist nur `protocol/`. | CI: Importregeln in allen drei Sprachen |
| B2 | Die einzige Übergabe zwischen Backend und Oberfläche ist Protobuf. Es gibt kein JSON auf diesem Weg, keinen zweiten Weg und keine gemeinsam benutzte Datei. | CI: Erzeugte Typen stehen in der Oberfläche nur in Echtzeitschicht und Adapter, im Kern nur in `cli` und `reporter`. |
| B3 | Fachlogik steht nur im Kern. Das Gateway entscheidet nichts Fachliches. Die Oberfläche rechnet nichts und zeigt nur an, was der Kern liefert. | Durchsicht am Ende jeder Phase, dazu die Tests aus B2 |
| B4 | Kein Polling. In der Oberfläche holt kein Timer Daten. Der Reporter baut nichts auf Verdacht neu und sendet nur bei Änderung. | CI: Regel gegen Timer für Daten in der Oberfläche. Test: Ohne Bedienung und ohne Änderung fließt keine Anfrage und kein Rahmen. |

**Aufbau des Codes**

| Nr | Regel | Prüfung |
|---|---|---|
| B5 | Abhängigkeiten zeigen nur in eine Richtung, nach der Tabelle in 4.2. Es gibt keine Kreise. | CI: Schichtenregel |
| B6 | Jeder Teil hat eine Aufgabe und eine kleine öffentliche Schnittstelle. Alles andere ist privat. | Durchsicht, dazu B5 |
| B7 | Jeder Teil lässt sich herauslösen. Der Kern läuft ohne Oberfläche, über Kommandozeile und Tür. Die Tür läuft ohne App. Der Anschluss FreeCAD lässt sich gegen einen anderen tauschen. Gateway, Echtzeitschicht und Bausteine bleiben frei von DarkCAD: Alles, was nur DarkCAD betrifft, steht an einer Stelle je Teil. | CI: Die allgemeinen Ordner enthalten keinen Bezug auf DarkCAD. Tests von Kern und Tür laufen ohne Gateway und Oberfläche. |
| B8 | Flach statt verschachtelt. Keine Schicht, die nur weiterreicht. Keine Vererbungsketten. Keine Sammelordner wie „utils“ oder „helpers“. Im Quelltext liegen höchstens drei Ordnerebenen. | CI: Tiefe und verbotene Ordnernamen. Durchsicht |
| B9 | Keine Abstraktion für nur einen Fall. Zwei Ausnahmen sind geplant und begründet: die Schnittstelle der Anschlüsse (weitere Programme folgen) und die Schnittstellen für Plattform-Teile (4.8). | Durchsicht |
| B10 | Nichts auf Vorrat. Es gibt keine Funktion, keinen Schalter und keine Einstellung ohne Bedarf aus diesem Plan. Kein toter und kein auskommentierter Code. | CI: Prüfung auf unbenutzten Code. Durchsicht |
| B11 | Kleine Einheiten. Eine Funktion tut eine Sache. Ihre Verzweigungen sind begrenzt. | CI: Komplexitätsgrenze in allen drei Sprachen |
| B12 | Ein Wert hat genau eine Quelle. Grenzen, Orte und Versionen stehen an einer Stelle und nie als feste Zahl im Code verstreut. Die Themen-Tabelle steht an drei Stellen und wird auf Gleichheit geprüft. | CI: Vergleich der Themen-Tabellen. Durchsicht |
| B13 | Ein Begriff hat genau eine Bedeutung, in Plan, Vertrag, Code und Oberfläche: Projekt, Rubrik, Regel, Revision, Sperre. | Begriffsliste in `docs/`. Durchsicht |
| B14 | Fehler sind Teil der Schnittstelle. Jede Ablehnung hat einen festen Code und einen Klartext. Kein Fehler wird stumm verschluckt. | Tests je Ablehnung |
| B15 | Wenige, feste Abhängigkeiten. Jede hat einen Grund und eine festgelegte Version. | CI: festgelegte Versionen. Durchsicht bei jeder neuen |
| B16 | Kommentare erklären das Warum. Jede öffentliche Schnittstelle hat eine kurze Beschreibung. | Durchsicht |

**Arbeitsweise**

- **Vereinfachen ist ein eigener Schritt.** Jede Phase endet mit einem Durchgang, der nur aufräumt: Was ohne Verlust wegkann, kommt weg. Erst danach gilt die Phase als fertig.
- **Geschwindigkeit wird gemessen, nicht geschätzt.** Pflicht ist: Im Leerlauf arbeitet nichts, es fließt keine Anfrage und kein Rahmen. Start der App, Antwort auf einen Befehl und Öffnen eines Projekts werden in Phase 5 auf dem Mac gemessen und als feste Grenzen in die Tests übernommen.
- **„Durchsicht“** heißt: Die Regel lässt sich nicht maschinell prüfen. Sie wird am Ende jeder Phase Punkt für Punkt durchgegangen, und das Ergebnis steht im Abschlussbericht der Phase.

### 4.8 Mac zuerst, Windows vorbereitet

Die erste Version läuft auf dem Mac mit Apple Silicon (M4). Danach wird dasselbe Programm auf einem Windows-Rechner zu `DarkCAD.exe` übersetzt. Damit das ein Übersetzen bleibt, gelten von Anfang an vier Regeln.

1. **Kein Teil hängt am Mac, wo es nicht sein muss.** DarkCAD benutzt keine Unix-Sockets und kein launchd. Die App startet den Hintergrunddienst als Kindprozess und liest seine Rahmen von der Standardausgabe. Das geht auf beiden Systemen gleich. Das ist eine bewusste Abweichung vom Kit.
2. **Was am System hängt, steht an genau einer Stelle** hinter einer kleinen Schnittstelle. Für Windows wird nur diese Stelle ausgefüllt.
3. **Die Ablage ist auf beiden Systemen gleich.** Namen, die unter Windows nicht gehen, lehnt der Kern schon auf dem Mac ab.
4. **Windows wird von Anfang an mitübersetzt.** Ab Phase 0 läuft im CI ein dritter Lauf auf Windows. Er übersetzt Gateway, Kern und Oberfläche und fährt alle Tests, die kein FreeCAD und keinen Mac brauchen. So schleicht sich kein Code ein, der nur auf dem Mac geht.

| Teil, der am System hängt | Mac | Windows | Stelle |
|---|---|---|---|
| Schreibschutz der Sperre | Dateirechte | Zugriffsrechte | `store`, eine Datei |
| Orte von Ablage und App-Daten | Ordner des Benutzers | Ordner des Benutzers | `state`, eine Datei |
| FreeCAD finden, starten, Datei öffnen | über macOS | über den Programmpfad | `connectors/freecad`, eine Datei |
| Orte der KI-Einträge | wie `fc-connect` | Orte unter Windows | eine Tabelle in `services` |
| Claude Code für das KI-Fenster | Programm für Apple Silicon | Programm für Windows | `agents/claude_code`, eine Datei |
| Fenster | Tauri mit WebKit | Tauri mit WebView2 | `app/`, von Tauri erledigt |
| Verpackung | `.app` und DMG | `.exe` | `packaging/` |

Die Oberfläche wird im CI in beiden Browser-Techniken getestet: WebKit für den Mac, Chromium für Windows. Die Dateiüberwachung des Reporters benutzt eine Bibliothek, die beide Systeme kann.

---

## 5. Festlegungen

### 5.1 Die Tür

Werkzeuge von DarkCAD, wie in v1: `darkcad_projekte`, `darkcad_projekt_oeffnen`, `darkcad_regeln`, `darkcad_speichern`, `darkcad_historie`, `darkcad_cad_lock`, `darkcad_status`. Ein Werkzeug zum Entsperren gibt es für die KI nicht.

1. **Ohne Projekt geht nichts.** Jedes FreeCAD-Werkzeug wird abgelehnt, bis die KI `darkcad_projekt_oeffnen` aufgerufen hat. Die Antwort enthält Rubrik, globale Regeln, Projektregeln und die Zeichnungen-Regel im vollen Wortlaut.
2. **Die Ablehnung ist die verlässliche Anweisung.** Jede Ablehnung sagt im Klartext, was als Nächstes zu tun ist. Die Server-Anweisung (MCP `instructions`) gibt es zusätzlich. Ob eine KI sie beachtet, ist nicht mehr Voraussetzung.
3. **Ein Modell pro Projekt.** Jedes durchgereichte Werkzeug arbeitet am Projektmodell. DarkCAD setzt den Dokumentnamen selbst und lehnt jeden anderen ab.
4. **Nur dieses eine Dokument.** Solange ein Projekt offen ist, darf in FreeCAD genau dieses Dokument offen sein. Sind andere offen, lehnt DarkCAD jede Änderung ab und nennt die Dokumente, die zu schließen sind. DarkCAD schließt nie selbst ein fremdes Dokument, damit keine Arbeit von dir verloren geht.
5. **Nachprüfung nach Python.** Nach jedem Python-Aufruf prüft DarkCAD: Ist nur das Projektmodell offen? Liegt es am richtigen Ort? Sind `Inputs/` und `Outputs/` unverändert? Bei einem Verstoß lehnt DarkCAD die weitere Arbeit ab und schreibt den Verstoß in die Historie.
6. **Gesperrt heißt gesperrt.** Bei CAD Lock lehnt DarkCAD jedes ändernde Werkzeug ab. Ansehen bleibt möglich.
7. **Historie ohne Zutun.** DarkCAD schreibt jeden Werkzeugaufruf mit Zeit und KI in die Historie, jeden Python-Block im Wortlaut, auch jede Ablehnung. Mit `darkcad_historie` schreibt die KI in Klartext dazu, was du wolltest und was sie gemacht hat. Die App zeigt die Klartext-Einträge, wie in der Vorlage.

### 5.2 Erlaubnisliste

Jedes Werkzeug des Servers ist in einer Datei im Anschluss FreeCAD eingestuft. Ein Test im CI bricht ab, wenn ein Werkzeug der eingebauten Server-Version nicht eingestuft ist.

| Klasse | Beispiele | Regel |
|---|---|---|
| ansehen | Objekte auflisten, Bildschirmfoto, Ansicht drehen | erlaubt, sobald ein Projekt offen ist, auch bei CAD Lock |
| ändern | Skizze, Block, Tasche, Bohrung, Verrunden, Verschieben | erlaubt bei offenem, nicht gesperrtem Projekt |
| Datei lesen | STEP und STL importieren | nur aus `Inputs/` des Projekts |
| Python | `execute_python` | nach E2, mit Nachprüfung und Wortlaut in der Historie |
| gesperrt | Dokument anlegen, öffnen, schließen, speichern unter; alle Exporte; alle Makro-Werkzeuge; CAM; Tabellen-Import und -Export | wird der KI nicht angeboten |
| unbekannt | Werkzeuge einer neueren Server-Version | gesperrt, bis sie eingestuft sind |

Speichern geht nur über `darkcad_speichern`. Ausgaben entstehen nur bei CAD Lock. Makros sind gesperrt, weil sie außerhalb des Projekts liegen und ihr Inhalt nicht in der Historie stünde.

### 5.3 Sperre

- **Sperrzustand:** Schreibschutz auf `Inputs/`, `FreeCAD/`, `Outputs/` und `Rules/` des Projekts, auf die Ordner und auf die Dateien. `Historie/` bleibt beschreibbar. Der Schreibschutz ist der Sperrzustand. Eine Statusdatei gibt es nicht.
- **Kein halber Zustand:** DarkCAD sperrt und entsperrt in fester Reihenfolge. Bricht der Vorgang ab, ist das Projekt nicht gesperrt, und ein zweiter Versuch bringt es in Ordnung. Das wird getestet.
- **Nachweis:** Der Historie-Eintrag zu CAD Lock enthält die Prüfsumme (SHA-256) des Modells und jeder Ausgabedatei sowie den Wortlaut aller Regeln zu diesem Zeitpunkt. So lässt sich später zeigen, ob etwas verändert wurde.
- **Entsperren:** nur in der App, mit Benutzer und Passwort, am Anfang `admin` / `admin`. Gespeichert ist nur ein Hash in den App-Daten. Nach dem Entsperren bleiben die Ausgaben liegen, bis der nächste CAD Lock sie ersetzt. DarkCAD vermerkt in der Historie und beim Öffnen, dass sie veraltet sein können.

### 5.4 CAD Lock: die Ausgaben

Die Ausgaben erzeugt `freecadcmd` ohne Fenster aus der gespeicherten Modelldatei, so wie heute `design/beispiele/erzeugen.py`. Das braucht keine Bridge, keinen Klick und keine Makro-Freigabe, und es läuft im Mac-CI mit echtem FreeCAD.

Ablauf, für KI und App derselbe:

1. Über die KI: Sie liefert zu jeder Regel, wie sie erfüllt ist. Fehlt eine Regel oder haben sich die Regeln geändert, lehnt DarkCAD ab und nennt den aktuellen Wortlaut.
2. DarkCAD speichert das Modell und schließt es in FreeCAD.
3. `freecadcmd` erzeugt die 8 Dateien in einem Zwischenordner.
4. DarkCAD prüft, dass alle 8 da und lesbar sind. Erst dann ersetzt es den Inhalt von `Outputs/`.
5. DarkCAD schreibt den Historie-Eintrag mit Prüfsummen und setzt den Schreibschutz.

Die Regel für die Unterlagen (E5):

| Unterlage | Regel |
|---|---|
| Teil | jeder sichtbare Körper auf oberster Ebene des Modells |
| Vorgabeteil | ein Teil, das aus `Inputs/` importiert wurde. DarkCAD kennzeichnet es beim Import im Modell. |
| STEP | alle eigenen Teile in einer Datei, ohne Vorgabeteile: `<Ordner>.step` |
| DXF | Ansicht der eigenen Teile von Vorne, Hinten, Links, Rechts, Oben, Unten, sichtbare Kanten, Maßstab 1:1 in mm: `<Ordner>_<Seite>.dxf` |
| Explosionszeichnung | A4 quer, Isometrie und Schriftfeld wie im Beispiel. Alle Teile, auch Vorgabeteile, entlang Z auseinandergezogen, Reihenfolge nach Höhe. Positionsnummern von oben nach unten. Maßstab aus der Normreihe, auch verkleinert. `<Ordner>_Explosionszeichnung.pdf` |
| Stückliste | Pos., Teil (Name im Modell), Material. Das Material steht am Teil im Modell. Fehlt es, steht „–“. Bei Vorgabeteilen steht „aus Inputs/<Datei>“. |

Das PDF baut der Kern selbst aus der Projektion von FreeCAD, ohne Browser. Wie die Kennzeichnung der Vorgabeteile und das Material im Modell stehen, wird in Phase 4 an echtem FreeCAD festgelegt und getestet.

### 5.5 KI-Fenster

Vorlage ist dein Darkma-AI-Terminal aus DarkBot (Stand `main` `1d7602ef`, 01.12.2026). Die Auswahl, die DarkCAD übernimmt, liegt in `referenz/darkma-ai-terminal/`. Der Rest des Exports liegt nicht im Repo, weil das Repo öffentlich ist.

**Was übernommen wird**

| Teil | In der Vorlage | In DarkCAD |
|---|---|---|
| Knopf „✦ AI“ | `DarkmaButton` und eine CSS-Regel | oben rechts in der Leiste, neben „MCP verbinden“. Er benutzt dasselbe Stylesheet wie DarkCAD. |
| Fenster | `AiTab`, `AiPanels`, `model`, `sniperAi.css` | ein eigenes Fenster der App mit dem Reiter AI, fast unverändert übernommen. Es benutzt dieselbe Echtzeitschicht wie in DarkBot. |
| Datenschicht | Echtzeitschicht, Protobuf und Gateway von DarkBot | dieselbe Schicht aus dem Kit. Neu sind nur die Themen und Befehle von DarkCAD. |
| Ansteuerung von Claude Code | `harness.rs` in Dienst und Engine | im Kern neu geschrieben, mit denselben Entscheidungen und denselben Tests |
| Anhänge | `attachments.rs` | im Kern neu geschrieben, mit den Änderungen unten |
| Sitzungen und Verlauf | eigene Ablage von DarkBot | Dateien in `Historie/` des Projekts |

**Nicht übernommen, zunächst**

- Freigaben per Klick. In DarkCAD entscheidet die Tür. Du wolltest keine Klicks.
- API-Keys mit Kostenzähler und Monatslimit, Ollama. Das wird erst nötig, wenn DarkCAD ohne Abo oder für andere Personen laufen soll. Die Vorlage dafür bleibt in deinem Export.
- Gedächtnis, Rezepte und der Reiter Optimization.

**Claude Code, so wie in DarkBot entschieden**

- **Programm:** das unveränderte Claude-Code-Programm von Anthropic in fester Version, geprüft über Prüfsumme und Signatur. DarkCAD startet es je Nachricht ohne Fenster und liest die laufende Ausgabe.
- **Anmeldung:** einmalig mit deinem Abo über die Anmeldung von Claude Code selbst, in einem eigenen Konfigurationsordner von DarkCAD. DarkCAD hat kein Anmeldefenster und sieht das Token nie. Es zeigt nur den Zustand: angemeldet, nicht angemeldet, läuft ab am. Dein Claude Code in VS Code bleibt davon getrennt.
- **Keine bezahlte API aus Versehen:** Claude Code startet ohne API-Key in der Umgebung. Vor jedem Lauf prüft DarkCAD, dass die Abo-Anmeldung gilt. Sonst startet nichts, und das Fenster sagt, was fehlt.
- **Sperren:**
  - keine eingebauten Werkzeuge, also kein Terminal, keine Dateien, kein Web,
  - einziger MCP-Server ist die Tür von DarkCAD,
  - keine fremde Konfiguration, keine fremden Befehle,
  - nichts fragt nach. Was die Tür nicht erlaubt, wird abgelehnt.
- **Update:** Eine neue Version von Claude Code ist ein eigener Schritt: Version eintragen, Tests laufen lassen. Von allein ändert sich nichts.

**Projekt und Historie**

- Das Fenster arbeitet mit dem aktiven Projekt. Ist keins aktiv, bittet es, erst ein Projekt zu öffnen.
- Der ganze Verlauf steht in `Historie/` des Projekts: was du geschrieben hast, was Claude geantwortet und getan hat. Im KI-Fenster muss Claude dafür nichts selbst eintragen.
- Bei CAD Lock gehen Ansehen und Fragen. Änderungen und Anhänge gehen nicht.

**Anhänge**

- **Wege:** Büroklammer, Einfügen mit Cmd+V und Hineinziehen, wie in der Vorlage.
- **Größe:** bis 20 MB je Datei. In der Vorlage sind es 3,5 MB.
- **Prüfung:** Eine Datei muss wirklich das Format haben, das sie angibt, wie in der Vorlage.

| Art | Was passiert |
|---|---|
| Bild (PNG, JPEG, GIF, WebP) | Claude bekommt es als Bild. Ist es größer, als Anthropic annimmt (T19), verkleinert DarkCAD es vor dem Senden. Das Original bleibt gespeichert. |
| Foto vom iPhone (HEIC) | wird vor dem Senden in JPEG umgewandelt |
| Text (TXT, MD, CSV) | Claude bekommt den Inhalt als Text |
| DXF, STEP, STL, FCStd, PDF und jede andere Datei | landet in `Inputs/` des Projekts, wie bei „+ Datei“. Claude erfährt Name und Ort und arbeitet damit über FreeCAD. |

- **Ablage:** Bilder und Texte gehören zum Gespräch und liegen bei der Historie des Projekts. Alle anderen Dateien liegen in `Inputs/`.
- **Noch zu prüfen in Phase 6:** die sichere Bildgröße beim Weg über Claude Code, und ob Claude ein PDF zusätzlich direkt lesen kann.

---

## 6. Design

Die Oberfläche wird in React mit den Graphite-Bausteinen aus dem Kit gebaut, genau nach der eingefrorenen Vorlage `DarkCAD.html`: dieselben Abschnitte, dieselbe Reihenfolge, dieselben Bedienelemente, nichts dazu. Die Vorlage benutzt schon dasselbe Stylesheet. Zwei Prüfungen sichern das:

- **Freeze:** Die Prüfsumme der Vorlage steht fest und wird bei jedem Stand geprüft, wie in DarkBot. Eine Änderung der Vorlage ist eine neue Datei mit neuer Freigabe von dir.
- **Bildvergleich:** Der CI stellt jede Seite der App neben die Vorlage. Beide werden im selben Lauf mit demselben Browser und denselben Beispieldaten gezeichnet, damit Schrift und Browser keinen Unterschied machen. Der Vergleich hat eine Toleranz für kleine Abweichungen. Bei einem Fehler zeigt er das Bild der Unterschiede.

Farben stehen nur als Variablen aus `tokens.css` im Code, nie als feste Werte. Ein Skript aus dem Kit prüft das.

Die Seiten von DarkCAD bleiben deutsch wie ihre Vorlage. Das KI-Fenster ist englisch wie seine Vorlage in DarkBot.

Erlaubte Abweichungen vom Klickdummy:

| Stelle | Vorlage | App |
|---|---|---|
| Daten | Beispielprojekte | die echte Ablage |
| Settings, Zeile „Vermittler“ | `~/.local/bin/fc-mcp` | „DarkCAD-MCP“ mit seinem Ort |
| Settings, Zeile „MCP-Server“ | `~/.local/bin/freecad-mcp` | der eingebaute Server mit Version |
| Settings, KI-Liste | „Eingetragen“ oder „Fehlt“ | zusätzlich „Verbunden“ mit Uhrzeit. „Eingetragen“ heißt: `darkcad` steht drin und `freecad` nicht. Ist eine KI nicht installiert, steht dort „Nicht installiert“ ohne Knopf. |
| Hinweise „Klickdummy“ | vorhanden | entfallen |
| Leiste oben rechts | „MCP verbinden“ | zusätzlich der Knopf „✦ AI“ (E3) |
| KI-Fenster | – | eigenes Fenster nach deinem Darkma-AI-Terminal (5.5) |
| 3D-Vorschau | lädt three.js und OpenCascade aus dem Internet | beides liegt in der App, gleiche Versionen wie in der Vorlage |

Die Zeile „Makros freigegeben“ aus v1 entfällt, weil DarkCAD keine Makros mehr braucht.

---

## 7. Qualität

| Bereich | Festlegung |
|---|---|
| Sprache | Bezeichner im Quelltext englisch. Texte für dich und für die KI deutsch. Doku deutsch. |
| Python | Version 3.12, Abhängigkeiten fest über `uv.lock`. `ruff` für Stil, `mypy` streng für Typen, `pytest` für Tests. |
| Rust | `cargo fmt`, `clippy` ohne Warnungen, Tests. |
| Oberfläche | TypeScript streng. ESLint mit den Grenzen aus dem Kit: Erzeugte Typen stehen nur in der Echtzeitschicht und im Adapter. Tests mit `vitest` und `playwright`. |
| Abdeckung | `domain` und `gate` mindestens 90 %, weil dort die Regeln der Tür stehen. |
| Vertrag | Protobuf ist der einzige Vertrag zwischen Kern und Oberfläche. Rust, TypeScript und Python werden aus denselben Dateien erzeugt. `buf` prüft Stil und Brüche. Feste Beispiel-Bytes je Nachricht müssen alle drei Sprachen gleich lesen. |
| Versionen | Eine Versionsnummer für Kern und App. Der Server der Bridge ist fest eingebaut (0.8.0). DarkCAD prüft beim Verbinden, ob FreeCAD und die Bridge in FreeCAD dazu passen. |
| Entscheidungen | Jede Entscheidung E1 bis E10 liegt als kurze Datei in `docs/entscheidungen/`. |
| Lizenzen | Die Lizenzhinweise der mitgelieferten Teile liegen der App bei (Server der Bridge, three.js, OpenCascade). Wird in Phase 5 geprüft. Mit dem KI-Fenster kommt React dazu. |
| Daten | Tests benutzen nur künstliche Beispiele. Im Repo liegt nie eine Ablage. |

Die Bauregeln aus 4.7 gehören zu jedem dieser Läufe.

**CI bei GitHub**, bei jedem Stand:

| Lauf | Rechner | Inhalt |
|---|---|---|
| Prüfen | Linux | Stil, Typen, Schichtenregel, Tests von Kern und Tür. Dazu Vertrag prüfen, Gateway bauen und testen, Oberfläche prüfen und testen. |
| Mac | macOS mit Apple Silicon | dieselben Tests, dazu ab Phase 2 der Bau von `darkcad` als Programm, ab Phase 4 Tests mit echtem FreeCAD, ab Phase 5 Bau der App und Starttest, ab Phase 6 Tests des KI-Fensters mit nachgestelltem Claude Code |
| Windows | Windows | übersetzt Gateway, Kern und Oberfläche und fährt alle Tests, die kein FreeCAD und keinen Mac brauchen (4.8) |
| Release | macOS mit Apple Silicon | bei einem Versions-Tag: `DarkCAD.app` und DMG als Download |

Die Verpackung läuft ab Phase 2 im CI mit, nicht erst in Phase 7. So zeigen sich Probleme mit Apple Silicon früh.

**Tests auf deinem Mac:** Was echtes FreeCAD mit Fenster oder eine echte KI braucht, läuft auf deinem Mac. Ist der Mac an die Session angehängt, führe ich diese Tests selbst aus. Sonst bekommst du eine kurze Liste zum Abhaken. Im Plan steht bei jedem Test **[CI]** oder **[Mac]**.

---

## 8. Phasen

### Phase 0 – Grundlage
- Repo in der Struktur aus 4.3, mit CI-Gerüst.
- Gerüst nach dem Kit: Transportvertrag, Gateway ohne DarkBot-Teile, Frontend-Rahmen mit einem Beispielthema. Es übersetzt und läuft im CI.
- Entscheidungen E1 bis E10 (erledigt am 01.12.2026).
- Die Quellen der FreeCAD KI liegen in `referenz/freecad-ki/` (erledigt am 01.12.2026).
- Die Prüfungen der Bauregeln aus 4.7 sind eingerichtet.
- **Test [CI]:** Alle drei Läufe sind grün: Linux, Mac und Windows. Das Gateway startet, die Oberfläche verbindet sich und zeigt das Beispielthema per Push. Ein absichtlicher Verstoß gegen jede maschinell geprüfte Bauregel bricht den Lauf ab.
- **Abnahme:** Du hast den Plan v2 bestätigt.

### Phase 1 – Kern
Die Ablage, ohne FreeCAD und ohne KI.
- `domain`, `store`, `state`, `services`, `cli`.
- Projekte anlegen und auflisten, Namensregeln der Vorlage, laufende Nummer unter Sperre.
- Regeln lesen und schreiben, global und je Projekt.
- Historie schreiben und lesen.
- Sperren und Entsperren mit Schreibschutz und Passwort-Hash.
- Jeder Befehl der Kommandozeile hat Anfrage-ID, erwartete Version und Quittung.
- **Test [CI]:**
  - Die Namensregeln liefern für die Prüftabelle dasselbe wie die Funktionen der Vorlage.
  - Zwei gleichzeitige Anlagen bekommen verschiedene Nummern.
  - Sperren, Abbruch mitten im Sperren, erneutes Sperren, Entsperren mit falschem und richtigem Passwort.
  - Die Historie kommt nach Schreiben und Lesen unverändert zurück.
  - Ein Befehl mit veralteter Version wird abgelehnt. Dieselbe Anfrage-ID noch einmal liefert dieselbe Quittung und führt nichts doppelt aus.
  - Die Schichtenregel hält.

### Phase 2 – Die Tür
DarkCAD-MCP mit dem Anschluss FreeCAD, getestet gegen ein nachgestelltes FreeCAD.
- `gate`, `connectors/base`, `connectors/freecad` (Durchreichung und Erlaubnisliste), `mcp`.
- Die sieben Werkzeuge von DarkCAD.
- Das Verhalten von `fc-mcp` nach 4.6: startet sofort, stürzt nie ab, liefert die Werkzeugliste auch bei geschlossenem FreeCAD.
- Sitzungen und aktives Projekt.
- `darkcad` wird im CI als Programm für Apple Silicon gebaut.
- **Test [CI]** mit einem nachgestellten MCP-Client und einem nachgestellten FreeCAD:
  - FreeCAD zu: Verbinden und Werkzeugliste gehen sofort, ohne FreeCAD zu starten.
  - Der Server der Bridge beendet sich mitten in der Sitzung: DarkCAD-MCP läuft weiter und meldet es im Klartext.
  - Ohne Projekt wird jedes FreeCAD-Werkzeug abgelehnt, mit Klartext.
  - Mit Projekt kommen die Regeln im Wortlaut.
  - Ein fremder Dokumentname wird abgelehnt.
  - Gesperrte Werkzeuge werden nicht angeboten und bei direktem Aufruf abgelehnt.
  - Ein unbekanntes Werkzeug wird abgelehnt.
  - Jedes Werkzeug der eingebauten Server-Version ist eingestuft.
  - Bei einem gesperrten Projekt wird jede Änderung abgelehnt. Ansehen geht.
  - Nach einem Python-Aufruf mit zweitem Dokument greift die Nachprüfung.
  - Die zweite KI mit anderem Projekt wird abgelehnt.
  - Die Historie-Datei ist vollständig, mit Ablehnungen.
  - Das gebaute Programm startet auf dem Mac-Runner und beantwortet eine MCP-Anfrage.

### Phase 3 – FreeCAD echt
Verbindung, Öffnen, Speichern, kein Klick in FreeCAD, KI-Liste.
- **Verbinden** startet FreeCAD und prüft Schritt für Schritt, jeder Schritt mit eigener Meldung:
  1. FreeCAD läuft, Version passt.
  2. Die Bridge antwortet mit Kopplungsschlüssel. Ist die Bridge aus oder fehlt der Schlüssel, sagt DarkCAD, was zu tun ist. Einen vorhandenen Schlüssel ersetzt DarkCAD nie.
  3. Eine Abfrage kommt zurück, und die Werkbank in FreeCAD passt zum eingebauten Server.
  4. Das Projektmodell ist offen, und nur dieses.
  5. Beide Prüfungen der Bridge sind aus (E2). Wenn nicht: Hinweis, welcher Haken wo herauszunehmen ist.
- **Modell anlegen:** `freecadcmd` legt die leere Modelldatei an, ohne Bridge.
- **Öffnen:** über macOS („Öffnen mit FreeCAD“), ohne Nachfrage der Bridge. Klappt das nicht verlässlich, öffnet DarkCAD über die Bridge. Mit E2 fragt auch das nicht nach.
- **Speichern:** über die Bridge an den festen Ort. DarkCAD prüft danach, dass die Datei wirklich neu geschrieben wurde.
- **Neustart:** Beendet jemand FreeCAD, startet der nächste Aufruf es wieder und öffnet das Projekt.
- **KI-Liste:** trägt bei Claude Code, Claude Chat, Codex, Cursor und VS Code `darkcad` ein und entfernt `freecad`. Orte und Formate sind die von `fc-connect`. Sie ändert nur diese beiden Einträge, legt vorher eine Sicherungskopie neben die Datei und kann sie zurückspielen. Ein zweiter Lauf ändert nichts. Ist eine Datei nicht lesbar, schreibt DarkCAD nichts und meldet es.
- **Test [CI]:** Die KI-Liste an nachgestellten Konfigurationsdateien aller fünf KIs: eintragen, andere Einträge bleiben unberührt, zweiter Lauf ändert nichts, Sicherung zurückspielen, kaputte Datei bleibt unangetastet.
- **Test [Mac]:**
  - Verbinden bei geschlossenem FreeCAD: alle fünf Schritte grün.
  - Projekt öffnen, einen Körper modellieren, Python ausführen, speichern: kein einziger Klick in FreeCAD. Dasselbe nach einem Neustart von FreeCAD.
  - FreeCAD während der Arbeit beenden: Der nächste Aufruf startet es neu.
  - Mit jeder der fünf KIs ein Werkzeug aufrufen. Die Sitzung erscheint mit Uhrzeit.
  - Ein fremdes Dokument in FreeCAD öffnen: DarkCAD lehnt Änderungen ab und nennt es.

### Phase 4 – CAD Lock echt
- Die Ausgaben nach 5.4 mit `freecadcmd`, das PDF ohne Browser.
- Kennzeichnung der Vorgabeteile beim Import und Material am Teil.
- `darkcad_cad_lock` mit Bestätigung jeder Regel.
- **Test [CI]** mit echtem FreeCAD auf dem Mac-Runner:
  - Beide Beispielprojekte: 8 Dateien, alle lesbar, danach gesperrt.
  - Die DXF und die STEP stimmen mit den Beispielen in `design/beispiele/` überein (gleiche Linien, gleiche Maße).
  - Die Explosionszeichnung hat die richtigen Positionsnummern und die richtige Stückliste. Ein großes Teil wird verkleinert und passt aufs Blatt.
  - Ein Modell ohne sichtbaren Körper: klare Meldung, keine Sperre.
  - Abbruch mitten in der Erzeugung: `Outputs/` ist unverändert, das Projekt nicht gesperrt.
  - CAD Lock über die KI ohne Bestätigung einer Regel: abgelehnt.
- **Test [Mac]:** CAD Lock an einem echten Projekt von dir. Du prüfst die Explosionszeichnung.

### Phase 5 – App
Die Oberfläche auf dem Gerüst aus Phase 0.
- Vertrag `darkcad/v1`: Themen für Projekte, Regeln, Verbindung und KI-Liste, dazu Abfragen und Befehle.
- Reporter im Hintergrunddienst: baut die Projektionen aus Ablage und Zustand und sendet nur bei Änderung.
- Gateway: die Aktionen von DarkCAD in der Erlaubnisliste, jede als fester Aufruf von `darkcad`. Eine Lese-Route für Dateien des Projekts, für die Vorschau.
- Oberfläche `features/darkcad`: Adapter, Store und die Seiten Projekte, Regeln, Settings nach der Vorlage.
- „Neues Projekt“, „+ Datei“, Regeln ändern, „In FreeCAD öffnen“, CAD Lock, Entsperren, „MCP verbinden“, KI-Liste.
- Vorschau wie in der Vorlage: STEP und FCStd in 3D, PDF, DXF in 2D, ohne Internet.
- Tauri-Fenster: startet Gateway und Hintergrunddienst und zeigt die Oberfläche.
- **Test [CI]:**
  - Die Klicktests der Vorlage, angepasst an die echte Ablage, im Browser gegen echtes Gateway und echten Kern.
  - Freeze der Vorlage und Bildvergleich jeder Seite mit der Vorlage, mit Toleranz.
  - Kein Polling: Ohne Bedienung und ohne Änderung sendet die Oberfläche keine Anfrage.
  - Eine Änderung durch die KI oder von Hand erscheint ohne Neuladen: Historie, Geändert, Sperre, Verbunden.
  - Ein Befehl mit veralteter Version wird abgelehnt, und die Oberfläche zeigt den neuen Stand.
  - Geht die Antwort auf einen Befehl verloren, fragt die Oberfläche genau einmal nach.
  - Das Passwort zum Entsperren steht in keinem Argument, keinem Protokoll und keiner Antwort.
  - Die gebaute App startet auf dem Mac-Runner, startet Gateway und Dienst, liest eine Ablage und meldet Erfolg.
- **Test [Mac]:** PDF-Vorschau und 3D-Vorschau im echten App-Fenster. Wie schnell Befehle und Abfragen antworten.

### Phase 6 – KI-Fenster
Der Knopf „✦ AI“ und das Fenster nach 5.5.
- Knopf oben rechts in der Leiste, er öffnet das KI-Fenster.
- Oberfläche aus der Vorlage übernommen, auf derselben Echtzeitschicht.
- Im Kern: Claude Code starten und sperren, Anmeldezustand, Sitzungen, Verlauf in `Historie/`, Anhänge bis 20 MB.
- Befehle zum An- und Abmelden. Sie starten nur die Anmeldung von Claude Code.
- **Test [CI]** mit einem nachgestellten Claude Code:
  - Die Sperren halten: keine eingebauten Werkzeuge, einziger MCP-Server ist die Tür, keine fremde Konfiguration.
  - Kein API-Key in der Umgebung des Prozesses.
  - Kein Start ohne gültige Abo-Anmeldung, mit Klartext im Fenster.
  - Die Antwort erscheint laufend. Abbrechen beendet sauber. Ein hängender Lauf endet am Zeitlimit.
  - Bild einfügen, hineinziehen und über die Büroklammer: Claude bekommt ein echtes Bild.
  - Ein Bild mit 20 MB wird verkleinert und angenommen. Eine Datei mit falschem Format wird abgelehnt.
  - Eine DXF landet in `Inputs/`, und Claude erfährt Name und Ort.
  - Der Verlauf steht vollständig in `Historie/` des Projekts.
  - Bei CAD Lock: keine Anhänge, keine Änderungen.
  - Klicktests des Fensters in WebKit.
- **Test [Mac]:**
  - Einmal anmelden. Das Fenster zeigt „angemeldet“.
  - „✦ AI“ öffnen, einen Auftrag mit eingefügtem Bildschirmfoto schreiben. Claude modelliert in FreeCAD, ohne Klick in FreeCAD.
  - Danach steht das Gespräch in der Historie des Projekts.
  - Dein Claude Code in VS Code ist unverändert.

### Phase 7 – Mac-App fertig
- `DarkCAD.app` und DMG für Apple Silicon als Version bei GitHub. Installation nach `/Applications` mit einem Befehl, nach E9.
- Die KI-Einträge zeigen auf einen festen Ort außerhalb der App. Dort liegt eine Kopie, kein Verweis. Ein Update der App ändert den Ort nicht.
- Ablösung der App „FreeCAD KI“: Die `freecad`-Einträge sind ersetzt, die Sicherungskopien liegen neben den Dateien. „FreeCAD KI“, `fc-mcp`, `fc-connect` und der Zwischenspeicher von `fc-mcp` werden entfernt.
- **Test [CI]:** Die DMG entsteht, die App darin startet. Der Installationsbefehl legt die App auf dem Mac-Runner nach `/Applications`, und sie startet ohne Nachfrage von macOS.
- **Test [Mac]:** ein ganzer Ablauf mit einem echten Projekt, von „Neues Projekt“ bis CAD Lock und Entsperren, einmal im KI-Fenster und einmal mit Claude Code von außen. Danach ein Update der App: Die KIs bleiben verbunden, und das KI-Fenster bleibt angemeldet.

### Phase 8 – Windows
Das Programm wird auf einem Windows-Rechner zu `DarkCAD.exe` übersetzt. Durch 4.8 ist das kein Umbau.
- Die Stellen aus der Tabelle in 4.8 für Windows ausfüllen: Schreibschutz über Zugriffsrechte, Orte, FreeCAD starten, Orte der KI-Einträge, Claude Code für Windows.
- Verpackung als `.exe`, `darkcad` als Windows-Programm.
- **Test [CI]:** Der Windows-Lauf baut die `.exe`, und sie startet.
- **Test auf dem Windows-Rechner:** derselbe Ablauf wie in Phase 7, mit echtem FreeCAD und einer KI.

### Danach
- Für das KI-Fenster: der Weg mit API-Key und Ollama, falls DarkCAD ohne Abo oder für andere Personen laufen soll.
- Weitere Anschlüsse in eigenen Plänen: KiCad, Qucs, Altium. Altium zuletzt, weil es Windows braucht.

---

## 9. Ehrliche Grenzen

**DarkCAD erzwingt:**
- die Tür für jede KI, die über den Eintrag `darkcad` arbeitet,
- im KI-Fenster zusätzlich: Claude hat dort nur die Werkzeuge der Tür, kein Terminal und keinen Dateizugriff,
- das offene Projekt und das eine Modell bei allen normalen Werkzeugen,
- die Erlaubnisliste,
- die Ausgaben und ihre Vollständigkeit,
- die Sperre gegen jede Änderung über DarkCAD,
- die Historie aller Aufrufe.

**DarkCAD kann nur nachprüfen, nicht verhindern:**
- was Python der KI in FreeCAD tut. Python hat die Rechte deines Benutzers. DarkCAD prüft danach und schreibt den Wortlaut mit.

**DarkCAD kann nicht verhindern:**
- dass eine KI mit Terminal von außen an DarkCAD vorbei arbeitet, zum Beispiel Claude Code im Terminal. Für Claude im KI-Fenster gilt das nicht. Der Kopplungsschlüssel und die Dateien liegen in deinem Benutzerordner. Der Schreibschutz lässt sich mit den Rechten deines Benutzers aufheben. Die Prüfsummen im Historie-Eintrag zeigen danach, dass etwas verändert wurde.
- dass du selbst in FreeCAD von Hand änderst. Das ist erlaubt, steht aber nicht in der Historie.

**Inhaltliche Regeln** wie „immer Messing“ befolgt die KI. DarkCAD stellt sie voran und lässt sich bei CAD Lock jede einzeln bestätigen. Eine automatische Prüfung einzelner Regeln ist ein späterer Schritt.

---

## 10. Risiken

| Risiko | Absicherung |
|---|---|
| Ein Update der Bridge ändert Werkzeuge oder Nachfragen. | Server fest eingebaut, Test der Erlaubnisliste, Versionsprüfung beim Verbinden. |
| Öffnen über macOS verhält sich anders als erwartet. | Ausweichweg über die Bridge, in Phase 3 auf dem Mac entschieden. |
| Die Explosionsregel passt nicht zu jedem Teil. | Phase 4 mit beiden Beispielen und einem echten Projekt von dir. |
| PDF- oder 3D-Vorschau läuft im App-Fenster anders als im Browser. | Früher Test in Phase 5 auf dem Mac. Ausweichweg für PDF: eigene Anzeige in der App. |
| Verpackung und Signatur für Apple Silicon machen Ärger. | Bau ab Phase 2 im CI. |
| FreeCAD mit Fenster läuft im CI nicht stabil. | Diese Tests zählen auf deinem Mac. |
| Das Kit übersetzt nicht ohne Anpassung. | Gerüst ohne DarkBot-Teile in Phase 0, im CI gebaut und getestet. |
| Die Verbindung zum Hintergrunddienst weicht vom Kit ab (Standardausgabe statt Unix-Socket). | In Phase 0 gebaut und in allen drei Läufen getestet. Das Format der Rahmen bleibt das aus dem Kit. |
| Mehr Teile als zuvor: Gateway, Vertrag, Reporter. | bewährter Code aus DarkBot. Jeder Teil wird ab Phase 0 im CI gebaut. |
| Jeder Befehl und jede Abfrage startet `darkcad` neu. Das kostet Zeit. | In Phase 5 gemessen. Ausweichweg: Der laufende Hintergrunddienst beantwortet Abfragen. |
| Eine neue Version von Claude Code ändert Schalter oder Ausgabe. | Feste Version. Ein Update ist ein eigener Schritt mit Tests. |
| Anthropic ändert die Regeln zur Abo-Anmeldung. | Der Weg mit API-Key liegt als Vorlage in deinem Export bereit. |
| Workflow-Dateien lassen sich aus dieser Session nicht pushen. | Dann legst du die eine Datei einmal selbst bei GitHub an. |
| Ohne Developer ID blockiert macOS eine im Browser geladene App. | Installation per Befehl nach E9. Eine Developer ID lässt sich später ergänzen. |

---

## 11. Was sich gegenüber v1 ändert

| v1 | v2 | Grund |
|---|---|---|
| E2: ein Klick pro Sitzung | beide Prüfungen aus, kein Klick | T1 bis T3. Die Zeitfreigabe wäre ein Klick pro Aktionsart und Sitzung gewesen. |
| DarkCAD-Schritte als freigegebene Makros | entfällt. Anlegen und Ausgaben ohne Fenster, Öffnen über macOS. | einfacher, kein Klick, im CI testbar |
| Zeile „Makros freigegeben“ in Settings | entfällt | keine Makros mehr |
| Durchreichung aller Werkzeuge mit Regeln | Erlaubnisliste, Unbekanntes gesperrt | T6 |
| Neues Dokument und Dateizugriffe werden abgelehnt | bei Werkzeugen erzwungen, bei Python nachgeprüft | T5 |
| Sperre auf `FreeCAD/` und `Outputs/` | zusätzlich `Inputs/` und `Rules/` | T11 |
| Keine Statusdatei | bleibt. Dazu Prüfsummen im Historie-Eintrag. | Nachweis |
| Explosionszeichnung „wie bei den Beispielen“ | feste Regel (E5), PDF ohne Browser | T10 |
| CAD Lock: KI und App machen dasselbe | gleiche Funktion. Über die App ohne Regelbestätigung, mit Vermerk. | E6 |
| `Abschirmkaefig.md` | `Abschirmkäfig.md` | E8 |
| App: Tauri mit der HTML-Vorlage | Oberfläche und Gateway nach der DarkBot-Architektur, Tauri als Fenster | deine Vorgabe. Gleiche Bauweise wie DarkBot, das KI-Fenster passt direkt. |
| Klicktest gegen die App | Klicktest im Browser gegen echtes Gateway und echten Kern, dazu Starttest der App | T13, T24 |
| Python bei Windows über `uv` | ein Programm `darkcad`, das die App mitbringt, auf Mac und Windows | kein Python auf dem Rechner nötig |
| E3: Terminal jetzt nicht, Entscheidung nach Phase 6 | KI-Fenster als eigene Phase 6, nach deinem Darkma-AI-Terminal | dein Wunsch: in DarkCAD schreiben, alles in einem Programm |
| Phasen 1 bis 6 | Kern, Tür, FreeCAD echt, CAD Lock, App, KI-Fenster, Mac fertig | Jede Phase ist für sich testbar. CAD Lock kommt vor der App, weil es das größte technische Risiko ist. |
| Bau der Mac-App erst am Ende | Bau im CI ab Phase 2 | Probleme früh sehen |
| Server-Anweisung wird bei fünf KIs nachgewiesen | Ablehnung mit Klartext ist die verlässliche Anweisung | hängt nicht mehr an der KI |
| `fc-mcp` und `fc-connect` ersetzen | ihr Verhalten, ihre Orte und Formate werden übernommen, siehe 4.6 | bewährt und getestet |
| – | Bauregeln mit Prüfung (4.7) | saubere, schlanke Struktur, die sich nicht verfilzt |
| Windows als eigene spätere Phase | Windows von Anfang an mitübersetzt (4.8) | später nur übersetzen, nicht umbauen |
| – | Kern und Anschluss getrennt | KiCad, Qucs und Altium später ohne Umbau |
| – | gemeinsamer Zustand, aktives Projekt, Vorrang des Nutzers | mehrere KIs und die App gleichzeitig |

---

## 12. Stand

Alle Entscheidungen E1 bis E10 sind getroffen. Am 01.12.2026 hast du E2 selbst bestätigt, E3 neu entschieden (KI-Fenster nach deinem Darkma-AI-Terminal) und E4 neu vorgegeben (Aufbau nach der DarkBot-Architektur).

Offen sind zwei Dinge:

1. Der genaue Ort von `11_DarkCAD/` auf deinem Mac, zum Beispiel `Schreibtisch/11_DarkCAD`. Er wird in Phase 1 fest ins Programm eingetragen.
2. Das Gerüst für Phase 0. Es kann aus dem Kit hier im Repo entstehen oder als fertiges Grundgerüst aus dem DarkBot-Projekt kommen.

Vor dem Bau fehlt nur dein Ja zu diesem Plan. Danach beginnt Phase 0, dann Phase 1.
