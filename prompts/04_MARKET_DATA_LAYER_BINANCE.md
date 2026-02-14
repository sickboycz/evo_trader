# Prompt 04 — Binance market data layer (replay first)

Implement:
- dataset cache layout for klines
- 1m bar replay stream from cached data
- exchangeInfo daily universe filter (top K intent -> available)
- bar alignment and missing data policy

Deliver:
- `engine_py/market/binance_replay.py`
- `sidecars/binance` stub for live WS (can be placeholder)
- tests for deterministic bar streaming
