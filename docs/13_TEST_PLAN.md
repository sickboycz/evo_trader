# 13 Test Plan

## Unit tests
- determinism: same seed/config -> same top outcomes
- execution: fill rules and fee/slippage math
- risk limits: clamps and kill switch
- drift: thresholds and scoring
- council: minutes generation and bounded policy changes
- presenters: no raw JSON

## Integration tests
- replay run produces artifacts + validation ok
- Unity can load replay and render
- paper forward run: sidecar feed + engine progress + UI updates
- discord forward: bot posts agenda and responds
- email ingest: digest arrives before council and is included

## Smoke scripts
- smoke_replay.sh
- smoke_unity_headless_render.sh
- smoke_sidecars_binance.sh
- smoke_sidecars_ibkr.sh
- smoke_council_daily.sh
