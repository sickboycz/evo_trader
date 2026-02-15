from __future__ import annotations

import csv
import json
import hashlib
import os
from pathlib import Path

from engine_py.core.simcore import Engine, EngineConfig
from engine_py.drift.metrics import export_drift_report, export_drift_reports

FRAME_FIELDS = [
    "ts",
    "step",
    "family_id",
    "state_id",
    "farm_id",
    "strategy_id",
    "project_id",
    "sim_nav",
    "food_reserve",
    "risk_score",
    "moodix_score",
    "village_id",
    "town_id",
    "city_id",
    "state_role",
    "job_quant",
    "job_risk",
    "job_ops",
]


def _write_json(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def export_smoke_artifacts(output_dir: Path, seed: int = 7, ticks: int = 32) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)

    engine = Engine(seed=seed, config=EngineConfig(council_interval_minutes=max(4, ticks // 2)), artifact_dir=output_dir)
    frames: list[dict] = []

    for step in range(1, ticks + 1):
        engine.tick_sim()
        moodix = ((seed + step) % 100) / 100.0
        strategy_id = "strat_mean_revert" if step % 2 else "strat_trend"
        project_id = "proj_riskrail" if step % 3 else "proj_rebalance"
        ts = engine.timestamp_for_step(step)
        frames.append(
            engine.state.to_frame_row(
                ts=ts,
                strategy_id=strategy_id,
                project_id=project_id,
                moodix_score=moodix,
                risk_score=step / max(1, ticks),
            )
        )

    orchestrator_path = Path(os.environ.get("ORCHESTRATOR_METADATA_PATH", "outputs/ops/orchestrator_metadata.json"))
    orchestrator: dict = {}
    if orchestrator_path.exists():
        try:
            parsed = json.loads(orchestrator_path.read_text(encoding="utf-8"))
            if isinstance(parsed, dict):
                orchestrator = parsed
        except Exception:
            orchestrator = {}
    symbol_signature = ",".join(sorted(set([engine.state.trading_symbol] + list(engine.state.active_symbols))))
    market_cache_hash = str(orchestrator.get("market_cache_hash", "") or "") or None
    replay_segment_hash = str(orchestrator.get("replay_segment_hash", "") or "") or None
    dataset_hash = str(orchestrator.get("dataset_hash", "") or "") or market_cache_hash or replay_segment_hash
    if not dataset_hash:
        dataset_hash = hashlib.sha256(f"smoke|{symbol_signature}|{ticks}|{seed}".encode("utf-8")).hexdigest()[:16]

    run_meta = {
        "run_id": engine.state.run_id,
        "mode": engine.state.mode,
        "seed": seed,
        "ticks": ticks,
        "started_at": frames[0]["ts"],
        "ended_at": frames[-1]["ts"],
        "engine_version": "0.1.0",
        "protocol_version": "1.1.0",
        "calibration_id": "calib-smoke-v2",
        "market_cache_hash": market_cache_hash,
        "replay_segment_hash": replay_segment_hash,
        "dataset_hash": dataset_hash,
        "drift_reference_dataset_hash": engine.state.drift_reference_dataset_hash,
        "symbol_signature": symbol_signature,
        "bar_alignment_policy": str(orchestrator.get("bar_alignment_policy", "close_time_aligned")),
        "gap_policy": str(orchestrator.get("gap_policy", "ws_gap_tolerance")),
        "orchestrator_metadata_path": str(orchestrator_path),
    }

    lookups = {
        "families": [{"id": fam.id, "name": fam.name} for fam in engine.state.families],
        "states": [{"id": st.id, "name": st.name, "family_id": st.family_id} for st in engine.state.states],
        "farms": [
            {"id": farm.id, "name": farm.name, "state_id": farm.state_id, "farm_type": farm.farm_type}
            for farm in engine.state.farms
        ],
        "strategies": [
            {"id": "strat_mean_revert", "name": "Mean Revert"},
            {"id": "strat_trend", "name": "Trend"},
        ],
        "projects": [
            {"id": "proj_riskrail", "name": "Risk Rail"},
            {"id": "proj_rebalance", "name": "Rebalance"},
        ],
        "settlements": [
            {
                "village_id": engine.state.settlement.village_id if engine.state.settlement else "village_unknown",
                "town_id": engine.state.settlement.town_id if engine.state.settlement else "town_unknown",
                "city_id": engine.state.settlement.city_id if engine.state.settlement else "city_unknown",
                "state_id": engine.state.states[0].id,
            }
        ],
    }

    snapshot_payload = {
        "seed": seed,
        "ticks": ticks,
        "mode": engine.state.mode,
        "sim_nav": round(engine.state.sim_nav, 2),
        "food_reserve": round(engine.state.food_reserve, 2),
    }
    checksum = hashlib.sha256(json.dumps(snapshot_payload, sort_keys=True).encode("utf-8")).hexdigest()
    snapshot_payload["checksum"] = checksum

    run_meta_path = output_dir / "run_meta.json"
    manifest_path = output_dir / "manifest.json"
    lookups_path = output_dir / "lookups.json"
    snapshot_path = output_dir / "snapshot.json"
    events_path = output_dir / "events.ndjson"
    frames_path = output_dir / "frames.csv"
    minutes_path = output_dir / "council_minutes.md"
    council_dir = output_dir / "council"
    policy_decisions_dir = output_dir / "policy_decisions"
    metrics_step_path = output_dir / "metrics_step.csv"
    metrics_day_path = output_dir / "metrics_day.csv"
    drift_path = output_dir / "drift_report.json"
    drift_dir = output_dir / "drift"
    drift_dir.mkdir(parents=True, exist_ok=True)
    digest_path = output_dir / "digest.json"

    _write_json(run_meta_path, run_meta)
    _write_json(lookups_path, lookups)
    _write_json(snapshot_path, snapshot_payload)
    _write_json(digest_path, {"source": "smoke", "summary": "No email configured", "attachments": []})

    events_lines = [json.dumps(event, sort_keys=True) for event in engine.state.events]
    events_path.write_text("\n".join(events_lines) + "\n", encoding="utf-8")

    with frames_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=FRAME_FIELDS)
        writer.writeheader()
        writer.writerows(frames)

    council_events = [evt for evt in engine.state.events if evt["type"] in {"COUNCIL_MEETING", "COUNCIL_DECISION"}]
    minutes_text = "# Council Minutes\n\n"
    if council_events:
        for evt in council_events:
            minutes_text += f"- {evt['type']} step={evt['step']}\n"
    else:
        minutes_text += "- none\n"
    minutes_path.write_text(minutes_text, encoding="utf-8")

    drift_report = export_drift_report(
        drift_path,
        jsd=0.02 + (seed % 3) * 0.01,
        psi=0.06 + (seed % 2) * 0.02,
        corr=0.05,
    )
    export_drift_reports(
        drift_dir / "drift_report_2026-01-01.json",
        drift_dir / "drift_report_2026-01-01.md",
        {
            "drift_state": str(drift_report.get("go_live_state", "green")).upper(),
            "drift_score": 0.25,
            "reason": "smoke synthetic drift sample",
            "symbols": ["BTCUSDT", "ETHUSDT"],
            "metrics": dict(drift_report.get("metrics", {})),
        },
    )

    manifest = {
        "schema_version": "1.1.0",
        "run_meta_file": run_meta_path.name,
        "events_file": events_path.name,
        "frames_file": frames_path.name,
        "lookups_file": lookups_path.name,
        "snapshot_file": snapshot_path.name,
        "council_minutes_file": minutes_path.name,
        "council_dir": council_dir.name,
        "policy_decisions_dir": policy_decisions_dir.name,
        "drift_report_file": drift_path.name,
        "drift_dir": drift_dir.name,
        "digest_file": digest_path.name,
        "metrics_step_file": metrics_step_path.name,
        "metrics_day_file": metrics_day_path.name,
        "counts": {"events": len(engine.state.events), "frames": len(frames)},
    }
    _write_json(manifest_path, manifest)

    _ = drift_report
    return output_dir
