#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
make
python3 -m uvicorn chronosq.api:app --host 0.0.0.0 --port "${PORT:-8765}"
