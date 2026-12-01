# DarkCAD – Phasenplan v1

> Ersetzt durch [phasenplan_v2.md](phasenplan_v2.md). Dieser Plan bleibt nur zum Nachlesen.

Stand: 01.12.2026. Grundlage: die Design-Vorlage `DarkCAD.html` (eingefroren am 01.12.2026) und die bestehende FreeCAD KI (`fc-mcp`, `fc-connect`, App „FreeCAD KI“).

DarkCAD ist die einzige Tür zwischen KI und FreeCAD. Die KI arbeitet nur über DarkCAD. DarkCAD gibt ihr die Regeln, lässt nur Arbeit im offenen Projekt zu und erzeugt die Zeichnungen bei CAD Lock immer nach derselben Regel.

---

## 1. Prüfung: Bildet die Vorlage alles ab?

Die Seiten, die Abläufe und das Design passen. Die FreeCAD KI funktioniert heute, weil `fc-connect` bei jeder KI den Server `freecad` einträgt (→ `fc-mcp` → `freecad-mcp` → Bridge in FreeCAD). Damit DarkCAD die Regeln durchsetzen kann, muss sich Folgendes ändern:

| Punkt | Heute (FreeCAD KI) | Mit DarkCAD |
|---|---|---|
| Eintrag bei den KIs | `freecad` → `fc-mcp` | `darkcad` → DarkCAD-MCP. Der Eintrag `freecad` wird entfernt (mit Sicherungskopie). Sonst kann die KI an DarkCAD vorbei direkt in FreeCAD arbeiten, und keine Regel greift. |
| App „FreeCAD KI“ | trägt `freecad` bei Start wieder ein | wird durch DarkCAD ersetzt („MCP verbinden“) und danach entfernt |
| Vermittler | `fc-mcp` | DarkCAD-MCP übernimmt seine Aufgaben (startet sofort, stürzt nicht ab, startet FreeCAD bei Bedarf) |
| „Verbunden“ | nur: Bridge-Port offen | echte Prüfung, siehe Phase 2 |
| Klicks in FreeCAD | Nachfrage bei Python, Makro und Datei | siehe Phase 3 |

Das Design der Vorlage bleibt. In den Settings ändert sich nur der Inhalt von drei Zeilen:
- Die Zeile „Vermittler“ heißt jetzt „DarkCAD-MCP“.
- In der KI-Liste kann neben „Eingetragen“ auch „Verbunden“ stehen. Das geschieht, sobald eine KI DarkCAD wirklich benutzt hat, mit Uhrzeit.
- Die MCP-Tabelle bekommt eine Zeile „Makros freigegeben“.

---

## 2. Entscheidungen

| Nr | Frage | Empfehlung |
|---|---|---|
| E1 | Wo liegt die Ablage (`Rules/`, `Projects/`)? | In `11_DarkCAD/`, wie du es zu Beginn gesagt hast („hier liegt alles“). Darin liegen nur `Rules/` und `Projects/`. Programm, Vorlage und dieser Plan liegen im Git-Repo `WaveMaier/DarkCAD`, nicht in der Ablage. Kundendaten kommen nie ins Repo. |
| E2 | Python der KI in FreeCAD: wie freigeben? | **Zeitfreigabe der Bridge:** ein Klick pro FreeCAD-Sitzung, höchstens 8 h, danach keine Nachfrage mehr. Die Alternative ist „Prüfung aus“, also nie ein Klick. Dann hat die KI über FreeCAD die vollen Rechte deines Benutzers (Dateien, Netz). Es gilt dasselbe wie bei Claude Code im Terminal. |
| E3 | Claude-Terminal in DarkCAD einbauen? | **Jetzt nicht.** Erst Phase 1 bis 6 über MCP, denn das funktioniert mit allen KIs der Liste. Danach entscheiden, ob Phase 8 kommt (siehe Abschnitt 4). |
| E4 | Technik | App: Tauri 2 mit der HTML-Vorlage, wie bei der DarkBot-Desktop-App (Mac als `.app`/DMG, später Windows als `.exe`). DarkCAD-MCP: Python, wie `fc-mcp`. `freecad-mcp` braucht Python ohnehin. |

---

## 3. Phasen

Jede Phase endet mit einem Test. Die nächste Phase beginnt erst, wenn der Test grün ist.

### Phase 0 – Grundlage
- Repo `WaveMaier/DarkCAD` mit Vorlage, Beispielen und Plan (erledigt am 01.12.2026).
- E1 bis E4 entschieden.
- **Test:** Du hast E1 bis E4 bestätigt.

### Phase 1 – DarkCAD-MCP: die eine Tür mit Regeln
DarkCAD-MCP ist der Server, den die KIs eintragen. Er reicht die FreeCAD-Werkzeuge von `freecad-mcp` durch, mit folgenden Regeln:

