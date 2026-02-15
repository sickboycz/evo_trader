from __future__ import annotations

import json
import re
from pathlib import Path

from jsonschema import Draft202012Validator

from engine_py.control_plane import ControlPlaneState


JSON_LIKE = re.compile(r"\{\s*\"[^\"]+\"\s*:")


def test_status_contract_shapes(tmp_path: Path) -> None:
    schema = json.loads(Path("protocol/schemas/status.schema.json").read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema)
    state = ControlPlaneState(artifact_dir=tmp_path / "artifact", binance_status_url="")
    payload = state.status_payload()
    validator.validate(payload)

    for key in ("farm_budget_rows", "drift_symbol_states_list", "symbol_feed_states"):
        assert isinstance(payload.get(key), list)
        for row in payload.get(key, []):
            assert isinstance(row, dict)
            for value in row.values():
                if isinstance(value, str):
                    assert not JSON_LIKE.search(value)
