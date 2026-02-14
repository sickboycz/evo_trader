#!/usr/bin/env bash
set -euo pipefail

./scripts/smoke_binance_self_check.sh
.venv/bin/python scripts/runtime_tests.py

if [[ "${RUN_LIVE_BINANCE_WS_TESTS:-0}" == "1" ]]; then
  .venv/bin/python -m pytest -q tests_runtime/test_binance_ws_live_15m.py
fi
