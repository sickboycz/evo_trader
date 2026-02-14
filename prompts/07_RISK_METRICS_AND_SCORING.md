# Prompt 07 — Risk metrics, scoring, and go-live score

Implement:
- metrics: Sharpe, Sortino, Calmar, MDD, turnover, CVaR, volatility
- dual curves: NAV vs Food reserve
- composite score for selection/go-live
- venture downweight in state score

Deliver:
- `engine_py/risk/metrics.py`
- `engine_py/scoring/state_score.py`
- tests with known series
