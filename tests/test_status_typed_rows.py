from __future__ import annotations

import json
import re
from pathlib import Path

from engine_py.control_plane import ControlPlaneState


JSON_LIKE = re.compile(r"\{\s*\"[^\"]+\"\s*:")


def _write_event(path: Path, payload: dict) -> None:
    event = {
        "type": "tick.close",
        "ts": "2026-01-01T00:01:00Z",
        "step": 1,
        "payload": payload,
    }
    path.write_text(json.dumps(event, sort_keys=True) + "\n", encoding="utf-8")


def test_status_typed_rows_are_stable_objects(tmp_path: Path) -> None:
    artifact_dir = tmp_path / "artifact"
    artifact_dir.mkdir(parents=True, exist_ok=True)
    events_path = artifact_dir / "events.ndjson"
    _write_event(
        events_path,
        {
            "farm_budgets_remaining": {"CORE_BTC": 2, "ADAPTIVE": 4},
            "farm_trades_today": {"CORE_BTC": 1, "ADAPTIVE": 2},
            "farm_turnover_per_day": {"CORE_BTC": 1.1, "ADAPTIVE": 0.5},
            "drift_symbol_states": {"BTCUSDT": "GREEN", "ETHUSDT": "YELLOW"},
        },
    )

    state = ControlPlaneState(artifact_dir=artifact_dir, binance_status_url="")
    payload = state.status_payload()

    for key in ["farm_budget_rows", "drift_symbol_states_list", "symbol_feed_states"]:
        assert key in payload
        assert isinstance(payload[key], list)
        for row in payload[key]:
            assert isinstance(row, dict)
            for value in row.values():
                if isinstance(value, str):
                    assert not JSON_LIKE.search(value)
