# 06 Portfolio Allocation and Risk Metrics (ML-ready but robust)

## Dual equity curves (always visible)
- Sim NAV: what account value would be
- Food reserve: sum of energy (society survival budget)

## Required risk metrics (per farm and state)
- returns, volatility (EWMA), downside volatility
- max drawdown + drawdown duration
- Sharpe, Sortino, Calmar
- turnover (trades/day) and fee drag
- VaR and CVaR (historical or parametric)
- tail risk (jump frequency), crash sensitivity

## Allocation methods (recommended staged)
Stage 1 (deterministic):
- Volatility targeting
- Risk budgets per farm
- Correlation cap (simple)
Stage 2 (robust portfolio):
- Hierarchical Risk Parity (HRP)
- CVaR-constrained allocation
Stage 3 (ML allocation, controlled):
- online learning (bandit/OCB) to choose among allocators
- ML models must output interpretable constraints or weights, not raw trades

## Risk gates (hard)
- max daily loss
- max gross exposure
- per-farm exposure caps
- trade-rate limits
- kill switch

## Scoring (steady growth > spikes)
Composite score weights:
- stable growth (geom mean)
- low drawdown
- low volatility
- low turnover
- population stability
Venture contributes weakly to final score.
