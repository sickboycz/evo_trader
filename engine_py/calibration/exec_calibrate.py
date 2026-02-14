from __future__ import annotations

import argparse
import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path

from engine_py.core.simcore import Engine
from engine_py.execution.fill_models import ExecutionConfig
from engine_py.risk.metrics import calmar, max_drawdown, sharpe, sortino, turnover, volatility


@dataclass(frozen=True)
class ExecCalibPoint:
    maker_fee_bps: float
    taker_fee_bps: float
    slippage_k: float
    slippage_max: float
    min_hold_steps: int
    hysteresis: float


def _returns_from_curve(curve: list[float]) -> list[float]:
    if len(curve) < 2:
        return []
    out: list[float] = []
    for prev, curr in zip(curve[:-1], curve[1:]):
        if prev == 0:
            out.append(0.0)
        else:
            out.append((curr - prev) / prev)
    return out


def _death_waves(curve: list[float], threshold: float = 0.08) -> int:
    if not curve:
        return 0
    peak = curve[0]
    count = 0
    in_wave = False
    for value in curve:
        peak = max(peak, value)
        dd = (peak - value) / peak if peak else 0.0
        if dd >= threshold and not in_wave:
            count += 1
            in_wave = True
        elif dd < threshold * 0.5:
            in_wave = False
    return count


def _run_point(seed: int, steps: int, point: ExecCalibPoint) -> dict:
    engine = Engine(
        seed=seed,
        mode="paper",
        market_data_gate_enabled=False,
        execution_config=ExecutionConfig(
            maker_fee_bps=point.maker_fee_bps,
            taker_fee_bps=point.taker_fee_bps,
            slippage_k=point.slippage_k,
            slippage_max=point.slippage_max,
            latency_steps=1,
            limit_ttl_steps=3,
            limit_offset_bps=5.0,
            exec_mode_default="market",
        ),
        strategy_hysteresis=point.hysteresis,
        strategy_min_hold_steps=point.min_hold_steps,
    )
    engine.run_steps(steps)

    nav_curve = [100_000.0]
    notional: list[float] = []
    for event in engine.state.events:
        if event.get("type") == "tick.close":
            payload = event.get("payload", {})
            nav_curve.append(float(payload.get("sim_nav", nav_curve[-1])))
        if event.get("type") == "FARM_FILL":
            payload = event.get("payload", {})
            notional.append(float(payload.get("notional", 0.0)))

    returns = _returns_from_curve(nav_curve)
    nav_end = nav_curve[-1] if nav_curve else 100_000.0
    gm = (nav_end / 100_000.0) - 1.0
    vol = volatility(returns)
    dd = max_drawdown(nav_curve)
    turn = turnover(notional, nav_curve)
    fee_drag = engine.state.total_fees_paid / max(nav_end, 1.0)
    slippage_drag = engine.state.total_slippage_paid / max(nav_end, 1.0)
    stability = gm - vol - dd - turn

    return {
        "seed": seed,
        "steps": steps,
        "nav_end": round(nav_end, 6),
        "sharpe": round(sharpe(returns), 6),
        "sortino": round(sortino(returns), 6),
        "calmar": round(calmar(returns, nav_curve), 6),
        "max_dd": round(dd, 6),
        "turnover": round(turn, 6),
        "fee_drag": round(fee_drag, 8),
        "slippage_drag": round(slippage_drag, 8),
        "death_waves": _death_waves(nav_curve),
        "stability_score": round(stability, 6),
    }


def _median(values: list[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    mid = len(ordered) // 2
    if len(ordered) % 2 == 1:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2.0


def run_exec_calibration(
    out_path: Path,
    seeds: list[int],
    steps: int = 180,
    points: list[ExecCalibPoint] | None = None,
) -> dict:
    sweep_points = points or [
        ExecCalibPoint(2.0, 8.0, 0.08, 0.0015, 1, 0.0002),
        ExecCalibPoint(2.0, 10.0, 0.12, 0.0025, 2, 0.0003),
        ExecCalibPoint(3.0, 12.0, 0.18, 0.0035, 3, 0.00045),
    ]

    rows: list[dict] = []
    for point in sweep_points:
        runs = [_run_point(seed, steps, point) for seed in seeds]
        rows.append(
            {
                "params": asdict(point),
                "runs": runs,
                "summary": {
                    "stability_median": round(_median([r["stability_score"] for r in runs]), 6),
                    "death_waves_median": round(_median([float(r["death_waves"]) for r in runs]), 6),
                    "sharpe_median": round(_median([r["sharpe"] for r in runs]), 6),
                    "sortino_median": round(_median([r["sortino"] for r in runs]), 6),
                    "calmar_median": round(_median([r["calmar"] for r in runs]), 6),
                    "max_dd_median": round(_median([r["max_dd"] for r in runs]), 6),
                    "turnover_median": round(_median([r["turnover"] for r in runs]), 6),
                    "fee_drag_median": round(_median([r["fee_drag"] for r in runs]), 8),
                    "slippage_drag_median": round(_median([r["slippage_drag"] for r in runs]), 8),
                },
            }
        )

    rows.sort(
        key=lambda row: (
            row["summary"]["stability_median"],
            -row["summary"]["death_waves_median"],
        ),
        reverse=True,
    )

    best = rows[0]
    payload = {
        "schema_version": "1.0.0",
        "type": "execution_realism_calibration",
        "seeds": seeds,
        "steps": steps,
        "results": rows,
        "recommended_defaults": best["params"],
        "safe_ranges": {
            "taker_fee_bps": [min(r["params"]["taker_fee_bps"] for r in rows), max(r["params"]["taker_fee_bps"] for r in rows)],
            "maker_fee_bps": [min(r["params"]["maker_fee_bps"] for r in rows), max(r["params"]["maker_fee_bps"] for r in rows)],
            "slippage_k": [min(r["params"]["slippage_k"] for r in rows), max(r["params"]["slippage_k"] for r in rows)],
            "slippage_max": [min(r["params"]["slippage_max"] for r in rows), max(r["params"]["slippage_max"] for r in rows)],
            "min_hold_steps": [min(r["params"]["min_hold_steps"] for r in rows), max(r["params"]["min_hold_steps"] for r in rows)],
            "hysteresis": [min(r["params"]["hysteresis"] for r in rows), max(r["params"]["hysteresis"] for r in rows)],
        },
    }

    digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()
    payload["summary_hash"] = digest

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description="Run execution realism calibration sweep")
    parser.add_argument("--out", default="outputs/calibration/exec_calibration_summary.json")
    parser.add_argument("--seeds", default="7,11,13")
    parser.add_argument("--steps", type=int, default=180)
    args = parser.parse_args()

    seeds = [int(seed.strip()) for seed in args.seeds.split(",") if seed.strip()]
    payload = run_exec_calibration(Path(args.out), seeds=seeds, steps=args.steps)
    print(f"exec_calibration_summary_written={args.out} hash={payload['summary_hash']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
