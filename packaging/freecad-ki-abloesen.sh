#!/usr/bin/env bash
# Entfernt die alte App „FreeCAD KI“ mit ihren Helfern, nachdem DarkCAD sie abgelöst hat.
# Vorher in DarkCAD bei jeder KI „Eintragen“ klicken: Das ersetzt den Eintrag „freecad“ durch
# „darkcad“ und legt eine Sicherungskopie neben jede geänderte Datei.
#
#   packaging/freecad-ki-abloesen.sh
#
# Der Befehl zeigt zuerst, was er entfernen würde, und fragt dann nach.
set -euo pipefail

TEILE=(
  "/Applications/FreeCAD KI.app"
  "$HOME/Applications/FreeCAD KI.app"
  "$HOME/.local/bin/fc-mcp"
  "$HOME/.local/bin/fc-connect"
  "$HOME/.local/share/fc-mcp"
)

DA=()
for teil in "${TEILE[@]}"; do
  [ -e "$teil" ] && DA+=("$teil")
done

if [ ${#DA[@]} -eq 0 ]; then
  echo "Von „FreeCAD KI“ liegt nichts mehr auf diesem Rechner."
  exit 0
fi

echo "Das würde entfernt:"
printf '  %s\n' "${DA[@]}"
echo
echo "Nicht entfernt wird: FreeCAD selbst, die Robust MCP Bridge und dein Schlüssel für sie."
printf 'Entfernen? Zum Bestätigen „ja“ eingeben: '
read -r ANTWORT
[ "$ANTWORT" = "ja" ] || { echo "Nichts entfernt."; exit 0; }

for teil in "${DA[@]}"; do
  rm -rf "$teil"
  echo "Entfernt: $teil"
done
