from __future__ import annotations

import json
from pathlib import Path

from engine_py.core.simcore import Engine


def test_orchestrator_metadata_written_to_run_meta(tmp_path: Path, monkeypatch) -> None:
    metadata_path = tmp_path / "orchestrator_metadata.json"
    metadata = {
        "market_cache_hash": "mkt-hash-123",
        "replay_segment_hash": "replay-hash-456",
        "dataset_hash": "fallback-hash-789",
        "symbol_signature": "BTCUSDT,ETHUSDT",
        "bar_alignment_policy": "close_time_1m",
        "gap_policy": "no_skip_hold",
        "calibration_id": "cal-v23",
    }
    metadata_path.write_text(json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    monkeypatch.setenv("ORCHESTRATOR_METADATA_PATH", str(metadata_path))

    artifact_dir = tmp_path / "run"
    engine = Engine(
        seed=2026,
        mode="paper",
        market_data_gate_enabled=False,
        artifact_dir=artifact_dir,
        universe_mode="btc_eth",
    )
    engine.run_steps(2)

    run_meta_path = artifact_dir / "run_meta.json"
    assert run_meta_path.exists()
    run_meta = json.loads(run_meta_path.read_text(encoding="utf-8"))
    assert run_meta["market_cache_hash"] == "mkt-hash-123"
    assert run_meta["replay_segment_hash"] == "replay-hash-456"
    assert run_meta["dataset_hash"] == "mkt-hash-123"
    assert run_meta["symbol_signature"] == "BTCUSDT,ETHUSDT"
    assert run_meta["bar_alignment_policy"] == "close_time_1m"
    assert run_meta["gap_policy"] == "no_skip_hold"
