from pathlib import Path

from engine_py.calibration.exec_calibrate import run_exec_calibration


def test_exec_calibration_repeatability(tmp_path: Path) -> None:
    p1 = run_exec_calibration(tmp_path / "a.json", seeds=[7, 11, 13], steps=120)
    p2 = run_exec_calibration(tmp_path / "b.json", seeds=[7, 11, 13], steps=120)
    assert p1["summary_hash"] == p2["summary_hash"]
    assert p1["recommended_defaults"] == p2["recommended_defaults"]
