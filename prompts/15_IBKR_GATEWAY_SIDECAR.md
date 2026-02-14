# Prompt 15 — IBKR Gateway sidecar (paper first)

Implement:
- IBKR Gateway adapter skeleton (paper account first)
- pacing and reconnect logic
- order/position reconciliation
- engine BrokerAdapter interface

Deliver:
- `sidecars/ibkr` stub with paper connectivity test
- replay remains independent from IBKR
