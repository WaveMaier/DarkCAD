#!/usr/bin/env bash
# Installiert DarkCAD auf dem Mac: legt DarkCAD.app nach /Applications und trägt den Ort der
# Ablage ein. Ohne Apple Developer ID (Entscheidung E9): Weil die App mit diesem Befehl geladen
# und kopiert wird, fragt macOS beim ersten Start nicht nach.
#
#   packaging/installieren.sh                    lädt die neueste Version von GitHub
#   packaging/installieren.sh --version v0.1.0   lädt genau diese Version
#   packaging/installieren.sh --von <DMG>        nimmt eine DMG von diesem Rechner,
#                                                z. B. aus packaging/app-bauen.sh
#
# Ein Update ist derselbe Befehl. Die Einträge der KIs bleiben gültig: Sie zeigen auf eine
# Kopie außerhalb der App, die DarkCAD beim nächsten Start selbst erneuert.
set -euo pipefail

REPO="WaveMaier/DarkCAD"
ZIEL="/Applications/DarkCAD.app"
DATEN="$HOME/Library/Application Support/DarkCAD"
VERSION=""
VON=""

while [ $# -gt 0 ]; do
  case "$1" in
    --version) VERSION="$2"; shift 2 ;;
    --von) VON="$2"; shift 2 ;;
    *) echo "Unbekannte Angabe: $1" >&2; exit 2 ;;
  esac
done

[ "$(uname -s)" = "Darwin" ] || { echo "Dieser Befehl ist für den Mac." >&2; exit 1; }

ARBEIT="$(mktemp -d)"
EINGEHAENGT=""
aufraeumen() {
  [ -n "$EINGEHAENGT" ] && hdiutil detach "$EINGEHAENGT" -quiet || true
  rm -rf "$ARBEIT"
}
trap aufraeumen EXIT

if [ -z "$VON" ]; then
  if [ -z "$VERSION" ]; then
    # Die Adresse der neuesten Version leitet auf ihren Namen weiter.
    VERSION="$(curl -fsSLI -o /dev/null -w '%{url_effective}' "https://github.com/$REPO/releases/latest" | sed 's|.*/tag/||')"
  fi
  BASIS="https://github.com/$REPO/releases/download/$VERSION"
  echo "Lade DarkCAD $VERSION …"
  curl -fsSL -o "$ARBEIT/DarkCAD.dmg" "$BASIS/DarkCAD.dmg"
  curl -fsSL -o "$ARBEIT/DarkCAD.dmg.sha256" "$BASIS/DarkCAD.dmg.sha256"
  SOLL="$(cut -d' ' -f1 "$ARBEIT/DarkCAD.dmg.sha256")"
  IST="$(shasum -a 256 "$ARBEIT/DarkCAD.dmg" | cut -d' ' -f1)"
  [ "$SOLL" = "$IST" ] || { echo "Die Prüfsumme der geladenen Datei stimmt nicht. Nichts wurde installiert." >&2; exit 1; }
  VON="$ARBEIT/DarkCAD.dmg"
fi

[ -f "$VON" ] || { echo "Die Datei $VON gibt es nicht." >&2; exit 1; }

echo "Öffne $VON …"
EINGEHAENGT="$(hdiutil attach "$VON" -nobrowse -readonly | tail -1 | sed 's/.*\(\/Volumes\/.*\)/\1/')"
QUELLE="$EINGEHAENGT/DarkCAD.app"
[ -d "$QUELLE" ] || { echo "In der DMG liegt keine DarkCAD.app." >&2; exit 1; }

if pgrep -x "darkcad-app" >/dev/null; then
  echo "DarkCAD läuft noch. Bitte erst beenden, dann diesen Befehl noch einmal." >&2
  exit 1
fi

# Erst vollständig daneben kopieren, dann tauschen: Die alte App bleibt, bis die neue da ist.
NEU="/Applications/.DarkCAD-neu.app"
rm -rf "$NEU"
ditto "$QUELLE" "$NEU"
rm -rf "$ZIEL"
mv "$NEU" "$ZIEL"
echo "Installiert: $ZIEL"

# Der Ort der Ablage steht nur in den App-Daten dieses Rechners, nie im Repo.
mkdir -p "$DATEN"
EINSTELLUNGEN="$DATEN/settings.toml"
if ! grep -q '^ablage' "$EINSTELLUNGEN" 2>/dev/null; then
  printf 'Wo liegt die Ablage (der Ordner 11_DarkCAD)? Ganzer Pfad: '
  read -r ABLAGE </dev/tty
  ABLAGE="${ABLAGE/#\~/$HOME}"
  [ -n "$ABLAGE" ] || { echo "Ohne Ablage arbeitet DarkCAD nicht. Später eintragen in: $EINSTELLUNGEN" >&2; exit 1; }
  mkdir -p "$ABLAGE/Rules" "$ABLAGE/Projects"
  printf 'ablage = "%s"\n' "$ABLAGE" >>"$EINSTELLUNGEN"
  echo "Ablage eingetragen: $ABLAGE"
fi

cat <<'ENDE'

Fertig. Als Nächstes:
  1. DarkCAD öffnen.
  2. Settings, KI-Liste: bei jeder KI „Eintragen“ klicken, danach die KI neu starten.
  3. In FreeCAD die Werkbank „Robust MCP Bridge“ starten und ihre beiden Nachfragen
     ausschalten. „MCP verbinden“ in DarkCAD prüft das Schritt für Schritt.
  4. Die alte App „FreeCAD KI“ entfernen: packaging/freecad-ki-abloesen.sh
ENDE
