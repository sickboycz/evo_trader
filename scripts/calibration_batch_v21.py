from __future__ import annotations

import argparse
from pathlib import Path

from engine_py.calibration.exec_calibrate import run_exec_calibration_multi


def main() -> int:
    parser = argparse.ArgumentParser(description="Run v2.1 calibration batch for curated universes")
    parser.add_argument("--out-dir", default="outputs/calibration")
    parser.add_argument("--seeds", default="7,11,13,17,19,23,29,31,37,41")
    parser.add_argument("--steps", type=int, default=180)
    args = parser.parse_args()

    seeds = [int(piece.strip()) for piece in args.seeds.split(",") if piece.strip()]
    out_dir = Path(args.out_dir)
    run_exec_calibration_multi(
        out_summary_path=out_dir / "calibration_summary_multi.json",
        out_defaults_path=out_dir / "recommended_defaults_multi.json",
        out_recommended_drift_path=out_dir / "recommended_drift_thresholds.json",
        out_safe_universes_path=out_dir / "safe_universes.json",
        seeds=seeds,
        steps=args.steps,
    )
    print(f"calibration_batch_v21_ok out_dir={out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
