#!/bin/bash
# Installiert die FreeCAD-KI-Werkzeuge aus diesem Ordner auf diesen Mac:
#   ~/.local/bin/fc-mcp, ~/.local/bin/fc-connect, /Applications/FreeCAD KI.app
# Die KI-Einstellungen trägt danach die App „FreeCAD KI“ beim ersten Start ein.
set -euo pipefail
cd "$(dirname "$0")"

BIN="$HOME/.local/bin"
APP="/Applications/FreeCAD KI.app"
[ -w /Applications ] || APP="$HOME/Applications/FreeCAD KI.app"
ICON="/Applications/FreeCAD.app/Contents/Resources/freecad.icns"

mkdir -p "$BIN" "$(dirname "$APP")"
# Kopien statt Verweise: die KIs starten fc-mcp, das muss immer lokal verfügbar sein.
install -m 755 fc-mcp fc-connect "$BIN/"

[ -d "$APP" ] && rm -rf "$APP"
osacompile -o "$APP" "apps/FreeCAD KI.applescript" 2>/dev/null || {
  osacompile -o "$APP" "apps/FreeCAD KI.applescript"; echo "Abbruch: App ließ sich nicht bauen." >&2; exit 1; }
cp "$ICON" "$APP/Contents/Resources/applet.icns"
codesign --force --deep -s - "$APP" 2>/dev/null
codesign --verify --deep --strict "$APP"
touch "$APP"

echo "Installiert: $BIN/fc-mcp, $BIN/fc-connect, $APP"
echo "Danach: „FreeCAD KI“ in Programme starten; bei neuen Einträgen die genannten Apps neu starten."
