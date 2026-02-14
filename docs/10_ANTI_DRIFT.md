# 10 Anti-Drift (Concept drift detection + safety)

## Why
A strategy that looks good in replay can blow up live if the market regime differs.

## Drift metrics (recommended)
Compute on a rolling window of recent live features vs training/reference window.

1) Regime distribution distance:
- KL divergence / Jensen-Shannon divergence of regime probabilities

2) Feature distribution drift:
- PSI (Population Stability Index) per feature
- Wasserstein distance for key features (vol, returns)
- MMD (maximum mean discrepancy) for multivariate

3) Correlation structure drift:
- Frobenius norm distance between correlation matrices

4) Volatility shift:
- ratio of EWMA vol live vs reference

## Drift gate
If drift_score > threshold -> RED
- force paper mode only
- tighten risk and reduce exposure
- council must review

## Live ramp
Even after go-live:
- start with reduced allocation
- increase only after N days stable

## Auditability
Every drift report must be stored with:
- window timestamps
- feature summary stats
- thresholds used
- resulting go-live decision
