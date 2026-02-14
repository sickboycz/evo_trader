from engine_py.replay import run_deterministic_replay


def test_replay_is_deterministic() -> None:
    a = run_deterministic_replay(seed=11, ticks=24)
    b = run_deterministic_replay(seed=11, ticks=24)
    assert a == b
