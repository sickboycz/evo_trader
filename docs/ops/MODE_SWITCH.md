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
5. Resume once checklist is green.
