# Kill Switch Runbook

1. Execute `python scripts/ops.py pause --reason "risk breach"`.
2. Confirm `/status` reports `paused=true` and go-live state.
3. Confirm `/status` reports:
   - `market_data_ready`
   - `paper_execution_enabled=false`
   - `broker_execution_ready=false`
   - `live_trading_enabled=false`
4. Disable sidecars (`binance`, `ibkr`) if active.
5. Archive latest artifacts and incident notes.
6. Resume only after risk signoff.
