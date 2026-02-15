# WS SLO Baselines (v2.4)

## Artifacts
- latest soak report:
  - `outputs/ops/ws_soak_report.json`
- history archive:
  - `outputs/ops/ws_soak_history/ws_soak_YYYYMMDD_HHMMSS.json`
- history index:
  - `outputs/ops/ws_soak_index.json`
- baseline profiles:
  - `outputs/ops/ws_baselines/baseline_7d.json`
  - `outputs/ops/ws_baselines/baseline_30d.json`
- trend outputs:
  - `outputs/ops/ws_soak_trend.json`
  - `outputs/ops/ws_soak_trend.md`
  - `outputs/ops/ws_soak_trend.csv`

## Rolling Windows in Index
`ws_soak_index.json` includes:
- `last_7d`
- `last_30d`
- `window_stats.7d`
- `window_stats.30d`

Window stats include:
- `staleness_p50`, `staleness_p95`
- `gaps_5m_p50`, `gaps_5m_p95`
- `reconnects_per_hour_p50`, `reconnects_per_hour_p95`
- `pct_time_healthy`, `pct_time_degraded`, `pct_time_stale`

## Commands
Guarded live soak:
```bash
RUN_LIVE_TESTS=1 make ws_soak
```

Build baselines:
```bash
RUN_LIVE_TESTS=1 make ws_baseline_7d
RUN_LIVE_TESTS=1 make ws_baseline_30d
```

Trend + gate:
```bash
make ws_soak_trend
RUN_LIVE_TESTS=1 make ws_soak_gate_7d
```

## Gate Logic
`ws_soak_trend.py --gate` fails when:
1. absolute SLO threshold breached, or
2. latest run exceeds baseline 7d p95 by `(1 + regression_delta)`

Default `regression_delta` is `0.25`.

Compared metrics:
- `staleness_p95_s`
- `gaps_5m_p95`
- `reconnects_per_hour`

On regression, ops log emits:
- `WS_SLO_REGRESSION`
with:
- metric
- baseline value
- last value
- delta
- reason
