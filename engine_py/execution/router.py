from __future__ import annotations

from dataclasses import dataclass

from engine_py.core.state import EngineState
from engine_py.execution.fill_models import FillResult, OrderIntent, open_t_plus_1_fill


@dataclass(frozen=True)
class RouterDecision:
    accepted: bool
    reason: str
    fill: FillResult | None


class ExecutionRouter:
    def __init__(self, fee_bps: float = 1.0, slippage_bps: float = 2.0) -> None:
        self.fee_bps = fee_bps
        self.slippage_bps = slippage_bps

    def route(
        self,
        state: EngineState,
        intent: OrderIntent,
        next_bar_open: float,
    ) -> RouterDecision:
        if intent.actor_type != "farm":
            return RouterDecision(accepted=False, reason="non_farm_actor_forbidden", fill=None)

        if state.orders_today >= state.rails.max_orders_per_day:
            return RouterDecision(accepted=False, reason="order_rate_limit", fill=None)

        exposure = abs(intent.qty * next_bar_open) / max(state.sim_nav, 1.0)
        if exposure > state.rails.max_exposure:
            return RouterDecision(accepted=False, reason="max_exposure", fill=None)

        if state.sim_nav < state.baseline_nav_today * (1.0 - state.rails.max_daily_loss_pct):
            return RouterDecision(accepted=False, reason="max_daily_loss", fill=None)

        fill = open_t_plus_1_fill(
            intent,
            next_bar_open=next_bar_open,
            fee_bps=self.fee_bps,
            slippage_bps=self.slippage_bps,
        )

        farm = state.get_farm(intent.farm_id)
        signed_qty = intent.qty if intent.side.upper() == "BUY" else -intent.qty
        new_qty = farm.holding.qty + signed_qty
        farm.holding.avg_price = fill.fill_price if new_qty != 0 else 0.0
        farm.holding.qty = new_qty

        state.sim_nav -= fill.fee_paid + fill.slippage_paid
        state.orders_today += 1

        return RouterDecision(accepted=True, reason="accepted", fill=fill)
