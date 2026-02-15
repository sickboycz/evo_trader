from __future__ import annotations

import argparse
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


def _load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except Exception:
        return None


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = int(round((len(ordered) - 1) * max(0.0, min(1.0, pct))))
    idx = max(0, min(len(ordered) - 1, idx))
    return float(ordered[idx])


def _safe_float(value: Any) -> float:
    if isinstance(value, (int, float)):
        return float(value)
    return 0.0


def _window_entries(entries: list[dict[str, Any]], days: int, now: datetime) -> list[dict[str, Any]]:
    cutoff = now - timedelta(days=days)
    return [entry for entry in entries if (_parse_iso(str(entry.get("ts_utc", ""))) or now - timedelta(days=3650)) >= cutoff]


def _stats(entries: list[dict[str, Any]]) -> dict[str, float]:
    staleness_p95 = [_safe_float(entry.get("staleness_p95_s", 0.0)) for entry in entries]
    gaps_p95 = [_safe_float(entry.get("gaps_5m_p95", 0.0)) for entry in entries]
    reconnects = [_safe_float(entry.get("reconnects_per_hour", 0.0)) for entry in entries]
    return {
        "run_count": float(len(entries)),
        "staleness_p95": _percentile(staleness_p95, 0.95),
        "gaps_5m_p95": _percentile(gaps_p95, 0.95),
        "reconnects_per_hour_p95": _percentile(reconnects, 0.95),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Build ws soak baseline profile")
    parser.add_argument("--out-dir", default="outputs/ops")
    parser.add_argument("--window", default="7d", choices=["7d", "30d"])
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    index_path = out_dir / "ws_soak_index.json"
    index_payload = _load_json(index_path, default={})
    entries = index_payload.get("entries", []) if isinstance(index_payload, dict) else []
    if not isinstance(entries, list) or not entries:
        print("ws_soak_baseline_skipped no_history")
        return 0

    now = datetime.now(timezone.utc)
    days = 7 if args.window == "7d" else 30
    selected = _window_entries([entry for entry in entries if isinstance(entry, dict)], days=days, now=now)
    baseline = {
        "schema_version": "1.0.0",
        "window": args.window,
        "generated_at": now.isoformat().replace("+00:00", "Z"),
        "stats": _stats(selected),
        "files": [str(entry.get("file", "")) for entry in selected],
    }

    baseline_dir = out_dir / "ws_baselines"
    baseline_dir.mkdir(parents=True, exist_ok=True)
    out_path = baseline_dir / f"baseline_{args.window}.json"
    out_path.write_text(json.dumps(baseline, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"ws_soak_baseline_ok window={args.window} runs={len(selected)} path={out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
