# Data Outage Runbook

1. Switch mode to paper: `python scripts/ops.py switch-mode --mode paper`.
2. Verify `/status` feed quality:
   - `feed_quality_state=DEGRADED` means no freeze, but risk clamp is active:
     - exposure cap: `DEGRADED_EXPOSURE_CAP`
     - trade budget factor: `DEGRADED_TRADE_BUDGET_FACTOR`
   - `feed_quality_state=STALE|DOWN` means freeze:
     - `market_data_ready=false`
     - `execution_frozen=true`
     - `frozen_reason=DATA_STALE`
     - `paper_execution_enabled=false`
3. Confirm HUD behavior:
   - DEGRADED: `DATA DEGRADED - RISK CLAMP ACTIVE`
   - STALE/DOWN: `EXECUTION FROZEN: DATA STALE`
   - Always show `last_market_bar_close_ts` and `staleness_s`
4. Check sidecar heartbeat fields:
   - `binance.instance_id`
   - `binance.status_seq`
   - `binance.restart_count`
   - `binance.last_seen_wall_ts`
5. If `instance_id` changes, verify `SIDECAR_RESTARTED` incident appears once.
6. Restart Binance sidecar and wait for `feed_quality_state=HEALTHY|DEGRADED` with advancing closed klines.
7. Confirm incidents:
   - `DATA_RECOVERED` after stale incident
   - `DATA_DEGRADED` / `DATA_HEALTHY` on degraded transitions
8. If `market_data_ready=true` but engine is still frozen with `frozen_reason=SIM_STALL`, intervene and restart engine process.
9. Re-run smoke replay validation.
10. Document outage window and impact.
