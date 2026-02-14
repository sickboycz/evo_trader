# Execution Specification (Backtest ↔ Paper ↔ Live realism)
Version: 1.0.0

## Problem statement
Minute bars are insufficient to model:
- queue position / microstructure
- partial fills
- rejections / stale data
- broker pacing constraints
Therefore we define a tiered execution model and calibrate it against paper/live fills.

---

## Order types (core set)
Backtest (replay):
- Market
- Limit (TTL)
- Post-only limit (optional)
Paper/live:
- Market
- Limit
- Post-only
- IOC (if supported)

For each type, define:
- how order is created (intent -> order)
- how fill is simulated in replay
- how fill is measured in live

---

## Replay fill rules (1m OHLC)
### Market
Default: fill at open_{t+1} with slippage.
Slippage proxy (range-based):
  slip_bps = k * (high_t - low_t)/close_t * 10_000
Applied adverse direction.

### Limit
Buy limit at p:
- fill if low_t <= p
Sell limit at p:
- fill if high_t >= p
TTL controls persistence.

Partial fills (optional):
- fill fraction as function of candle range and “liquidity proxy”.

---

## Live/paper execution measurement
In live/paper we record:
- intended price
- broker reported fill price(s)
- time-to-fill
- partial fill fractions
We compute implementation shortfall:
  IS = sign * (fill_price - decision_price) / decision_price

---

## Slippage calibration
We fit slippage bps as function of:
- volatility (EWMA)
- order size as % of recent volume (if available)
- time-of-day
- venue + symbol
We store calibration results and warn if live IS diverges.

---

## Stale data rules
If market data age > threshold:
- reject new orders
- clamp exposure
- log DATA_STALE event

---

## IBKR corporate actions (Phase 2+)
If holding equities/ETFs:
- dividends/splits/roll events must adjust positions and NAV.
Backtest can ignore initially; live must reconcile.

---

## Required execution artifacts
- order_intents.parquet
- orders.parquet
- fills.parquet
- execution_quality_metrics.parquet
