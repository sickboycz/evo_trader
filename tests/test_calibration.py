from pathlib import Path

from engine_py.calibration.run_sweep import run_sweep


def test_calibration_repeatability(tmp_path: Path) -> None:
    p1 = run_sweep(tmp_path / "a.json", seeds=[7, 11, 13])
    p2 = run_sweep(tmp_path / "b.json", seeds=[7, 11, 13])
    assert p1["summary_hash"] == p2["summary_hash"]
