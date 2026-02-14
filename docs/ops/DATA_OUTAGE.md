# Data Outage Runbook

1. Switch mode to paper: `python scripts/ops.py switch-mode --mode paper`.
2. Verify drift/go-live remains visible in `/status`.
3. Restart market and email sidecars.
4. Re-run smoke replay validation.
5. Document outage window and impact.
