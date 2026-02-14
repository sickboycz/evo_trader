# APPENDIX A — Math and Metrics

## Returns
- simple: r_t = (P_t / P_{t-1}) - 1
- log:    r_t = ln(P_t / P_{t-1})

## Volatility
EWMA variance:
  v_t = (1-λ) r_t^2 + λ v_{t-1}
vol = sqrt(v_t)

## Drawdown
equity curve: E_t
peak: max_{i<=t} E_i
drawdown: DD_t = (E_t - peak_t) / peak_t
max drawdown: MDD = min_t DD_t

## Sharpe
Sharpe = mean(r - r_f) / std(r - r_f) * sqrt(A)

## Sortino
Sortino = mean(r - r_f) / std(min(0, r - r_target)) * sqrt(A)

## Calmar
Calmar = CAGR / |MDD|

## Turnover (trade rate)
turnover_day = trades_per_day
penalize high turnover to avoid scalping.

## VaR/CVaR
Historical VaR_α: quantile of returns at α
CVaR_α: mean of returns below VaR_α

## Drift metrics
PSI:
  PSI = Σ (p_i - q_i) ln(p_i / q_i)
JS divergence:
  JS(p,q) = 0.5 KL(p||m) + 0.5 KL(q||m), m = (p+q)/2
Wasserstein distance: W(p,q)
Correlation drift:
  ||Corr_live - Corr_ref||_F

## Go-Live score (example)
Normalize metrics to 0..1 across calibration quantiles.
G = 0.25 Calmar + 0.20 Sharpe + 0.20 Stability + 0.20 (1-MDD) + 0.10 (1-Turnover) + 0.05 Robustness
