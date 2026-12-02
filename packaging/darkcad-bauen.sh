#!/usr/bin/env bash
# Baut `darkcad` als eigenständiges Programm: ein Ordner mit allem, was es braucht, ohne
# installiertes Python. Die App bringt diesen Ordner mit, und die KI-Einträge zeigen auf eine
# Kopie davon.
#
#   packaging/darkcad-bauen.sh
#
# Ergebnis: packaging/dist/darkcad/darkcad (unter Windows darkcad.exe).
# Als Ordner, nicht als einzelne Datei: Das Programm ist dann ein einziger Prozess und startet
# ohne Auspacken.
set -euo pipefail
cd "$(dirname "$0")/../core"

uv sync --locked
uv run --with pyinstaller==6.16.0 pyinstaller \
  --noconfirm --clean --onedir --name darkcad \
  --distpath ../packaging/dist --workpath ../packaging/build --specpath ../packaging/build \
  --collect-data darkcad \
  --add-data "$PWD/src/darkcad/connectors/freecad/modell.py:darkcad/connectors/freecad" \
  --collect-all freecad_mcp \
  --copy-metadata darkcad \
  --copy-metadata freecad-robust-mcp \
  ../packaging/darkcad_programm.py

../packaging/dist/darkcad/darkcad --version
# Das Skript, das in FreeCAD läuft, muss als Datei dabei sein: FreeCAD liest es selbst.
find ../packaging/dist/darkcad -name modell.py | grep -q . || {
  echo "modell.py fehlt im gebauten Programm" >&2
  exit 1
}
