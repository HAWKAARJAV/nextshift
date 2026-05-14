#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV_DIR="${VENV_DIR:-$ROOT_DIR/.venv}"
PYTHON_BIN="${PYTHON_BIN:-python3}"

if [[ ! -x "$VENV_DIR/bin/python" ]]; then
  "$PYTHON_BIN" -m venv "$VENV_DIR"
fi

if ! "$VENV_DIR/bin/python" -c 'import setuptools, wheel' >/dev/null 2>&1; then
  "$VENV_DIR/bin/python" -m pip install setuptools wheel >/dev/null || {
    echo "Failed to install setuptools/wheel into $VENV_DIR."
    echo "Run: $VENV_DIR/bin/python -m pip install setuptools wheel"
    exit 1
  }
fi

"$VENV_DIR/bin/python" -m pip install --no-build-isolation -e ".[dev]" >/dev/null

if [[ ! -f "$ROOT_DIR/.env" ]]; then
  cp "$ROOT_DIR/.env.example" "$ROOT_DIR/.env"
fi

exec "$VENV_DIR/bin/python" -m uvicorn sales_outbound_bot.main:app --host 127.0.0.1 --port "${PORT:-8000}"
