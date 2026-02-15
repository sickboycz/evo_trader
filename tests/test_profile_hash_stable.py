from __future__ import annotations

from engine_py.drift.reference_profiles import build_reference_profile, profile_hash


def test_profile_hash_stable_for_same_inputs() -> None:
    returns = {
        "BTCUSDT": [0.001 * ((idx % 5) - 2) for idx in range(120)],
        "ETHUSDT": [0.0012 * ((idx % 5) - 2) for idx in range(120)],
    }
    profile_one = build_reference_profile(
        mode_id="btc_eth",
        dataset_hash="dataset-x",
        calibration_id="cal-abc",
        reference_window={"start_iso": "2026-01-01T00:00:00Z", "end_iso": "2026-01-02T00:00:00Z"},
        returns_by_symbol=returns,
    )
    profile_two = build_reference_profile(
        mode_id="btc_eth",
        dataset_hash="dataset-x",
        calibration_id="cal-abc",
        reference_window={"start_iso": "2026-01-01T00:00:00Z", "end_iso": "2026-01-02T00:00:00Z"},
        returns_by_symbol=returns,
    )
    assert profile_one["profile_hash"] == profile_two["profile_hash"]
    assert profile_hash(profile_one) == profile_one["profile_hash"]
