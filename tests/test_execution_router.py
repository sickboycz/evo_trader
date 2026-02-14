from engine_py.core.simcore import Engine
from engine_py.execution.fill_models import OrderIntent
from engine_py.execution.router import ExecutionRouter


def test_router_accepts_farm_order() -> None:
    engine = Engine(seed=7)
    router = ExecutionRouter()
    intent = OrderIntent(
        farm_id=engine.state.farms[0].id,
        symbol="BTCUSDT",
        side="BUY",
        qty=0.001,
        submitted_step=1,
        submitted_ts="2026-01-01T00:00:00Z",
    )
    decision = router.route(engine.state, intent, next_bar_open=40_000.0)
    assert decision.accepted
    assert decision.fill is not None


def test_router_rejects_non_farm_actor() -> None:
    engine = Engine(seed=7)
    router = ExecutionRouter()
    intent = OrderIntent(
        farm_id=engine.state.farms[0].id,
        symbol="BTCUSDT",
        side="BUY",
        qty=0.001,
        submitted_step=1,
        submitted_ts="2026-01-01T00:00:00Z",
        actor_type="individual",
    )
    decision = router.route(engine.state, intent, next_bar_open=40_000.0)
    assert not decision.accepted
    assert decision.reason == "non_farm_actor_forbidden"
