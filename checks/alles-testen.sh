#!/usr/bin/env bash
# Alle Tests von DarkCAD auf diesem Rechner, der Reihe nach. Bei GitHub läuft nur ein kleiner
# Teil davon; vollständig getestet wird hier.
#
#   checks/alles-testen.sh
#
# Voraussetzungen: uv, Node 22, Rust über rustup. Einmalig für die Tests im Browser:
#   (cd frontend && npx playwright install chromium webkit)
set -euo pipefail
cd "$(dirname "$0")/.."

schritt() { printf '\n=== %s ===\n' "$1"; }

schritt "Kern"
(
  cd core
  uv sync --locked
  uv run ruff format --check . ../checks
  uv run ruff check . ../checks
  uv run mypy
  uv run lint-imports
  uv run vulture
  uv run python scripts/gen_proto.py --check
  uv run python scripts/gen_bridge_tools.py --check
  uv run pytest --cov
  uv run pytest ../checks/tests
  uv run python ../checks/bauregeln.py
)

schritt "Vertrag"
node protocol/scripts/namen-tabelle.mjs --check

schritt "Gateway"
(
  cd gateway
  cargo fmt --check
  cargo clippy --locked --all-targets -- -D warnings
  cargo test --locked
  cargo build --locked
)

schritt "Oberfläche"
(
  cd frontend
  npm ci
  npm run gen:check
  npm run lint:proto
  npm run type-check
  npm run lint
  npm run lint:boundaries
  npm run lint:generic
  npm run lint:css
  npm run lint:unused
  npm run test
  npm run build
)

schritt "Oberfläche, Gateway und Kern zusammen im Browser"
(cd frontend && npm run test:e2e)

schritt "App"
(
  cd app
  cargo fmt --check
  cargo clippy --locked --all-targets -- -D warnings
  cargo test --locked
)

schritt "Gegenprobe: Jeder absichtliche Verstoß macht seine Prüfung rot"
python3 checks/gegenprobe.py

printf '\nAlles grün.\n'
