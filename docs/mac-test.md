# Test auf dem Mac: Liste zum Abhaken

Alles, was echtes FreeCAD, echtes Claude Code oder eine echte KI braucht, wird auf dem Mac geprüft (Entscheidung E12). Die Liste folgt den Phasen des Plans.

## Vorbereitung

- [ ] Alle Tests des Repos laufen durch: `checks/alles-testen.sh`
- [ ] Die App baut: `packaging/app-bauen.sh`
- [ ] Die App ist installiert und fragt nach dem Ort der Ablage: `packaging/installieren.sh --von app/target/release/bundle/dmg/*.dmg`
- [ ] DarkCAD startet ohne Nachfrage von macOS. Ein zweiter Start holt das Fenster nach vorn.

## Phase 3: FreeCAD echt

- [ ] „MCP verbinden“ startet FreeCAD und zeigt „FreeCAD verbunden“. Settings zeigt FreeCAD, MCP-Server und DarkCAD-MCP als „Da“ und die Bridge als „Läuft“.
- [ ] Mit eingeschalteter Nachfrage der Bridge nennt die Prüfung der Verbindung den Schalter, der noch an ist.
- [ ] Settings, KI-Liste: „Eintragen“ bei jeder installierten KI. Danach steht dort „Eingetragen“, der alte Eintrag `freecad` ist weg, und neben der Datei liegt eine Sicherungskopie.
- [ ] Eine KI von außen (Claude Code) öffnet ein Projekt über `darkcad_projekt_oeffnen`, baut ein Teil und speichert. In der Liste steht „Verbunden seit …“.
- [ ] „In FreeCAD öffnen“ öffnet das Modell der Revision. Eine KI, die vorher an einem anderen Projekt saß, wird beim nächsten Aufruf abgelehnt.

## Phase 4: CAD Lock echt

- [ ] Der Konstrukteur trägt mit `darkcad_material` ein Material ein. Ein Teil aus `Inputs/` ist nach dem Import als Vorgabeteil gekennzeichnet.
- [ ] Der Prüfer misst mit den fünf Werkzeugen `darkcad_messen_*` und gibt den Prüfbericht ab.
- [ ] CAD Lock erzeugt 8 Dateien in `Outputs/`: STEP, sechs DXF, Explosionszeichnung. Danach ist die Revision gesperrt.
- [ ] Die Explosionszeichnung stimmt: Positionsnummern, Stückliste, Material, Maßstab.
- [ ] Mit ungespeicherten Änderungen in FreeCAD endet CAD Lock mit Klartext, und nichts ist verändert.
- [ ] Entsperren mit Benutzer und Passwort gibt die Revision wieder frei. Die Ausgaben bleiben liegen.

## Phase 5: App

- [ ] Projekte: Baum aus Rubrik, Projekt und Revisionen. „Neues Projekt“ und „Neue Revision“ legen an und öffnen.
- [ ] Eine Änderung durch die KI oder von Hand erscheint ohne Neuladen: Historie, Geändert, Sperre.
- [ ] Vorschau im echten App-Fenster: STEP und FreeCAD-Modell in 3D, DXF in 2D, PDF.
- [ ] „+ Datei“ legt eine Datei in `Inputs/`. Nach einer Änderung an Modell, Regel oder Input tragen die Outputs „veraltet“.
- [ ] Ohne gültigen Prüfbericht ist CAD Lock gesperrt, mit Hinweis. Offene Punkte des Berichts erscheinen vor der Sperre.

## Phase 6: KI-Fenster

- [ ] Die feste Version von Claude Code ist eingetragen (`docs/ki-fenster.md`).
- [ ] „✦ AI“ öffnet das Fenster. `/login` öffnet die Anmeldung von Claude Code im Browser. Danach zeigt das Fenster „Connected“.
- [ ] „+ Session“, Rolle Konstrukteur: ein Auftrag mit eingefügtem Bildschirmfoto. Claude modelliert in FreeCAD, ohne Klick in FreeCAD.
- [ ] „Stop“ bricht einen laufenden Auftrag ab. Der Abbruch steht im Verlauf.
- [ ] Eine Sitzung mit der Rolle Prüfer prüft und gibt den Prüfbericht ab.
- [ ] Das Gespräch steht in der Historie der Revision. Dein Claude Code in VS Code ist unverändert.

## Phase 7: Mac-App fertig

- [ ] Ein ganzer Ablauf an einem echten Projekt: „Neues Projekt“, der Konstrukteur baut, der Prüfer prüft, du löst CAD Lock aus und entsperrst wieder. Einmal im KI-Fenster, einmal mit Claude Code von außen.
- [ ] Nach einem Update der App (neu bauen, neu installieren) bleiben die KIs verbunden und das KI-Fenster angemeldet.
- [ ] Die alte App ist entfernt: `packaging/freecad-ki-abloesen.sh`

## Was du entscheidest

- [ ] Die Befunde 35 bis 37 im Befundregister des Plans: schließen oder verschieben.
- [ ] Der Entwurf für die Rolle einer Sitzung im KI-Fenster: zwei Knöpfe unter „+ Session“.
- [ ] Vorgabeteile, die FreeCAD nicht als gültigen geschlossenen Körper liest, verhindern CAD Lock (so steht es im Plan). Wenn das bei echten Kundendaten stört, lässt es sich auf die eigenen Teile begrenzen.
