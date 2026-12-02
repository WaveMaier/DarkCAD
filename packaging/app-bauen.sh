#!/usr/bin/env bash
# Baut die App DarkCAD mit allem, was sie braucht: den Kern als eigenständiges Programm, die
# Oberfläche und das Fenster. Auf dem Mac entstehen DarkCAD.app und eine DMG.
#
#   packaging/app-bauen.sh
#
# Voraussetzungen: uv, Node 22, Rust über rustup, dazu einmalig: cargo install tauri-cli --locked
# Ergebnis: app/target/release/bundle/
set -euo pipefail
cd "$(dirname "$0")/.."

echo "=== Kern ==="
packaging/darkcad-bauen.sh

echo "=== Oberfläche ==="
(cd frontend && npm ci && npm run build)

echo "=== App ==="
# Die Ergänzung der Einstellungen nennt, was ins Paket kommt. Ohne sie baut die App wie in den
# Tests: ohne Kern und Oberfläche im Paket.
(cd app && cargo tauri build --config tauri.bundle.conf.json)

echo "Fertig: app/target/release/bundle/"
