from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _utc_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")


def main() -> int:
    parser = argparse.ArgumentParser(description="Archive ws soak report into historical index")
    parser.add_argument("--report", default="outputs/ops/ws_soak_report.json")
    parser.add_argument("--out-dir", default="outputs/ops")
    args = parser.parse_args()

    report_path = Path(args.report)
    if not report_path.exists():
        print(f"ws_soak_history_skipped missing={report_path}")
        return 0

    report = _load_json(report_path, default=None)
    if not isinstance(report, dict):
        print(f"ws_soak_history_invalid_report path={report_path}")
        return 1

    out_dir = Path(args.out_dir)
    history_dir = out_dir / "ws_soak_history"
    history_dir.mkdir(parents=True, exist_ok=True)
    index_path = out_dir / "ws_soak_index.json"

    stamp = _utc_stamp()
    entry_file = history_dir / f"ws_soak_{stamp}.json"
    entry_file.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    index_payload = _load_json(index_path, default={"schema_version": "1.0.0", "entries": []})
    if not isinstance(index_payload, dict):
        index_payload = {"schema_version": "1.0.0", "entries": []}
    entries = index_payload.get("entries")
    if not isinstance(entries, list):
        entries = []
    entries.append(
        {
            "ts_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            "file": str(entry_file),
            "duration_s": int(report.get("duration_s", 0) or 0),
            "reconnects_max": int(report.get("reconnects_max", 0) or 0),
            "core_gaps_max": int(report.get("core_gaps_max", 0) or 0),
        }
    )
    index_payload["entries"] = entries
    index_path.write_text(json.dumps(index_payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"ws_soak_history_ok entries={len(entries)} latest={entry_file.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
