from engine_py.core.simcore import Engine


def test_venture_quarantine_triggers_and_releases(monkeypatch) -> None:
    monkeypatch.setenv("VENTURE_MAX_DD", "1.0")
    monkeypatch.setenv("VENTURE_QUARANTINE_GENS", "1")

    engine = Engine(
        seed=61,
        market_data_gate_enabled=False,
        venture_vol_cap=0.0,
    )

    engine.tick_sim()
    assert engine.state.venture_quarantine_active is True
    assert engine.state.venture_quarantine_generations_remaining == 1
    quarantine_events = [evt for evt in engine.state.events if evt.get("type") == "VENTURE_QUARANTINED"]
    assert len(quarantine_events) == 1
    venture = next(farm for farm in engine.state.farms if farm.farm_type == "VENTURE")
    assert venture.quarantined is True
    assert venture.weight_target <= 0.02

    engine.tick_generation()
    assert engine.state.venture_quarantine_active is False
    unquarantine_events = [evt for evt in engine.state.events if evt.get("type") == "VENTURE_UNQUARANTINED"]
    assert len(unquarantine_events) == 1
