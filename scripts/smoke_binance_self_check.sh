#!/usr/bin/env bash
set -euo pipefail

if [[ "${RUN_BINANCE_SELF_CHECK:-1}" != "1" ]]; then
  echo "binance_self_check_skipped"
  exit 0
fi

SYMBOL="${BINANCE_SELF_CHECK_SYMBOL:-}"
if [[ -z "${SYMBOL}" && -f "config/runtime.env" ]]; then
  SYMBOL="$(grep -E '^TRADING_SYMBOL=' config/runtime.env | tail -n 1 | cut -d'=' -f2- | tr -d '[:space:]' || true)"
fi
SYMBOL="${SYMBOL:-BTCUSDT}"
INTERVAL="${BINANCE_SELF_CHECK_INTERVAL:-1m}"
PORT="${BINANCE_SELF_CHECK_PORT:-8011}"

OUT="$(.venv/bin/python -m sidecars.binance.app \
  --mode ws \
  --self-check \
  --symbol "${SYMBOL}" \
  --interval "${INTERVAL}" \
  --port "${PORT}" \
  --env-file config/runtime.env)"

echo "${OUT}"

PAYLOAD_JSON="${OUT}" .venv/bin/python - <<'PY'
from __future__ import annotations

import json
import os

payload = json.loads(os.environ["PAYLOAD_JSON"])
if not payload.get("market_data_ready", False):
    raise SystemExit("binance_self_check_failed_market_data")
if payload.get("trade_ready", True):
    raise SystemExit("binance_self_check_trade_ready_must_be_false")
if payload.get("trade_ready_reason") != "policy_market_data_only":
    raise SystemExit("binance_self_check_wrong_trade_ready_reason")
print("binance_self_check_ok")
PY
