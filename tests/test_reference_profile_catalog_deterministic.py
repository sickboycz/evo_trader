from __future__ import annotations

from pathlib import Path

from engine_py.drift.reference_profiles import (
    build_reference_profile,
    load_reference_catalog,
    select_reference_profile_entry,
    upsert_reference_profile,
)


def _sample_returns(scale: float) -> dict[str, list[float]]:
    base = [((idx % 7) - 3) * scale for idx in range(80)]
    return {
        "BTCUSDT": list(base),
        "ETHUSDT": [value * 1.2 for value in base],
    }


def test_reference_profile_catalog_is_deterministic(tmp_path: Path) -> None:
    root = tmp_path / "drift" / "reference_profiles"

    profile_a = build_reference_profile(
        mode_id="btc_eth",
        dataset_hash="hash-a",
        calibration_id="cal-1",
        reference_window={"start_iso": "2026-01-01T00:00:00Z", "end_iso": "2026-01-02T00:00:00Z"},
        returns_by_symbol=_sample_returns(0.0009),
    )
    profile_b = build_reference_profile(
        mode_id="btc_eth",
        dataset_hash="hash-b",
        calibration_id="cal-2",
        reference_window={"start_iso": "2026-01-03T00:00:00Z", "end_iso": "2026-01-04T00:00:00Z"},
        returns_by_symbol=_sample_returns(0.0011),
    )

    _ = upsert_reference_profile(root, profile_a)
    _ = upsert_reference_profile(root, profile_b)
    catalog_one = load_reference_catalog(root / "index.json")
    catalog_two = load_reference_catalog(root / "index.json")
    assert catalog_one == catalog_two

    selected = select_reference_profile_entry(
        catalog_one["profiles"],
        mode_id="btc_eth",
        symbols=["BTCUSDT", "ETHUSDT"],
        dataset_hash="hash-b",
    )
    assert selected is not None
    assert selected["dataset_hash"] == "hash-b"
