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
    if not fixture_root.exists():
        raise SystemExit("missing_fixture_dir")

    fixture_files = sorted(fixture_root.glob("*.json"))
    if not fixture_files:
        raise SystemExit("missing_status_fixtures")

    for fixture in fixture_files:
        payload = _load_fixture(fixture)
        for required in ["feed_quality_state", "drift_state", "binance", "policy_runtime"]:
            if required not in payload:
                raise SystemExit(f"fixture_missing_{required}:{fixture}")
        if not isinstance(payload.get("binance"), dict):
            raise SystemExit(f"fixture_invalid_binance:{fixture}")

    failures: list[str] = []
    for path in sorted(script_root.rglob("*.cs")):
        text = path.read_text(encoding="utf-8")
        if "Presenter" in str(path) or "Binder" in path.name:
            if JSON_LIKE.search(text):
                failures.append(f"json_like_ui_string:{path}")

    if failures:
        for failure in failures:
            print(f"ERROR: {failure}")
        return 1

    print(f"unity_status_smoke_ok fixtures={len(fixture_files)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
