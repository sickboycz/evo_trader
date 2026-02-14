# Data Outage Runbook

1. Switch mode to paper: `python scripts/ops.py switch-mode --mode paper`.
2. Verify `/status` shows:
   - `market_data_ready=false`
   - `execution_frozen=true`
   - `frozen_reason=DATA_STALE`
   - `paper_execution_enabled=false`
   - Binance `ws_state`, `staleness_s`, `last_market_bar_close_ts`
3. Unity HUD must show banner:
   - `EXECUTION FROZEN: DATA STALE`
   - last market bar close timestamp and current staleness
4. Restart Binance sidecar and wait for `ws_state=HEALTHY|DEGRADED` with advancing closed klines.
5. Confirm `DATA_RECOVERED` incident is emitted, banner clears, and `paper_execution_enabled=true`.
6. If `market_data_ready=true` but engine is still frozen with `frozen_reason=SIM_STALL`, intervene and restart engine process.
7. Re-run smoke replay validation.
8. Document outage window and impact.
