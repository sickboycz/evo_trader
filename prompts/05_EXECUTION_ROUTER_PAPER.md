# Prompt 05 — Execution engine + Router (paper)

Implement:
- fill model: open_{t+1} by default
- fees + slippage proxy
- OrderIntent -> Router -> Fill
- global risk rails (max exposure, max daily loss, order rate)
- farm-only trading (no individual trading)

Deliver:
- `engine_py/execution/router.py`
- `engine_py/execution/fill_models.py`
- smoke run creates TRADE events and updates NAV
