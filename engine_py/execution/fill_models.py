from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class OrderIntent:
    farm_id: str
    symbol: str
    side: str
    qty: float
    submitted_step: int
    submitted_ts: str
    actor_type: str = "farm"


@dataclass(frozen=True)
class FillResult:
    filled_qty: float
    fill_price: float
    notional: float
    fee_paid: float
    slippage_paid: float
    model: str = "open_t_plus_1"


def open_t_plus_1_fill(
    intent: OrderIntent,
    next_bar_open: float,
    fee_bps: float = 1.0,
    slippage_bps: float = 2.0,
) -> FillResult:
    if next_bar_open <= 0:
        raise ValueError("next_bar_open must be positive")

    notional = abs(intent.qty) * next_bar_open
    fee_paid = notional * (fee_bps / 10_000.0)
    slippage_paid = notional * (slippage_bps / 10_000.0)
    signed_price = next_bar_open + (next_bar_open * slippage_bps / 10_000.0)

    return FillResult(
        filled_qty=intent.qty,
        fill_price=signed_price,
        notional=notional,
        fee_paid=fee_paid,
        slippage_paid=slippage_paid,
    )
