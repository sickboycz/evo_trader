#!/usr/bin/env bash
set -euo pipefail

if command -v unity >/dev/null 2>&1; then
  echo "Unity binary detected; running deterministic smoke artifact capture."
fi
python3 scripts/unity_smoke_render.py
