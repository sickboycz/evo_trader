# Data Outage Runbook

1. Switch mode to paper: `python scripts/ops.py switch-mode --mode paper`.
2. Verify `/status` shows:
   - `market_data_ready=false`
   - `paper_execution_enabled=false`
   - Binance `ws_state` and `staleness_s` fields
3. Restart Binance sidecar and wait for `ws_state=HEALTHY|DEGRADED`.
4. Confirm `DATA_RECOVERED` incident is emitted and `paper_execution_enabled=true`.
5. Re-run smoke replay validation.
6. Document outage window and impact.
