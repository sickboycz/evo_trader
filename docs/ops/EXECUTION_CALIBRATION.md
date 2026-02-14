# Execution Realism Calibration

Policy baseline:
- `VENUE_MODE=market_data_only`
- `EXECUTION_MODE=local_paper`
- `LIVE_TRADING_ENABLED=0`

## Purpose
Tune local-paper realism knobs for stability and plausibility, not peak return.

## Knobs
- `MAKER_FEE_BPS`
- `TAKER_FEE_BPS`
- `SLIPPAGE_K`
- `SLIPPAGE_MAX`
- `LATENCY_STEPS`
- `LIMIT_TTL_STEPS`
- `LIMIT_OFFSET_BPS`
- `EXEC_MODE_DEFAULT`

## Command
```bash
make calibrate_exec
```
Or:
```bash
python -m engine_py.calibration.exec_calibrate --out outputs/calibration/exec_calibration_summary.json --seeds 7,11,13 --steps 180
```

## Outputs
- `outputs/calibration/exec_calibration_summary.json`
- Contains per-point/per-seed metrics and `recommended_defaults` + `safe_ranges`.

## Metrics Reviewed
- Sharpe, Sortino, Calmar
- Max drawdown
- Turnover
- Fee drag and slippage drag
- Death waves count
- Stability score (`growth - vol - DD - turnover`)

## Operator Guidance
1. Keep recommendations within reported safe ranges.
2. Apply changes to `config/runtime.env`.
3. Run `make runtime_tests` and `make runtime_chaos`.
4. Keep broker execution disabled in this cycle.
