# Mode Switch Runbook

1. Pause system before switching mode.
2. Run `python scripts/ops.py switch-mode --mode <replay|paper|live>`.
3. Validate runtime policy:
   - `VENUE_MODE=market_data_only`
   - `EXECUTION_MODE=local_paper`
   - `LIVE_TRADING_ENABLED=0`
4. Validate control-plane `/status`:
   - `broker_execution_ready=false`
   - `live_trading_enabled=false`
   - `paper_execution_enabled` follows feed quality and freeze state
   - `go_score_current` present
5. Confirm posture for this cycle:
   - replay/paper only operations
   - advisory council decisions by default (`COUNCIL_AUTOPILOT=0`)
   - Binance public market data only (no private endpoints, no orders)
6. Resume once checklist is green.