1. **Ohne Projekt geht nichts.** Jedes FreeCAD-Werkzeug wird abgelehnt, bis die KI `darkcad_projekt_oeffnen` aufgerufen hat. Die Antwort enthält Rubrik, globale Regeln, Projektregeln und die Zeichnungen-Regel im vollen Wortlaut.
2. **Ein Modell pro Projekt.** Beim Öffnen öffnet DarkCAD `FreeCAD/<Ordner>.FCStd`, oder legt es einmal an. Ein neues Dokument, „Speichern unter“ oder Dateizugriffe außerhalb des Projektordners lehnt DarkCAD ab. Gespeichert wird nur über `darkcad_speichern`.
3. **Regeln stehen immer vorne.** Die Server-Anweisung (MCP `instructions`) sagt jeder KI beim Verbinden:
   - erst das Projekt öffnen,
   - die Regeln sind verbindlich,
   - am Ende CAD Lock.

   Claude Code übernimmt diese Anweisung nachweislich in seinen Kontext. Bei Claude Chat, Codex, Cursor und VS Code prüfen wir das in Phase 2.
4. **Gesperrt heißt gesperrt.** Bei einem Projekt mit CAD Lock lehnt DarkCAD jedes ändernde Werkzeug ab. Ansehen bleibt möglich.
5. **Historie ohne Zutun.** DarkCAD schreibt jeden Werkzeugaufruf mit Zeit und KI in `Historie/`, auch jeden Python-Block im Wortlaut. Mit `darkcad_historie` schreibt die KI dazu in Klartext, was du wolltest und was sie gemacht hat. Pro Sitzung entsteht eine Datei: `Historie/<Datum>_<Uhrzeit>_<KI>.md`.
6. **Regeln als Dateien.** Global liegt eine Datei pro Rubrik in `Rules/`: `Coverplate.md`, `Blech.md`, `Abschirmkaefig.md`, `Housing.md` und `Zeichnungen.md`. Others hat keine. Die Projektregeln stehen in `Projects/…/Rules/Projektregeln.md`. Eine Regel ist eine Zeile.

Werkzeuge von DarkCAD-MCP: `darkcad_projekte`, `darkcad_projekt_oeffnen`, `darkcad_regeln`, `darkcad_speichern`, `darkcad_historie`, `darkcad_cad_lock`, `darkcad_status`.

**Test** mit einem nachgestellten MCP-Client wie bei der FreeCAD KI:
- Ohne Projekt wird abgelehnt.
- Mit Projekt kommen die Regeln im Wortlaut.
- Ein neues Dokument wird abgelehnt.
- Speichern geht nur ins Projekt.
- Bei einem gesperrten Projekt wird jede Änderung abgelehnt.
- Die Historie-Datei ist vollständig.

### Phase 2 – Verbindung und KI-Liste
- **KI-Liste:** Sie trägt bei Claude Code, Claude Chat, Codex, Cursor und VS Code den Server `darkcad` ein und entfernt `freecad`. Sie ändert nur diese beiden Einträge, mit Sicherungskopie, wie `fc-connect`. Danach muss die KI neu gestartet werden.
- **„MCP verbinden“** startet FreeCAD und prüft echt, Schritt für Schritt:
  1. FreeCAD läuft.
  2. Die Bridge antwortet mit Kopplungsschlüssel.
  3. Eine Abfrage kommt zurück (FreeCAD-Version).
  4. Das Projektmodell ist offen.

  Jeder Schritt hat seine eigene Meldung, wenn er fehlschlägt.
- **„Verbunden“ pro KI:** DarkCAD-MCP merkt sich, welche KI sich gemeldet hat (`clientInfo`) und wann sie zuletzt etwas aufgerufen hat. Die Settings zeigen das an.
- **Test:**
  - Mit jeder der fünf KIs: ein Werkzeug aufrufen. In den Settings steht „Verbunden“ mit Uhrzeit.
  - Während der Arbeit FreeCAD beenden. Der nächste Aufruf startet FreeCAD neu.
  - Prüfen, ob jede KI die Server-Anweisung beachtet.

### Phase 3 – Keine Klicks in FreeCAD
Die Nachfrage kommt aus der Robust MCP Bridge. Sie prüft drei Dinge: Python-Code, Makros und Dateizugriffe. Die normalen Modellier-Werkzeuge (Skizze, Block, Tasche …) prüft sie nicht.

1. **DarkCAD-Schritte als Makros, einmal freigegeben:** Projekt öffnen, speichern und die CAD-Lock-Ausgaben laufen als feste DarkCAD-Makros. Die Bridge gibt ein Makro einmal pro Version frei (SHA-256 des Inhalts). Danach fragt sie nie wieder, bis ein DarkCAD-Update das Makro ändert.
2. **Modellieren über die normalen Werkzeuge:** keine Nachfrage.
3. **Python der KI:** wie in E2 entschieden.
- **Test:** Ein Projekt öffnen, modellieren, speichern und CAD Lock ausführen, ohne einen einzigen Klick in FreeCAD. Nur bei E2 = Zeitfreigabe: ein Klick zu Beginn der Sitzung.

