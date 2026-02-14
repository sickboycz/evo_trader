# Prompt 10 — Discord CouncilBot (forward-only)

Implement a self-hosted Discord bot:
- joins one channel
- posts daily agenda + go-live status + digest summary
- slash commands: /status /forecast /checklist /minutes /ask /pause /resume
- forwards questions to LLM provider (online mode only)

Constraints:
- disabled in backtest/calibration
- minimal permissions
- logs conversations as events (hash + timestamp) for audit

Deliver:
- `sidecars/discord` runnable bot
- engine control-plane endpoints consumed by bot
