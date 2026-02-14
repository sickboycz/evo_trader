from engine_py.core.simcore import Engine


def test_engine_snapshot_determinism_same_seed() -> None:
    a = Engine(seed=42)
    b = Engine(seed=42)
    a.run_steps(20)
    b.run_steps(20)

    assert a.snapshot_hash() == b.snapshot_hash()
    assert a.state.events == b.state.events


def test_engine_snapshot_differs_with_seed() -> None:
    a = Engine(seed=42)
    b = Engine(seed=43)
    a.run_steps(20)
    b.run_steps(20)

    assert a.snapshot_hash() != b.snapshot_hash()
