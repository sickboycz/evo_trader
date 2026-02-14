from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

SCHEMA_DIR = Path(__file__).resolve().parents[2] / "protocol" / "schemas"


def _load_schema(schema_dir: Path, name: str) -> dict:
    path = schema_dir / name
    return json.loads(path.read_text(encoding="utf-8"))


def _validate_with_schema(instance: dict, schema: dict, label: str) -> None:
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    errors = sorted(validator.iter_errors(instance), key=lambda err: list(err.path))
    if errors:
        first = errors[0]
        raise ValueError(f"{label}: {first.message}")


def _event_hash(event: dict) -> str:
    encoded = json.dumps(event, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def validate_snapshot(path: Path, schema_dir: Path = SCHEMA_DIR) -> None:
    snapshot = json.loads(path.read_text(encoding="utf-8"))
    _validate_with_schema(snapshot, _load_schema(schema_dir, "snapshot.schema.json"), "snapshot")

    unsigned = dict(snapshot)
    checksum = unsigned.pop("checksum")
    expected = hashlib.sha256(json.dumps(unsigned, sort_keys=True).encode("utf-8")).hexdigest()
    if checksum != expected:
        raise ValueError("snapshot: checksum mismatch")


def _validate_events(path: Path, event_schema: dict) -> int:
    previous_hash: str | None = None
    count = 0

    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue

        event = json.loads(line)
        _validate_with_schema(event, event_schema, f"events line {line_no}")

        hash_prev = event.get("hash_prev")
        if previous_hash is None and hash_prev is not None:
            raise ValueError("events: first event cannot include hash_prev")
        if previous_hash is not None and hash_prev != previous_hash:
            raise ValueError(f"events line {line_no}: hash_prev does not match previous event hash")

        previous_hash = _event_hash(event)
        count += 1

    if count == 0:
        raise ValueError("events: no events found")
    return count


def _validate_frames(path: Path, frame_schema: dict) -> int:
    with path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        rows = list(reader)

    if not rows:
        raise ValueError("frames: no rows found")

    for idx, raw_row in enumerate(rows, start=1):
        for key, value in raw_row.items():
            if isinstance(value, str) and ("{" in value or "[" in value):
                raise ValueError(f"frames row {idx}: JSON blob-like value detected in field '{key}'")

        typed_row = {
            "ts": raw_row["ts"],
            "step": int(raw_row["step"]),
            "family_id": raw_row["family_id"],
            "state_id": raw_row["state_id"],
            "farm_id": raw_row["farm_id"],
            "strategy_id": raw_row["strategy_id"],
            "project_id": raw_row["project_id"],
            "sim_nav": float(raw_row["sim_nav"]),
            "food_reserve": float(raw_row["food_reserve"]),
            "risk_score": float(raw_row["risk_score"]),
            "moodix_score": float(raw_row["moodix_score"]),
            "village_id": raw_row["village_id"],
            "town_id": raw_row["town_id"],
            "city_id": raw_row["city_id"],
            "state_role": raw_row["state_role"],
            "job_quant": float(raw_row["job_quant"]),
            "job_risk": float(raw_row["job_risk"]),
            "job_ops": float(raw_row["job_ops"]),
        }
        _validate_with_schema(typed_row, frame_schema, f"frames row {idx}")

    return len(rows)


def validate_artifact_dir(path: Path, schema_dir: Path = SCHEMA_DIR) -> None:
    if not path.is_dir():
        raise ValueError(f"artifact path is not a directory: {path}")

    manifest_path = path / "manifest.json"
    run_meta_path = path / "run_meta.json"
    events_path = path / "events.ndjson"
    frames_path = path / "frames.csv"
    lookups_path = path / "lookups.json"
    snapshot_path = path / "snapshot.json"

    for required in [manifest_path, run_meta_path, events_path, frames_path, lookups_path, snapshot_path]:
        if not required.exists():
            raise ValueError(f"missing artifact: {required.name}")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    _validate_with_schema(manifest, _load_schema(schema_dir, "manifest.schema.json"), "manifest")

    file_refs = {
        "run_meta_file": run_meta_path.name,
        "events_file": events_path.name,
        "frames_file": frames_path.name,
        "lookups_file": lookups_path.name,
        "snapshot_file": snapshot_path.name,
    }
    for field, expected_name in file_refs.items():
        if manifest[field] != expected_name:
            raise ValueError(f"manifest: {field} must be '{expected_name}'")

    for optional_field in ["council_minutes_file", "drift_report_file", "digest_file", "metrics_step_file", "metrics_day_file"]:
        if optional_field in manifest:
            optional_path = path / manifest[optional_field]
            if not optional_path.exists():
                raise ValueError(f"manifest: missing optional artifact file '{manifest[optional_field]}'")
    if "council_dir" in manifest:
        council_dir = path / manifest["council_dir"]
        if not council_dir.exists() or not council_dir.is_dir():
            raise ValueError(f"manifest: missing optional artifact directory '{manifest['council_dir']}'")
    if "policy_decisions_dir" in manifest:
        policy_dir = path / manifest["policy_decisions_dir"]
        if not policy_dir.exists() or not policy_dir.is_dir():
            raise ValueError(f"manifest: missing optional artifact directory '{manifest['policy_decisions_dir']}'")
        policy_schema = _load_schema(schema_dir, "policy_decision.schema.json")
        for policy_path in sorted(policy_dir.glob("policy_decision_*.json")):
            policy_payload = json.loads(policy_path.read_text(encoding="utf-8"))
            _validate_with_schema(policy_payload, policy_schema, f"policy_decision {policy_path.name}")
    if "drift_dir" in manifest:
        drift_dir = path / manifest["drift_dir"]
        if not drift_dir.exists() or not drift_dir.is_dir():
            raise ValueError(f"manifest: missing optional artifact directory '{manifest['drift_dir']}'")

    run_meta = json.loads(run_meta_path.read_text(encoding="utf-8"))
    _validate_with_schema(run_meta, _load_schema(schema_dir, "run_meta.schema.json"), "run_meta")

    lookups = json.loads(lookups_path.read_text(encoding="utf-8"))
    _validate_with_schema(lookups, _load_schema(schema_dir, "lookups.schema.json"), "lookups")

    validate_snapshot(snapshot_path, schema_dir=schema_dir)

    event_count = _validate_events(events_path, _load_schema(schema_dir, "event.schema.json"))
    frame_count = _validate_frames(frames_path, _load_schema(schema_dir, "frames_row.schema.json"))

    if manifest["counts"]["events"] != event_count:
        raise ValueError("manifest count mismatch: events")
    if manifest["counts"]["frames"] != frame_count:
        raise ValueError("manifest count mismatch: frames")


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate smoke export artifacts against JSON schemas.")
    parser.add_argument("path", help="Path to snapshot.json or artifact directory")
    args = parser.parse_args()

    path = Path(args.path)
    if path.is_dir():
        validate_artifact_dir(path)
        print(f"validation_ok={path}")
        return 0

    validate_snapshot(path)
    print(f"validation_ok={path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
