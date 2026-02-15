from __future__ import annotations

import json
import re
from pathlib import Path


JSON_LIKE = re.compile(r"\{\s*\"[^\"]+\"\s*:")


def _load_fixture(path: Path) -> dict:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"fixture_not_object: {path}")
    return payload


def main() -> int:
    fixture_root = Path("unity_client/Assets/Fixtures/status_samples")
    script_root = Path("unity_client/Assets/Scripts")
    resource_fixtures = [
        Path("unity_client/Assets/Resources/status_samples/status_healthy.json"),
        Path("unity_client/Assets/Resources/status_samples/status_degraded.json"),
        Path("unity_client/Assets/Resources/status_samples/status_stale_frozen.json"),
        Path("unity_client/Assets/Resources/status_samples/status_drift_symbol_disabled.json"),
        Path("unity_client/Assets/Resources/status_samples/status_sidecar_restart.json"),
    ]
    required_assets = [
        Path("unity_client/Assets/Scenes/StatusDashboard.unity"),
        Path("unity_client/Assets/Tests/EditMode/PrefabReferenceValidationTests.cs"),
        Path("unity_client/Assets/Tests/PlayMode/StatusDashboardPlayModeTests.cs"),
        Path("unity_client/Assets/Prefabs/StatusPanels/DriftPanel.prefab"),
        Path("unity_client/Assets/Prefabs/StatusPanels/FarmsPanel.prefab"),
        Path("unity_client/Assets/Prefabs/StatusPanels/SettlementsPanel.prefab"),
        Path("unity_client/Assets/Prefabs/StatusPanels/PolicyPanel.prefab"),
        Path("unity_client/Assets/Prefabs/StatusPanels/CalibrationPanel.prefab"),
        Path("unity_client/Assets/Prefabs/StatusPanels/StatusHud.prefab"),
    ]
    if not fixture_root.exists():
        raise SystemExit("missing_fixture_dir")
    for asset in required_assets:
        if not asset.exists():
            raise SystemExit(f"missing_status_dashboard_asset:{asset}")
    for fixture in resource_fixtures:
        if not fixture.exists():
            raise SystemExit(f"missing_status_resource_fixture:{fixture}")

    fixture_files = sorted(fixture_root.glob("*.json"))
    if not fixture_files:
        raise SystemExit("missing_status_fixtures")

    for fixture in fixture_files:
        payload = _load_fixture(fixture)
        if "feed_quality_state" not in payload:
            raise SystemExit(f"fixture_missing_feed_quality_state:{fixture}")
        if "market_data_ready" not in payload:
            raise SystemExit(f"fixture_missing_market_data_ready:{fixture}")
        drift_ok = "drift_state" in payload or (
            isinstance(payload.get("drift"), dict) and "drift_state" in payload.get("drift", {})
        )
        if not drift_ok:
            raise SystemExit(f"fixture_missing_drift_state:{fixture}")
        if "binance" in payload and not isinstance(payload.get("binance"), dict):
            raise SystemExit(f"fixture_invalid_binance:{fixture}")
        if "farm_budget_rows" in payload and not isinstance(payload.get("farm_budget_rows"), list):
            raise SystemExit(f"fixture_invalid_farm_budget_rows:{fixture}")

    failures: list[str] = []
    for path in sorted(script_root.rglob("*.cs")):
        text = path.read_text(encoding="utf-8")
        if "Presenter" in str(path) or "Binder" in path.name:
            if JSON_LIKE.search(text):
                failures.append(f"json_like_ui_string:{path}")
    for prefab in sorted(Path("unity_client/Assets/Prefabs/StatusPanels").glob("*.prefab")):
        text = prefab.read_text(encoding="utf-8")
        if "StatusPrefabMarker" not in text or "v2.4" not in text:
            failures.append(f"missing_v24_marker:{prefab}")

    if failures:
        for failure in failures:
            print(f"ERROR: {failure}")
        return 1

    print(f"unity_status_smoke_ok fixtures={len(fixture_files)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
