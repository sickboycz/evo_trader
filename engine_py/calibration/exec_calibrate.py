from __future__ import annotations

import argparse
import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from engine_py.core.simcore import Engine
from engine_py.drift.reference_profiles import build_reference_profile, upsert_reference_profile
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
    return _run_point_for_mode(seed=seed, steps=steps, point=point, universe_mode="btc_only", initial_population=120)


def _run_point_for_mode(
    *,
    seed: int,
    steps: int,
    point: ExecCalibPoint,
    universe_mode: str,
    initial_population: int,
    curated_symbols: tuple[str, ...] | None = None,
    max_symbols: int | None = None,
) -> dict:
    engine = Engine(
        seed=seed,
        mode="paper",
        market_data_gate_enabled=False,
        universe_mode=universe_mode,
        initial_population=initial_population,
        curated_symbols=curated_symbols,
        max_symbols=max_symbols,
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
    go_scores: list[float] = []
    drift_state_distribution: dict[str, int] = {"GREEN": 0, "YELLOW": 0, "RED": 0}
    for event in engine.state.events:
        if event.get("type") == "tick.close":
            payload = event.get("payload", {})
            nav_curve.append(float(payload.get("sim_nav", nav_curve[-1])))
            go_scores.append(float(payload.get("go_score_current", 0.0)))
            drift_state = str(payload.get("drift_state", "GREEN")).upper()
            if drift_state not in drift_state_distribution:
                drift_state_distribution[drift_state] = 0
            drift_state_distribution[drift_state] += 1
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
    incidents = {
        "data_stale": len([evt for evt in engine.state.events if evt.get("type") == "DATA_STALE"]),
        "data_degraded": len([evt for evt in engine.state.events if evt.get("type") == "DATA_DEGRADED"]),
        "feed_frozen": len([evt for evt in engine.state.events if evt.get("type") == "ENGINE_FROZEN"]),
    }
    reference_returns_by_symbol: dict[str, list[float]] = {}
    drift_series = getattr(engine, "_drift_series", {})
    if isinstance(drift_series, dict):
        for symbol, values in drift_series.items():
            if isinstance(symbol, str) and isinstance(values, list):
                reference_returns_by_symbol[symbol] = [float(value) for value in values[-240:]]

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
        "go_score_end": round(go_scores[-1], 6) if go_scores else 0.0,
        "go_score_median": round(_median(go_scores), 6) if go_scores else 0.0,
        "incident_counts": incidents,
        "drift_state_distribution": drift_state_distribution,
        "reference_returns_by_symbol": reference_returns_by_symbol,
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


def _run_mode_summary(
    *,
    mode: str,
    seeds: list[int],
    steps: int,
    points: list[ExecCalibPoint],
    universe_mode: str,
    curated_symbols: tuple[str, ...] | None = None,
    max_symbols: int | None = None,
    initial_population: int = 120,
) -> dict:
    rows: list[dict] = []
    for point in points:
        runs = [
            _run_point_for_mode(
                seed=seed,
                steps=steps,
                point=point,
                universe_mode=universe_mode,
                initial_population=initial_population,
                curated_symbols=curated_symbols,
                max_symbols=max_symbols,
            )
            for seed in seeds
        ]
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
                    "go_score_median": round(_median([r["go_score_median"] for r in runs]), 6),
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
    best_runs = best["runs"]
    drift_dist: dict[str, int] = {}
    for run in best_runs:
        per_run = run.get("drift_state_distribution", {})
        if not isinstance(per_run, dict):
            continue
        for state, value in per_run.items():
            drift_dist[state] = drift_dist.get(state, 0) + int(value)
    return {
        "mode": mode,
        "universe_mode": universe_mode,
        "curated_symbols": list(curated_symbols or ()),
        "max_symbols": max_symbols,
        "results": rows,
        "recommended_defaults": best["params"],
        "safe_ranges": {
            "turnover": [
                min(r["summary"]["turnover_median"] for r in rows),
                max(r["summary"]["turnover_median"] for r in rows),
            ],
            "max_dd": [
                min(r["summary"]["max_dd_median"] for r in rows),
                max(r["summary"]["max_dd_median"] for r in rows),
            ],
            "fee_drag": [
                min(r["summary"]["fee_drag_median"] for r in rows),
                max(r["summary"]["fee_drag_median"] for r in rows),
            ],
            "slippage_drag": [
                min(r["summary"]["slippage_drag_median"] for r in rows),
                max(r["summary"]["slippage_drag_median"] for r in rows),
            ],
        },
        "summary": best["summary"],
        "distributions": {
            "go_score": [round(float(run.get("go_score_median", 0.0)), 6) for run in best_runs],
            "turnover": [round(float(run.get("turnover", 0.0)), 6) for run in best_runs],
            "incident_rates": {
                "data_stale_per_run": round(
                    sum(float(run.get("incident_counts", {}).get("data_stale", 0.0)) for run in best_runs) / max(1, len(best_runs)),
                    6,
                ),
                "data_degraded_per_run": round(
                    sum(float(run.get("incident_counts", {}).get("data_degraded", 0.0)) for run in best_runs) / max(1, len(best_runs)),
                    6,
                ),
                "engine_frozen_per_run": round(
                    sum(float(run.get("incident_counts", {}).get("feed_frozen", 0.0)) for run in best_runs) / max(1, len(best_runs)),
                    6,
                ),
            },
            "drift_state_distribution": drift_dist,
        },
    }


def _mode_id_for_reference(mode: str) -> str:
    mapping = {
        "btc_only": "btc_only",
        "btc_eth": "btc_eth",
        "curated_list_small": "curated_small",
        "curated_list_medium": "curated_medium",
    }
    return mapping.get(mode, mode)


def _aggregate_reference_returns(best_runs: list[dict[str, Any]], top_n: int = 3) -> dict[str, list[float]]:
    ranked = sorted(
        best_runs,
        key=lambda run: (
            -float(run.get("stability_score", 0.0)),
            float(run.get("max_dd", 0.0)),
            float(run.get("turnover", 0.0)),
            int(run.get("seed", 0)),
        ),
    )
    selected = ranked[: max(1, min(top_n, len(ranked)))]
    symbols = sorted(
        {
            symbol
            for run in selected
            for symbol in (run.get("reference_returns_by_symbol", {}) or {}).keys()
            if isinstance(symbol, str)
        }
    )
    aggregated: dict[str, list[float]] = {}
    for symbol in symbols:
        per_run = [
            [float(value) for value in (run.get("reference_returns_by_symbol", {}) or {}).get(symbol, [])]
            for run in selected
        ]
        per_run = [series for series in per_run if series]
        if not per_run:
            continue
        min_len = min(len(series) for series in per_run)
        if min_len <= 0:
            continue
        merged: list[float] = []
        for idx in range(min_len):
            merged.append(_median([series[idx] for series in per_run]))
        aggregated[symbol] = [round(value, 10) for value in merged[-240:]]
    return aggregated


def run_exec_calibration_multi(
    out_summary_path: Path,
    out_defaults_path: Path,
    out_recommended_drift_path: Path | None = None,
    out_safe_universes_path: Path | None = None,
    *,
    seeds: list[int],
    steps: int = 180,
    points: list[ExecCalibPoint] | None = None,
) -> dict:
    sweep_points = points or [
        ExecCalibPoint(2.0, 8.0, 0.08, 0.0015, 1, 0.0002),
        ExecCalibPoint(2.0, 10.0, 0.12, 0.0025, 2, 0.0003),
        ExecCalibPoint(3.0, 12.0, 0.18, 0.0035, 3, 0.00045),
    ]
    mode_specs = [
        {"id": "btc_only", "universe_mode": "btc_only", "curated_symbols": None, "max_symbols": 1, "initial_population": 120},
        {"id": "btc_eth", "universe_mode": "btc_eth", "curated_symbols": None, "max_symbols": 2, "initial_population": 220},
        {
            "id": "curated_list_small",
            "universe_mode": "curated_list",
            "curated_symbols": ("BTCUSDT", "ETHUSDT", "SOLUSDT"),
            "max_symbols": 3,
            "initial_population": 260,
        },
        {
            "id": "curated_list_medium",
            "universe_mode": "curated_list",
            "curated_symbols": ("BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT"),
            "max_symbols": 5,
            "initial_population": 300,
        },
    ]
    mode_rows = [
        _run_mode_summary(
            mode=spec["id"],
            seeds=seeds,
            steps=steps,
            points=sweep_points,
            universe_mode=spec["universe_mode"],
            curated_symbols=spec["curated_symbols"],
            max_symbols=spec["max_symbols"],
            initial_population=spec["initial_population"],
        )
        for spec in mode_specs
    ]
    safe_universes = [
        row["mode"]
        for row in mode_rows
        if float(row["summary"]["stability_median"]) > -1.0
        and float(row["summary"]["max_dd_median"]) <= 0.35
        and float(row["summary"]["turnover_median"]) <= 20.0
    ]
    recommended_drift_thresholds = {
        "green_threshold": 0.35,
        "red_threshold": 0.70,
        "method": "deterministic_v2.1_default",
    }
    payload = {
        "schema_version": "1.0.0",
        "type": "execution_realism_calibration_multi",
        "seeds": list(seeds),
        "steps": int(steps),
        "modes": mode_rows,
        "safe_universes": safe_universes,
        "recommended_drift_thresholds": recommended_drift_thresholds,
    }
    pre_profile_hash = hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()
    payload["summary_hash"] = pre_profile_hash

    profiles_root = out_summary_path.parent / "drift" / "reference_profiles"
    calibration_id = f"calib-multi-{pre_profile_hash[:12]}"
    reference_window = {
        "start_iso": datetime(2026, 1, 1, tzinfo=timezone.utc).isoformat().replace("+00:00", "Z"),
        "end_iso": (datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(minutes=int(steps))).isoformat().replace("+00:00", "Z"),
    }
    profile_by_mode: dict[str, dict[str, str]] = {}
    for row in mode_rows:
        mode_name = str(row.get("mode", "unknown"))
        mode_ref = _mode_id_for_reference(mode_name)
        best_row = row.get("results", [])[0] if isinstance(row.get("results"), list) and row.get("results") else {}
        best_runs = best_row.get("runs", []) if isinstance(best_row, dict) else []
        returns_by_symbol = _aggregate_reference_returns(best_runs if isinstance(best_runs, list) else [])
        if not returns_by_symbol:
            # Fallback baseline guarantees profile presence for runtime deterministic selection.
            returns_by_symbol = {"BTCUSDT": [0.0 for _ in range(max(32, int(steps)))]}
        curated_symbols = row.get("curated_symbols", [])
        symbols_sig = ",".join(sorted([str(symbol) for symbol in curated_symbols if isinstance(symbol, str)]))
        dataset_hash = hashlib.sha256(f"{mode_ref}|{symbols_sig}|{steps}".encode("utf-8")).hexdigest()[:16]
        profile = build_reference_profile(
            mode_id=mode_ref,
            dataset_hash=dataset_hash,
            calibration_id=calibration_id,
            reference_window=reference_window,
            returns_by_symbol=returns_by_symbol,
        )
        _json_path, _md_path, _index_path, entry = upsert_reference_profile(profiles_root, profile)
        profile_by_mode[mode_name] = {
            "reference_profile_id": str(profile.get("profile_id", "")),
            "profile_hash": str(profile.get("profile_hash", "")),
            "mode_id": mode_ref,
            "dataset_hash": dataset_hash,
            "catalog_entry": str(entry.get("file_json", "")),
        }
    payload["reference_profiles_by_mode"] = profile_by_mode
    summary_hash = hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()
    payload["summary_hash"] = summary_hash

    defaults_payload = {
        "schema_version": "1.0.0",
        "type": "execution_realism_defaults_multi",
        "safe_universes": safe_universes,
        "recommended_drift_thresholds": recommended_drift_thresholds,
        "recommended_defaults_by_mode": {row["mode"]: row["recommended_defaults"] for row in mode_rows},
        "reference_profiles_by_mode": profile_by_mode,
        "summary_hash": summary_hash,
    }
    drift_payload = {
        "schema_version": "1.0.0",
        "type": "recommended_drift_thresholds",
        "recommended_drift_thresholds": recommended_drift_thresholds,
        "reference_profiles_by_mode": profile_by_mode,
        "summary_hash": summary_hash,
    }
    safe_payload = {
        "schema_version": "1.0.0",
        "type": "safe_universes",
        "safe_universes": safe_universes,
        "summary_hash": summary_hash,
    }
    out_summary_path.parent.mkdir(parents=True, exist_ok=True)
    out_summary_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    out_defaults_path.parent.mkdir(parents=True, exist_ok=True)
    out_defaults_path.write_text(json.dumps(defaults_payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if out_recommended_drift_path is not None:
        out_recommended_drift_path.parent.mkdir(parents=True, exist_ok=True)
        out_recommended_drift_path.write_text(json.dumps(drift_payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if out_safe_universes_path is not None:
        out_safe_universes_path.parent.mkdir(parents=True, exist_ok=True)
        out_safe_universes_path.write_text(json.dumps(safe_payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description="Run execution realism calibration sweep")
    parser.add_argument("--out", default="outputs/calibration/exec_calibration_summary.json")
    parser.add_argument("--seeds", default="7,11,13")
    parser.add_argument("--steps", type=int, default=180)
    args = parser.parse_args()

    seeds = [int(seed.strip()) for seed in args.seeds.split(",") if seed.strip()]
    payload = run_exec_calibration(Path(args.out), seeds=seeds, steps=args.steps)
    out_dir = Path(args.out).parent
    run_exec_calibration_multi(
        out_summary_path=out_dir / "calibration_summary_multi.json",
        out_defaults_path=out_dir / "recommended_defaults_multi.json",
        out_recommended_drift_path=out_dir / "recommended_drift_thresholds.json",
        out_safe_universes_path=out_dir / "safe_universes.json",
        seeds=seeds,
        steps=args.steps,
    )
    print(f"exec_calibration_summary_written={args.out} hash={payload['summary_hash']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
