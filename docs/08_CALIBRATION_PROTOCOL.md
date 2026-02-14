# 08 Calibration Protocol (Realism tuning, not overfitting)

## Purpose
Calibration validates the “physics” of the simulation:
- execution costs (fees/slippage/latency)
- stable trade count (anti-scalping)
- maintenance/admin drag (anti mega-state)
- risk limits (survivability)
- regime switching (adaptation)

## Method
- Use many seeds (>=30) for each parameter slice
- Use Latin Hypercube or structured grid over *few* high-impact knobs
- Evaluate by robustness metrics (median + worst-quantile), not best-case

## Key knobs to calibrate (priority)
1) fees/slippage model strength
2) hysteresis thresholds + min-hold
3) maintenance coefficients (m0, m1, gamma)
4) risk caps (max exposure, max daily loss)
5) venture cap and promotion patience
6) drift thresholds for go-live gate

## Outputs
- calibration_summary.json with distributions
- recommended defaults + ranges for settings UI
- plots (NAV curve families, DD distributions)
