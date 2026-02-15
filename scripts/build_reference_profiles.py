from __future__ import annotations

import argparse
from pathlib import Path

from engine_py.calibration.exec_calibrate import run_exec_calibration_multi


def main() -> int:
    parser = argparse.ArgumentParser(description="Build deterministic drift reference profiles")
    parser.add_argument("--out-dir", default="outputs/calibration")
    parser.add_argument("--seeds", default="7,11,13")
    parser.add_argument("--steps", type=int, default=180)
    args = parser.parse_args()

    seeds = [int(piece.strip()) for piece in args.seeds.split(",") if piece.strip()]
    out_dir = Path(args.out_dir)
    payload = run_exec_calibration_multi(
        out_summary_path=out_dir / "calibration_summary_multi.json",
        out_defaults_path=out_dir / "recommended_defaults_multi.json",
        out_recommended_drift_path=out_dir / "recommended_drift_thresholds.json",
        out_safe_universes_path=out_dir / "safe_universes.json",
        seeds=seeds,
        steps=args.steps,
    )
    profiles = payload.get("reference_profiles_by_mode", {})
    print(f"build_reference_profiles_ok out_dir={out_dir} profiles={len(profiles)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
