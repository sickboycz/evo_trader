#!/usr/bin/env bash
set -euo pipefail

if [[ "${RUN_BINANCE_SELF_CHECK:-0}" != "1" ]]; then
  echo "binance_self_check_skipped"
  exit 0
fi

SYMBOL="${BINANCE_SELF_CHECK_SYMBOL:-BTCUSDT}"
INTERVAL="${BINANCE_SELF_CHECK_INTERVAL:-1m}"
PORT="${BINANCE_SELF_CHECK_PORT:-8011}"

.venv/bin/python -m sidecars.binance.app \
  --mode ws \
  --self-check \
  --symbol "${SYMBOL}" \
  --interval "${INTERVAL}" \
  --port "${PORT}" \
  --env-file config/runtime.env

