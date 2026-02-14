from engine_py.core.simcore import Engine


def test_btc_only_universe_keeps_single_symbol() -> None:
    engine = Engine(seed=301, market_data_gate_enabled=False, universe_mode="btc_only")
    engine.tick_sim()
    assert engine.state.active_symbols == ["BTCUSDT"]


def test_btc_eth_universe_enables_eth_after_unlock() -> None:
    engine = Engine(
        seed=302,
        market_data_gate_enabled=False,
        universe_mode="btc_eth",
        initial_population=200,
    )
    engine.tick_sim()
    assert "BTCUSDT" in engine.state.active_symbols
    assert "ETHUSDT" in engine.state.active_symbols


def test_curated_universe_rejects_non_allowlisted_base() -> None:
    try:
        Engine(
            seed=303,
            market_data_gate_enabled=False,
            universe_mode="curated_list",
            curated_symbols=["DOGEUSDT", "BTCUSDT"],
        )
        raised = False
    except ValueError:
        raised = True
    assert raised is True
