from engine_py.core.simcore import Engine
from engine_py.execution.fill_models import ExecutionConfig, MarketBar, OrderIntent, market_fill_t_plus_latency, slippage_pct_for_bar
from engine_py.execution.router import ExecutionRouter


def test_slippage_proxy_uses_prior_bar_range() -> None:
    decision = MarketBar(ts="t", open=100.0, high=110.0, low=90.0, close=100.0)
    fill_bar = MarketBar(ts="t1", open=101.0, high=102.0, low=100.0, close=101.5)
    cfg = ExecutionConfig(taker_fee_bps=10.0, slippage_k=0.1, slippage_max=0.05, latency_steps=1)

    slip_pct = slippage_pct_for_bar(decision, cfg.slippage_k, cfg.slippage_max)
    assert round(slip_pct, 6) == 0.02

    fill = market_fill_t_plus_latency(
        OrderIntent(
            farm_id="farm",
            symbol="BTCUSDT",
            side="BUY",
            qty=1.0,
            submitted_step=1,
            submitted_ts="2026-01-01T00:00:00Z",
        ),
        decision_bar=decision,
        fill_bar=fill_bar,
        position_before=0.0,
        cfg=cfg,
    )
    assert round(fill.fill_price, 6) == 103.02
    assert round(fill.fee_paid, 6) == round(fill.notional * 0.001, 6)


def test_router_fill_timing_is_open_t_plus_1() -> None:
    engine = Engine(seed=9)
    router = ExecutionRouter(config=ExecutionConfig(latency_steps=1))
    intent = OrderIntent(
        farm_id=engine.state.farms[0].id,
        symbol="BTCUSDT",
        side="BUY",
        qty=0.01,
        submitted_step=1,
        submitted_ts="2026-01-01T00:00:00Z",
        order_type="market",
    )
    decision_bar = MarketBar(ts="t", open=100.0, high=101.0, low=99.0, close=100.0)
    bar_t1 = MarketBar(ts="t1", open=102.0, high=103.0, low=101.0, close=102.5)

    accepted = router.submit(engine.state, intent, decision_bar=decision_bar)
    assert accepted.accepted is True

    fills = router.on_bar(engine.state, bar_t1)
    assert len(fills) == 1
    assert fills[0].fill is not None
    assert round(fills[0].fill.fill_price, 6) >= 102.0


def test_limit_fill_rule_and_ttl_expiry() -> None:
    engine = Engine(seed=11)
    router = ExecutionRouter(config=ExecutionConfig(latency_steps=0, limit_ttl_steps=1))

    buy_limit = OrderIntent(
        farm_id=engine.state.farms[0].id,
        symbol="BTCUSDT",
        side="BUY",
        qty=0.01,
        submitted_step=1,
        submitted_ts="2026-01-01T00:00:00Z",
        order_type="limit",
        limit_price=99.0,
    )
    decision_bar = MarketBar(ts="t", open=100.0, high=100.0, low=100.0, close=100.0)
    next_bar = MarketBar(ts="t1", open=100.5, high=101.0, low=98.9, close=100.1)

    assert router.submit(engine.state, buy_limit, decision_bar).accepted
    fills = router.on_bar(engine.state, next_bar)
    assert fills[0].accepted is True
    assert fills[0].fill is not None
    assert fills[0].fill.order_type == "limit"

    miss_limit = OrderIntent(
        farm_id=engine.state.farms[0].id,
        symbol="BTCUSDT",
        side="SELL",
        qty=0.01,
        submitted_step=2,
        submitted_ts="2026-01-01T00:01:00Z",
        order_type="limit",
        limit_price=110.0,
    )
    assert router.submit(engine.state, miss_limit, decision_bar).accepted
    no_fill = router.on_bar(engine.state, next_bar)
    assert no_fill[0].accepted is False
    assert no_fill[0].reason == "limit_ttl_expired"
