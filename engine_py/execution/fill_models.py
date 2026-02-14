from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class MarketBar:
    ts: str
    open: float
    high: float
    low: float
    close: float
    symbol: str = ""


@dataclass(frozen=True)
class ExecutionConfig:
    maker_fee_bps: float = 2.0
    taker_fee_bps: float = 10.0
    slippage_k: float = 0.12
    slippage_max: float = 0.0025
    latency_steps: int = 1
    limit_ttl_steps: int = 3
    limit_offset_bps: float = 5.0
    exec_mode_default: str = "market"


@dataclass(frozen=True)
class OrderIntent:
    farm_id: str
    symbol: str
    side: str
    qty: float
    submitted_step: int
    submitted_ts: str
    actor_type: str = "farm"
    order_type: str = "market"
    limit_price: float | None = None


@dataclass(frozen=True)
class FillResult:
    filled_qty: float
    fill_price: float
    notional: float
    fee_paid: float
    slippage_paid: float
    latency_steps: int
    order_type: str
    position_before: float
    position_after: float
    model: str = "local_paper"


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def bar_range_pct(bar: MarketBar) -> float:
    if bar.close <= 0:
        return 0.0
    return max(0.0, (bar.high - bar.low) / bar.close)


def slippage_pct_for_bar(bar: MarketBar, k_slip: float, slip_max: float) -> float:
    return _clamp(k_slip * bar_range_pct(bar), 0.0, slip_max)


def market_fill_t_plus_latency(
    intent: OrderIntent,
    decision_bar: MarketBar,
    fill_bar: MarketBar,
    position_before: float,
    cfg: ExecutionConfig,
) -> FillResult:
    if fill_bar.open <= 0:
        raise ValueError("fill bar open must be positive")

    side = intent.side.upper()
    direction = 1.0 if side == "BUY" else -1.0
    qty_abs = abs(intent.qty)

    slip_pct = slippage_pct_for_bar(decision_bar, cfg.slippage_k, cfg.slippage_max)
    fill_price = fill_bar.open * (1.0 + slip_pct * direction)

    notional = qty_abs * fill_price
    fee_paid = notional * (cfg.taker_fee_bps / 10_000.0)
    slippage_paid = abs(fill_price - fill_bar.open) * qty_abs

    signed_qty = qty_abs if side == "BUY" else -qty_abs
    position_after = position_before + signed_qty

    return FillResult(
        filled_qty=intent.qty,
        fill_price=fill_price,
        notional=notional,
        fee_paid=fee_paid,
        slippage_paid=slippage_paid,
        latency_steps=max(0, cfg.latency_steps),
        order_type="market",
        position_before=position_before,
        position_after=position_after,
    )


def derive_limit_price(intent: OrderIntent, decision_bar: MarketBar, cfg: ExecutionConfig) -> float:
    if intent.limit_price is not None:
        return intent.limit_price

    side = intent.side.upper()
    offset = cfg.limit_offset_bps / 10_000.0
    if side == "BUY":
        return decision_bar.close * (1.0 - offset)
    return decision_bar.close * (1.0 + offset)


def limit_fill_on_bar(
    intent: OrderIntent,
    decision_bar: MarketBar,
    fill_bar: MarketBar,
    position_before: float,
    cfg: ExecutionConfig,
) -> FillResult | None:
    side = intent.side.upper()
    qty_abs = abs(intent.qty)
    limit_price = derive_limit_price(intent, decision_bar, cfg)

    can_fill = False
    if side == "BUY":
        can_fill = fill_bar.low <= limit_price
    elif side == "SELL":
        can_fill = fill_bar.high >= limit_price

    if not can_fill:
        return None

    fill_price = limit_price
    notional = qty_abs * fill_price
    fee_paid = notional * (cfg.maker_fee_bps / 10_000.0)
    slippage_paid = 0.0

    signed_qty = qty_abs if side == "BUY" else -qty_abs
    position_after = position_before + signed_qty

    return FillResult(
        filled_qty=intent.qty,
        fill_price=fill_price,
        notional=notional,
        fee_paid=fee_paid,
        slippage_paid=slippage_paid,
        latency_steps=max(0, cfg.latency_steps),
        order_type="limit",
        position_before=position_before,
        position_after=position_after,
    )
