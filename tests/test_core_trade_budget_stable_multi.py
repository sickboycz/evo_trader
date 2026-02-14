from engine_py.core.simcore import Engine, EngineConfig


def test_core_group_trade_budget_stays_bounded_in_btc_eth_mode() -> None:
    engine = Engine(
        seed=304,
        mode="paper",
        config=EngineConfig(sim_tick_minutes=60, generation_interval_minutes=12, council_interval_minutes=24),
        market_data_gate_enabled=False,
        universe_mode="btc_eth",
        initial_population=200,
        farm_flip_policy=True,
        farm_hysteresis_delta=0.0,
        farm_confirm_steps=1,
    )
    engine.run_steps(24)

    core_fills = [
        evt
        for evt in engine.state.events
        if evt.get("type") == "FARM_FILL"
        and evt.get("payload", {}).get("farm_type") in {"CORE_BTC", "CORE_ETH"}
        and str(evt.get("ts", "")).startswith("2026-01-01")
    ]

    assert len(core_fills) <= 4
