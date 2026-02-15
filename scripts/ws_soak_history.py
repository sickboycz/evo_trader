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


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _utc_stamp(now: datetime) -> str:
    return now.strftime("%Y%m%d_%H%M%S")


def _safe_float(value: Any) -> float:
    if isinstance(value, (int, float)):
        return float(value)
    return 0.0


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = int(round((len(ordered) - 1) * max(0.0, min(1.0, pct))))
    idx = max(0, min(len(ordered) - 1, idx))
    return float(ordered[idx])


def _derive_metrics(report: dict[str, Any]) -> dict[str, float]:
    duration_s = max(1.0, _safe_float(report.get("duration_s", 1.0)))
    reconnects = _safe_float(report.get("reconnects_max", 0.0))
    reconnects_per_hour = reconnects / (duration_s / 3600.0)
    return {
        "duration_s": duration_s,
        "staleness_avg_s": _safe_float(report.get("avg_staleness_s", report.get("staleness_avg_s", 0.0))),
        "staleness_p95_s": _safe_float(report.get("staleness_p95_s", 0.0)),
        "gaps_5m_avg": _safe_float(report.get("gaps_5m_avg", report.get("core_gaps_max", 0.0))),
        "gaps_5m_p95": _safe_float(report.get("gaps_5m_p95", report.get("core_gaps_max", 0.0))),
        "reconnects_per_hour": reconnects_per_hour,
        "healthy_pct": _safe_float(report.get("healthy_pct", report.get("percent_healthy", 0.0))),
        "degraded_pct": _safe_float(report.get("degraded_pct", report.get("percent_degraded", 0.0))),
        "stale_pct": _safe_float(report.get("stale_pct", report.get("percent_stale", 0.0))),
    }


def _window_stats(entries: list[dict[str, Any]]) -> dict[str, Any]:
    if not entries:
        return {
            "run_count": 0,
            "staleness_p50": 0.0,
            "staleness_p95": 0.0,
            "gaps_5m_p50": 0.0,
            "gaps_5m_p95": 0.0,
            "reconnects_per_hour_p50": 0.0,
            "reconnects_per_hour_p95": 0.0,
            "pct_time_healthy": 0.0,
            "pct_time_degraded": 0.0,
            "pct_time_stale": 0.0,
        }

    staleness = [float(entry.get("staleness_p95_s", 0.0)) for entry in entries]
    gaps = [float(entry.get("gaps_5m_p95", 0.0)) for entry in entries]
    reconnects = [float(entry.get("reconnects_per_hour", 0.0)) for entry in entries]
    healthy = [float(entry.get("healthy_pct", 0.0)) for entry in entries]
    degraded = [float(entry.get("degraded_pct", 0.0)) for entry in entries]
    stale = [float(entry.get("stale_pct", 0.0)) for entry in entries]
    return {
        "run_count": len(entries),
        "staleness_p50": _percentile(staleness, 0.50),
        "staleness_p95": _percentile(staleness, 0.95),
        "gaps_5m_p50": _percentile(gaps, 0.50),
        "gaps_5m_p95": _percentile(gaps, 0.95),
        "reconnects_per_hour_p50": _percentile(reconnects, 0.50),
        "reconnects_per_hour_p95": _percentile(reconnects, 0.95),
        "pct_time_healthy": sum(healthy) / len(healthy),
        "pct_time_degraded": sum(degraded) / len(degraded),
        "pct_time_stale": sum(stale) / len(stale),
    }


def _parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except Exception:
        return None


def _within_days(entries: list[dict[str, Any]], days: int, now: datetime) -> list[dict[str, Any]]:
    cutoff = now - timedelta(days=days)
    filtered: list[dict[str, Any]] = []
    for entry in entries:
        ts = _parse_iso(str(entry.get("ts_utc", "")))
        if ts is None:
            continue
        if ts >= cutoff:
            filtered.append(entry)
    return filtered


def main() -> int:
    parser = argparse.ArgumentParser(description="Archive ws soak report and maintain rolling window stats")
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

    now = _utc_now()
    stamp = _utc_stamp(now)
    entry_file = history_dir / f"ws_soak_{stamp}.json"
    entry_file.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    index_payload = _load_json(index_path, default={"schema_version": "2.0.0", "entries": []})
    if not isinstance(index_payload, dict):
        index_payload = {"schema_version": "2.0.0", "entries": []}
    entries = index_payload.get("entries")
    if not isinstance(entries, list):
        entries = []

    derived = _derive_metrics(report)
    entries.append(
        {
            "ts_utc": now.isoformat().replace("+00:00", "Z"),
            "file": str(entry_file),
            "duration_s": int(derived["duration_s"]),
            "staleness_avg_s": derived["staleness_avg_s"],
            "staleness_p95_s": derived["staleness_p95_s"],
            "gaps_5m_avg": derived["gaps_5m_avg"],
            "gaps_5m_p95": derived["gaps_5m_p95"],
            "reconnects_per_hour": derived["reconnects_per_hour"],
            "healthy_pct": derived["healthy_pct"],
            "degraded_pct": derived["degraded_pct"],
            "stale_pct": derived["stale_pct"],
        }
    )

    last_7d = _within_days(entries, days=7, now=now)
    last_30d = _within_days(entries, days=30, now=now)
    index_payload["entries"] = entries
    index_payload["last_7d"] = [entry["file"] for entry in last_7d]
    index_payload["last_30d"] = [entry["file"] for entry in last_30d]
    index_payload["window_stats"] = {
        "7d": _window_stats(last_7d),
        "30d": _window_stats(last_30d),
    }
    index_path.write_text(json.dumps(index_payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"ws_soak_history_ok entries={len(entries)} latest={entry_file.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
