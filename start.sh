#!/usr/bin/env bash
# Free AI Image Generator - launcher for Linux and macOS.
set -euo pipefail
cd "$(dirname "$0")"

for candidate in python3.13 python3.12 python3 python; do
    if command -v "$candidate" >/dev/null 2>&1; then
        exec "$candidate" app.py "$@"
    fi
done

echo "Python 3.10 or newer was not found." >&2
echo "Install it from your package manager or https://www.python.org/downloads/" >&2
exit 1
