from __future__ import annotations

from dataclasses import dataclass

from engine_py.core.state import EngineState
from engine_py.execution.fill_models import (
    ExecutionConfig,
    FillResult,
    MarketBar,
    OrderIntent,
    derive_limit_price,
    limit_fill_on_bar,
    market_fill_t_plus_latency,
)


@dataclass(frozen=True)
class RouterDecision:
    accepted: bool
    reason: str
    fill: FillResult | None
    farm_id: str | None = None


@dataclass
class PendingOrder:
    intent: OrderIntent
    decision_bar: MarketBar
    remaining_latency: int
    remaining_ttl: int


class ExecutionRouter:
    def __init__(self, config: ExecutionConfig | None = None) -> None:
        self.config = config or ExecutionConfig()
        self._pending: list[PendingOrder] = []

    def submit(
        self,
        state: EngineState,
        intent: OrderIntent,
        decision_bar: MarketBar,
    ) -> RouterDecision:
        if intent.actor_type != "farm":
            return RouterDecision(accepted=False, reason="non_farm_actor_forbidden", fill=None, farm_id=intent.farm_id)

        if state.orders_today >= state.rails.max_orders_per_day:
            return RouterDecision(accepted=False, reason="order_rate_limit", fill=None, farm_id=intent.farm_id)

        exposure = abs(intent.qty * decision_bar.close) / max(state.sim_nav, 1.0)
        if exposure > state.rails.max_exposure:
            return RouterDecision(accepted=False, reason="max_exposure", fill=None, farm_id=intent.farm_id)

        if state.sim_nav < state.baseline_nav_today * (1.0 - state.rails.max_daily_loss_pct):
            return RouterDecision(accepted=False, reason="max_daily_loss", fill=None, farm_id=intent.farm_id)

        order_type = intent.order_type.lower().strip() or self.config.exec_mode_default
        if order_type not in {"market", "limit"}:
            return RouterDecision(accepted=False, reason="unsupported_order_type", fill=None, farm_id=intent.farm_id)

        state.orders_today += 1

        pending = PendingOrder(
            intent=OrderIntent(
                farm_id=intent.farm_id,
                symbol=intent.symbol,
                side=intent.side,
                qty=intent.qty,
                submitted_step=intent.submitted_step,
                submitted_ts=intent.submitted_ts,
                actor_type=intent.actor_type,
                order_type=order_type,
                limit_price=intent.limit_price,
            ),
            decision_bar=decision_bar,
            remaining_latency=max(0, self.config.latency_steps),
            remaining_ttl=max(1, self.config.limit_ttl_steps),
        )
        self._pending.append(pending)

        return RouterDecision(accepted=True, reason="accepted_pending", fill=None, farm_id=intent.farm_id)

    def on_bar(self, state: EngineState, bar: MarketBar) -> list[RouterDecision]:
        symbol_key = bar.symbol if isinstance(bar.symbol, str) and bar.symbol.strip() else "__default__"
        return self.on_bars(state, {symbol_key: bar})

    def on_bars(self, state: EngineState, bars_by_symbol: dict[str, MarketBar]) -> list[RouterDecision]:
        decisions: list[RouterDecision] = []
        still_pending: list[PendingOrder] = []
        fallback_bar = next(iter(bars_by_symbol.values()), None)

        for order in self._pending:
            if order.remaining_latency > 0:
                order.remaining_latency -= 1

            if order.remaining_latency > 0:
                still_pending.append(order)
                continue

            fill_bar = bars_by_symbol.get(order.intent.symbol)
            if fill_bar is None:
                fill_bar = fallback_bar
            if fill_bar is None:
                still_pending.append(order)
                continue

            if order.intent.order_type == "market":
                fill = self._build_market_fill(state, order, fill_bar)
                decisions.append(RouterDecision(accepted=True, reason="filled_market", fill=fill, farm_id=order.intent.farm_id))
                continue

            fill = self._build_limit_fill(state, order, fill_bar)
            if fill is not None:
                decisions.append(RouterDecision(accepted=True, reason="filled_limit", fill=fill, farm_id=order.intent.farm_id))
                continue

            order.remaining_ttl -= 1
            if order.remaining_ttl <= 0:
                decisions.append(RouterDecision(accepted=False, reason="limit_ttl_expired", fill=None, farm_id=order.intent.farm_id))
            else:
                still_pending.append(order)

        self._pending = still_pending
        return decisions

    def route(
        self,
        state: EngineState,
        intent: OrderIntent,
        next_bar_open: float,
    ) -> RouterDecision:
        # Compatibility shim for existing tests/callers; uses synthetic bars.
        synthetic = MarketBar(ts=intent.submitted_ts, open=next_bar_open, high=next_bar_open, low=next_bar_open, close=next_bar_open)
        submitted = self.submit(state, intent, decision_bar=synthetic)
        if not submitted.accepted:
            return submitted
        decisions = self.on_bar(state, synthetic)
        if not decisions:
            return submitted
        return decisions[0]

    def pending_count(self) -> int:
        return len(self._pending)

    def _build_market_fill(self, state: EngineState, order: PendingOrder, fill_bar: MarketBar) -> FillResult:
        farm = state.get_farm(order.intent.farm_id)
        fill = market_fill_t_plus_latency(
            order.intent,
            decision_bar=order.decision_bar,
            fill_bar=fill_bar,
            position_before=farm.holding.qty,
            cfg=self.config,
        )
        self._apply_fill(state, farm, fill, symbol=order.intent.symbol)
        return fill

    def _build_limit_fill(self, state: EngineState, order: PendingOrder, fill_bar: MarketBar) -> FillResult | None:
        farm = state.get_farm(order.intent.farm_id)
        fill = limit_fill_on_bar(
            order.intent,
            decision_bar=order.decision_bar,
            fill_bar=fill_bar,
            position_before=farm.holding.qty,
            cfg=self.config,
        )
        if fill is None:
            return None
        self._apply_fill(state, farm, fill, symbol=order.intent.symbol)
        return fill

    def _apply_fill(self, state: EngineState, farm, fill: FillResult, symbol: str) -> None:
        farm.holding.qty = fill.position_after
        farm.holding.avg_price = fill.fill_price if fill.position_after != 0 else 0.0
        if fill.position_after != 0:
            # Keep holding symbol synced with latest active intent symbol for multi-symbol execution.
            farm.holding.symbol = symbol
        farm.trades_today += 1
        farm.budget_remaining = max(0, int(farm.budget_remaining) - 1)
        farm.turnover_notional_total += fill.notional
        farm.fee_paid_total += fill.fee_paid
        farm.slippage_paid_total += fill.slippage_paid

        state.sim_nav -= fill.fee_paid + fill.slippage_paid
        state.trades_today += 1
        state.trades_total += 1
        state.total_fees_paid += fill.fee_paid
        state.total_slippage_paid += fill.slippage_paid
        state.turnover_notional_total += fill.notional


def make_limit_intent(intent: OrderIntent, decision_bar: MarketBar, config: ExecutionConfig) -> OrderIntent:
    if intent.order_type.lower().strip() != "limit":
        return intent
    return OrderIntent(
        farm_id=intent.farm_id,
        symbol=intent.symbol,
        side=intent.side,
        qty=intent.qty,
        submitted_step=intent.submitted_step,
        submitted_ts=intent.submitted_ts,
        actor_type=intent.actor_type,
        order_type="limit",
        limit_price=derive_limit_price(intent, decision_bar, config),
    )
