# 09 Go-Live Checklist and Gates

## Principle
Live trading is allowed only when:
1) strategy performance is stable and robust
2) drift checks indicate market similarity
3) operational systems are healthy
4) risk officer approves (automated + human)

## Required live metrics (always visible)
- Sim NAV curve
- Food reserve curve
- Max drawdown, Calmar, Sharpe, Sortino
- Turnover and fee drag
- CVaR and tail risk flags
- Regime distribution + volatility

## Go-Live score (example)
G = 0.25 Calmar + 0.20 Sharpe + 0.20 Stability + 0.20 (1-MDD) + 0.10 (1-Turnover) + 0.05 Robustness
(where each term is normalized 0..1)

## Gates (must be GREEN)
Integrity:
- no lookahead leakage
- no exploit flags
- deterministic reproducibility pass
Market similarity:
- drift metrics below threshold
- regime alignment and volatility within bounds
Operational:
- sidecars healthy (Binance/IBKR)
- reconciliation OK
Safety:
- kill switch armed
- max daily loss set
- order rate limits enabled
