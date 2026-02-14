from pathlib import Path

from engine_py.core.simcore import DeterministicIdGen, Engine, EngineConfig, RNGStreams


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


def test_id_generator_is_deterministic_per_namespace() -> None:
    idgen = DeterministicIdGen(seed=99)
    assert idgen.next("farm") == "farm_99_0001"
    assert idgen.next("farm") == "farm_99_0002"
    assert idgen.next("state") == "state_99_0001"


def test_rng_streams_are_stable_and_partitioned() -> None:
    streams_a = RNGStreams(seed=7)
    streams_b = RNGStreams(seed=7)

    a_sim = [streams_a.stream("sim").random() for _ in range(3)]
    b_sim = [streams_b.stream("sim").random() for _ in range(3)]
    a_gen = [streams_a.stream("generation").random() for _ in range(3)]

    assert a_sim == b_sim
    assert a_sim != a_gen


def test_tick_intervals_and_snapshot_json_stability(tmp_path: Path) -> None:
    config = EngineConfig(generation_interval_minutes=2, council_interval_minutes=3)
    a = Engine(seed=21, config=config, rag_root=tmp_path / "rag_a")
    b = Engine(seed=21, config=config, rag_root=tmp_path / "rag_b")
    a.run_steps(6)
    b.run_steps(6)

    generation_ticks = [evt for evt in a.state.events if evt["type"] == "GENERATION_TICK"]
    council_events = [evt for evt in a.state.events if evt["type"] in {"COUNCIL_MEETING", "COUNCIL_DECISION"}]
    assert len(generation_ticks) == 3
    assert len(council_events) == 4
    assert a.state.day == 2

    assert a.serialize_snapshot_json() == b.serialize_snapshot_json()
    assert a.timestamp_for_step(6).endswith("Z")
