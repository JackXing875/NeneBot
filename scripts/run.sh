#!/usr/bin/env bash
# Start the API and the web UI together (see `python -m src.cli dev --help`).
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

PYTHON_BIN="python3"
if [ -x "$PROJECT_ROOT/venv/bin/python" ]; then
    PYTHON_BIN="$PROJECT_ROOT/venv/bin/python"
fi

exec "$PYTHON_BIN" -m src.cli dev "$@"
