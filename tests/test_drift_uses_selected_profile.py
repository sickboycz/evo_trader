from __future__ import annotations

from engine_py.core.simcore import Engine
from engine_py.drift.reference_profiles import build_reference_profile, upsert_reference_profile


def test_drift_uses_selected_profile(tmp_path, monkeypatch) -> None:
    root = tmp_path / "reference_profiles"
    profile = build_reference_profile(
        mode_id="btc_only",
        dataset_hash="dataset-y",
        calibration_id="cal-1",
        reference_window={"start_iso": "2026-01-01T00:00:00Z", "end_iso": "2026-01-02T00:00:00Z"},
        returns_by_symbol={
            "BTCUSDT": [0.001 * ((idx % 5) - 2) for idx in range(200)],
        },
    )
    upsert_reference_profile(root, profile)
    monkeypatch.setenv("DRIFT_REFERENCE_PROFILE_ROOT", str(root))

    engine = Engine(seed=42, mode="paper", market_data_gate_enabled=False, universe_mode="btc_only")
    engine._drift_current_returns = {
        "BTCUSDT": [0.0008 * ((idx % 5) - 2) for idx in range(120)],
    }
    engine._update_drift_state()

    assert engine.state.drift_reference_profile_id == profile["profile_id"]
    assert engine.state.drift_reference_profile_hash == profile["profile_hash"]
    assert engine._latest_drift_report.get("reference_profile_id") == profile["profile_id"]
