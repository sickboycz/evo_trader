# Mode Switch Runbook

1. Pause system before switching mode.
2. Run `python scripts/ops.py switch-mode --mode <replay|paper|live>`.
3. Validate configuration and control-plane status.
4. Resume once checklist is green.
