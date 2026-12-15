#!/usr/bin/env bash
# Start the API and the web UI together (see `nenebot dev --help`).
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

# Prefer the project's virtualenv: .venv (uv) or venv (setup.sh).
PYTHON_BIN="python3"
for candidate in "$PROJECT_ROOT/.venv/bin/python" "$PROJECT_ROOT/venv/bin/python"; do
    if [ -x "$candidate" ]; then
        PYTHON_BIN="$candidate"
        break
    fi
done

exec "$PYTHON_BIN" -m nenebot dev "$@"