### Phase 4 – App mit dem Design der Vorlage
- Tauri-App mit genau den Seiten der Vorlage: Projekte, Regeln, Settings.
- Sie liest und schreibt die echte Ablage.
- „Neues Projekt“ legt den Ordner `Projects/<Rubrik>/<Nr>_<Name>_Rev<X>_<Y>/` mit `Inputs/`, `Outputs/`, `FreeCAD/`, `Rules/` und `Historie/` an. Die Nummer läuft über alle Projekte.
- „+ Datei“ kopiert in `Inputs/`.
- Die Vorschau funktioniert wie in der Vorlage: STEP und FCStd in 3D, PDF, DXF in 2D.
- Die 3D-Vorschau soll ohne Internet laufen. Dafür liegen three.js und OpenCascade in der App, nicht im CDN.
- **Test:** der Klicktest der Vorlage (`design/tests/`), angepasst an die App und die echte Ablage.

### Phase 5 – CAD Lock echt
- `darkcad_cad_lock` (KI) und der Knopf CAD Lock (App) machen dasselbe:
  1. Die KI liefert zu **jeder** Regel, wie sie erfüllt ist. DarkCAD schreibt das in die Historie.
  2. FreeCAD erzeugt in `Outputs/`: STEP, Explosionszeichnung (PDF mit Positionsnummern und Stückliste) und DXF von allen 6 Seiten. Das geschieht so wie bei den Beispielen in `design/beispiele/`.
  3. DarkCAD prüft, dass alle 8 Dateien da und lesbar sind.
  4. DarkCAD setzt Schreibschutz auf `FreeCAD/` und `Outputs/`. Der Schreibschutz ist der Sperrzustand. Eine eigene Statusdatei gibt es nicht.
- **Entsperren:** mit Benutzer und Passwort, am Anfang `admin` / `admin`. In der App liegt nur ein Hash in den App-Daten, nie im Quelltext.
- **Ehrlich gesagt:** Was DarkCAD selbst prüft, ist sicher. Das sind:
  - die Tür,
  - das Projekt,
  - das eine Modell,
  - die Ausgaben,
  - die Sperre.

  Inhaltliche Regeln wie „immer Messing“ befolgt die KI. DarkCAD erzwingt sie, indem sie vorne stehen und jede einzeln bestätigt werden muss. Eine automatische Prüfung einzelner Regeln (etwa Material = Messing) ist ein späterer Schritt.
- **Test:**
  - CAD Lock an beiden Beispielprojekten: 8 Dateien, gesperrt.
  - Danach eine Änderung über die KI: abgelehnt.
  - Falsches Passwort: bleibt gesperrt. `admin` / `admin`: entsperrt.

### Phase 6 – Mac-App fertig
- `DarkCAD.app` und DMG, Installation nach `/Applications`.
- Die App „FreeCAD KI“ wird entfernt, die `freecad`-Einträge sind ersetzt.
- **Test:** ein ganzer Ablauf mit Claude Code und einem echten Projekt, von „Neues Projekt“ bis CAD Lock.

### Phase 7 – Windows
- `DarkCAD.exe` (Tauri), DarkCAD-MCP mit Python über `uv`, Pfade und Konfigurationsorte der KIs unter Windows.
- **Test:** derselbe Ablauf wie in Phase 6 auf einem Windows-Rechner.

### Phase 8 – optional: Claude im DarkCAD-Fenster
Entscheidung nach Phase 6.

---

## 4. Claude-Terminal in DarkCAD (zu E3)

| | Nur MCP (Phase 1–6) | Terminal in DarkCAD (Phase 8) |
|---|---|---|
| Offene Programme | DarkCAD, FreeCAD, KI | DarkCAD, FreeCAD |
| KIs | alle aus der Liste | Claude Code (und andere KIs, die im Terminal laufen) |
| Regeln | Tür, Server-Anweisung, Bestätigung bei CAD Lock | dasselbe, zusätzlich startet DarkCAD Claude im Projektordner mit den Regeln im Systemprompt und nur mit dem DarkCAD-Server |
| Historie | Werkzeugaufrufe und Einträge der KI | dazu der ganze Chat (Claude Code speichert ihn ohnehin als Datei) |
| Wartung | gering | höher: Terminal-Einbettung (PTY) auf Mac und Windows, Anpassung bei neuen Claude-Code-Versionen |

**Empfehlung:** Die Regeln funktionieren mit MCP allein. Das Terminal bringt vor allem ein Fenster weniger und den ganzen Chat in der Historie. Erst nach Phase 6 entscheiden, wenn klar ist, wie sehr die drei Fenster im Alltag stören.

---

## 5. Was im Repo liegt

```
DarkCAD/
├── README.md
├── phasenplan_v1.md          dieser Plan
├── DarkCAD.html              Design-Vorlage (Klickdummy), eingefroren 01.12.2026
└── design/
    ├── vorlage.html          Quelle der Vorlage
    ├── bauen.py              baut DarkCAD.html (Stylesheet + Beispiele)
    ├── stylesheet/           DarkBot Graphite: tokens.css, v8.css
    ├── beispiele/            Beispieldateien, von FreeCAD erzeugt, mit Erzeuger-Skripten
    └── tests/                Klicktests (Playwright)
```
