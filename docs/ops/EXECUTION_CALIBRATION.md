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
- `HYSTERESIS_DELTA`
- `CONFIRM_STEPS`
- `COOLDOWN_MIN`
- `CORE_TRADES_PER_DAY`, `ADAPTIVE_TRADES_PER_DAY`, `VENTURE_TRADES_PER_DAY`
- `CORE_MIN_HOLD_MIN`, `ADAPTIVE_MIN_HOLD_MIN`, `VENTURE_MIN_HOLD_MIN`
- `CORE_BTC_WEIGHT`, `ADAPTIVE_WEIGHT`, `VENTURE_WEIGHT`, `VENTURE_CAP`
- `VENTURE_MAX_DD`, `VENTURE_VOL_CAP`, `VENTURE_QUARANTINE_GENS`, `VENTURE_QUARANTINE_WEIGHT`

## Command
```bash
make calibrate_exec
```
Or:
```bash
python -m engine_py.calibration.exec_calibrate --out outputs/calibration/exec_calibration_summary.json --seeds 7,11,13 --steps 180
```
Batch (v2.1 curated universes):
```bash
make calibrate_batch
```
Or:
```bash
python scripts/calibration_batch_v21.py --out-dir outputs/calibration --seeds 7,11,13,17,19,23,29,31,37,41 --steps 180
```

## Outputs
- `outputs/calibration/exec_calibration_summary.json`
- `outputs/calibration/calibration_summary_multi.json`
- `outputs/calibration/recommended_defaults_multi.json`
- `outputs/calibration/recommended_drift_thresholds.json`
- `outputs/calibration/safe_universes.json`
- `outputs/calibration/drift/reference_profiles/index.json`
- `outputs/calibration/drift/reference_profiles/<mode_id>/<profile_id>.json|md`
- Contains per-point/per-seed metrics and `recommended_defaults` + `safe_ranges`.
- Multi-symbol calibration summary includes:
  - `modes`: `btc_only`, `btc_eth`, `curated_list_small`, `curated_list_medium`
  - `safe_universes`
  - `recommended_drift_thresholds` (`green_threshold`, `red_threshold`)
  - go-score/turnover distributions
  - feed incident rates and drift-state distributions
- Runtime truth-layer artifacts per run:
  - `metrics_step.csv` (NAV/Food curves + live score context)
  - `metrics_day.csv` (daily risk/turnover/drag + Go Score)
  - `council/minutes_YYYY-MM-DD.md|json`
  - `drift/drift_report_YYYY-MM-DD.json|md` now includes selected reference profile id/hash.

Reference profile refresh:
```bash
make build_reference_profiles
```

## Metrics Reviewed
- Sharpe, Sortino, Calmar
- Max drawdown
- Turnover
- Fee drag and slippage drag
- Death waves count
- Stability score (`growth - vol - DD - turnover`)
- Go/No-Go composite score (0..100):
  - Calmar (25%)
  - Sharpe (20%)
  - Low volatility stability (20%)
  - Low drawdown (20%)
  - Low turnover (10%)
  - Robustness placeholder (5%)

## Dual Curves
- `nav_total` (paper account equity) and per-farm NAV (`nav_core`, `nav_adaptive`, `nav_venture`)
- `food_total` (state energy reserve) and `food_security_index`
- Both are step-series artifacts for HUD sparkline replay and daily council inputs.

## Operator Guidance
1. Keep recommendations within reported safe ranges.
2. Keep `UNIVERSE_MODE` and symbol set conservative:
   - `btc_only` until stability is verified
   - `btc_eth` only after population unlock and drift gate remains non-red
3. Keep farms-only gate defaults conservative to preserve stable trade count:
   - hysteresis + confirm must block noisy flips
   - min-hold + cooldown must exceed 1-minute churn
   - daily farm budgets must cap worst-case turnover
4. Apply changes to `config/runtime.env`.
5. Run `make runtime_tests` and `make runtime_chaos`.
6. Keep broker execution disabled in this cycle.
