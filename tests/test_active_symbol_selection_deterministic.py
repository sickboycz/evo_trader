from engine_py.core.simcore import Engine


def test_active_symbol_selection_is_deterministic_with_core_priority() -> None:
    kwargs = {
        "seed": 501,
        "mode": "paper",
        "market_data_gate_enabled": False,
        "universe_mode": "curated_list",
        "curated_symbols": ("BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT"),
        "max_symbols": 3,
        "initial_population": 300,
        "eth_unlock_population": 150,
    }
    a = Engine(**kwargs)
    b = Engine(**kwargs)

    a.run_steps(120)
    b.run_steps(120)

    assert a.state.active_symbols == b.state.active_symbols
    assert a.state.active_symbols[0] == "BTCUSDT"
    assert a.state.active_symbols[1] == "ETHUSDT"
    assert len(a.state.active_symbols) == 3
