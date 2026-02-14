# Calibration Design & Schema (Auditable)
Version: 1.0.0

## Purpose
Calibration tunes **physics** (execution costs, maintenance drag, risk rails), not “alpha”.

## Parameter space (starter)
PARAM_SPACE = {
  fee_bps: [0, 1, 2, 5],
  slippage_bps: [0, 2, 5, 10],
  latency_sec: [0, 0.5, 1.0],
  min_hold_steps: [1, 10, 60],
  hysteresis_delta: [0.05, 0.10, 0.20],
  maintenance_base: [0.001, 0.005, 0.01],
  maintenance_gamma: [0.5, 1.0, 2.0],
  max_trades_per_day_core: [1, 2, 4, 6],
  max_daily_loss_pct: [0.5, 1.0, 2.0],
}

## Sampling
Use Latin Hypercube / Sobol sampling to choose ~200 points.

## Seeds
>= 30 seeds per param point.

## Metrics (aggregate)
- return_median, return_p10
- sharpe_median, sharpe_p10
- calmar_median, calmar_p10
- max_dd_median
- trades_per_day_mean
- population_stability
- runtime_s, memory_peak

## Walk-forward anti-overfit
Split time:
- train window (80%)
- test window (20%)
Calibrate on train, score on test. Store both.

## Output schema (calibration_summary.json)
{
  calibration_id,
  code_commit,
  dataset_hash,
  param_space,
  results: [
    { param_set, seeds_used, metrics_agg, fitness_score }
  ],
  recommended_params,
  sensitivity_analysis
}

## Governance
Every production run stores calibration_id in run_meta.
No overwriting: new calibrations get new ids.
