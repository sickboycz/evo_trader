# Mode Switch Runbook

1. Pause system before switching mode.
2. Run `python scripts/ops.py switch-mode --mode <replay|paper|live>`.
3. Validate runtime policy:
   - `VENUE_MODE=market_data_only`
   - `EXECUTION_MODE=local_paper`
   - `LIVE_TRADING_ENABLED=0`
   - `UNIVERSE_MODE` is one of `btc_only|btc_eth|curated_list`
   - `CURATED_POLICY=strict` for production posture
   - `BASE_ALLOWLIST` and `QUOTE_ALLOWLIST` explicitly set
   - `MAX_SYMBOLS` remains bounded (<=2 in current phase)
4. Validate control-plane `/status`:
   - `broker_execution_ready=false`
   - `live_trading_enabled=false`
   - `paper_execution_enabled` follows feed quality and freeze state
   - `go_score_current` present
5. Confirm posture for this cycle:
   - replay/paper only operations
   - Binance public data only, no private endpoints, no orders
   - farms are the only trading executors (no family/state direct trading)
   - drift gate controls posture (GREEN/YELLOW/RED):
     - RED on core symbols => defensive clamp
     - RED on non-core => symbol disabled, core keeps running
   - advisory council decisions by default (`COUNCIL_AUTOPILOT=0`)
   - settlements/admin ladder is active but non-trading
   - Unity panels are bound to `/status` via typed status model/poller; stale UI data banner appears when polling falls behind
   - drift weather comparisons use persisted reference profiles (see `docs/ops/DRIFT_WEATHER.md`)
6. Resume once checklist is green.
