from __future__ import annotations

import argparse
import hashlib
import json
from dataclasses import dataclass
from itertools import product
from pathlib import Path


@dataclass(frozen=True)
class SweepPoint:
    fee_bps: float
    slippage_bps: float
    latency_sec: float
    max_daily_loss_pct: float


def _simulate_score(seed: int, point: SweepPoint) -> float:
    base = 1.0 + (seed % 11) * 0.01
    penalty = 0.04 * point.fee_bps + 0.02 * point.slippage_bps + 0.01 * point.latency_sec
    risk_penalty = (0.03 / max(point.max_daily_loss_pct, 0.001))
    return round(base - penalty - risk_penalty, 6)


def run_sweep(out_path: Path, seeds: list[int]) -> dict:
    points = [
        SweepPoint(*values)
        for values in product(
            [0.5, 1.0],
            [1.0, 2.0],
            [0.0, 0.5],
            [0.01, 0.02],
        )
    ]

    rows: list[dict] = []
    for point in points:
        scores = [_simulate_score(seed, point) for seed in seeds]
        ordered = sorted(scores)
        median = ordered[len(ordered) // 2]
        worst_q = ordered[max(0, int(len(ordered) * 0.1) - 1)]
        rows.append(
            {
                "params": {
                    "fee_bps": point.fee_bps,
                    "slippage_bps": point.slippage_bps,
                    "latency_sec": point.latency_sec,
                    "max_daily_loss_pct": point.max_daily_loss_pct,
                },
                "scores": scores,
                "median": median,
                "worst_quantile": worst_q,
            }
        )

    rows.sort(key=lambda row: (row["median"], row["worst_quantile"]), reverse=True)
    recommended = rows[0]
    payload = {
        "schema_version": "1.0.0",
        "seed_set": seeds,
        "results": rows,
        "recommended_defaults": recommended["params"],
    }
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()
    payload["summary_hash"] = digest

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description="Run deterministic calibration sweep.")
    parser.add_argument("--out", default="outputs/calibration/calibration_summary.json")
    parser.add_argument("--seeds", default="7,11,13,17,19")
    args = parser.parse_args()

    seeds = [int(seed.strip()) for seed in args.seeds.split(",") if seed.strip()]
    payload = run_sweep(Path(args.out), seeds=seeds)
    print(f"calibration_summary_written={args.out} hash={payload['summary_hash']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
