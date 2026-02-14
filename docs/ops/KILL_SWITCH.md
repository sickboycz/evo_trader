# Kill Switch Runbook

1. Execute `python scripts/ops.py pause --reason "risk breach"`.
2. Confirm `/status` reports `paused=true` and go-live state.
3. Disable broker sidecars (`ibkr`, `binance`) if active.
4. Archive latest artifacts and incident notes.
5. Resume only after risk signoff.
