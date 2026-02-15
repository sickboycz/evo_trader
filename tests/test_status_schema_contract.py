from __future__ import annotations

import json
from pathlib import Path

from jsonschema import Draft202012Validator

from engine_py.control_plane import ControlPlaneState


def test_status_payload_validates_against_schema(tmp_path: Path) -> None:
    schema = json.loads(Path("protocol/schemas/status.schema.json").read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema)
    state = ControlPlaneState(artifact_dir=tmp_path / "artifacts", binance_status_url="")
    payload = state.status_payload()
    validator.validate(payload)
