import json
from pathlib import Path

from engine_py.export.smoke_artifacts import export_smoke_artifacts
from engine_py.export.validate import validate_artifact_dir, validate_snapshot
from engine_py.replay import write_snapshot


def test_validate_snapshot_passes(tmp_path: Path) -> None:
    output = tmp_path / "snapshot.json"
    write_snapshot(output, seed=5, ticks=8)
    validate_snapshot(output)


def test_validate_snapshot_fails_on_tamper(tmp_path: Path) -> None:
    output = tmp_path / "snapshot.json"
    write_snapshot(output, seed=5, ticks=8)
    data = json.loads(output.read_text(encoding="utf-8"))
    data["sim_nav"] += 1
    output.write_text(json.dumps(data), encoding="utf-8")

    try:
        validate_snapshot(output)
    except ValueError as exc:
        assert "checksum mismatch" in str(exc)
    else:
        raise AssertionError("Expected checksum mismatch")


def test_validate_artifact_dir_passes(tmp_path: Path) -> None:
    artifact_dir = tmp_path / "artifacts"
    export_smoke_artifacts(artifact_dir, seed=9, ticks=6)
    validate_artifact_dir(artifact_dir)


def test_validate_artifact_dir_detects_manifest_count_mismatch(tmp_path: Path) -> None:
    artifact_dir = tmp_path / "artifacts"
    export_smoke_artifacts(artifact_dir, seed=9, ticks=6)

    manifest_path = artifact_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["counts"]["events"] += 1
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    try:
        validate_artifact_dir(artifact_dir)
    except ValueError as exc:
        assert "count mismatch: events" in str(exc)
    else:
        raise AssertionError("Expected manifest mismatch")
