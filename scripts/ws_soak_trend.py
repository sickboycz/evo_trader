from __future__ import annotations

import argparse
import csv
import json
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean
from typing import Any

from engine_py.control_plane import ControlPlaneState


def _load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _safe_float(value: Any) -> float:
    if isinstance(value, (int, float)):
        return float(value)
    return 0.0


def _compute_row(report: dict[str, Any], file_path: str) -> dict[str, Any]:
    duration_s = max(1.0, _safe_float(report.get("duration_s", 0.0)))
    reconnects = _safe_float(report.get("reconnects_max", 0.0))
    core_gaps_max = _safe_float(report.get("core_gaps_max", 0.0))
    staleness_avg = _safe_float(report.get("avg_staleness_s", report.get("staleness_avg_s", 0.0)))
    staleness_p95 = _safe_float(report.get("staleness_p95_s", 0.0))
    stale_incidents = _safe_float(
        report.get(
            "stale_incidents",
            _safe_float(report.get("engine_frozen_samples", 0.0)) + _safe_float(report.get("symbol_disabled_stale_events", 0.0)),
        )
    )
    healthy_pct = _safe_float(report.get("healthy_pct", report.get("percent_healthy", 0.0)))
    degraded_pct = _safe_float(report.get("degraded_pct", report.get("percent_degraded", 0.0)))
    stale_pct = _safe_float(report.get("stale_pct", report.get("percent_stale", 0.0)))
    reconnects_per_hour = reconnects / (duration_s / 3600.0)
    return {
        "file": file_path,
        "duration_s": duration_s,
        "reconnects_max": reconnects,
        "reconnects_per_hour": reconnects_per_hour,
        "core_gaps_max": core_gaps_max,
        "avg_staleness_s": staleness_avg,
        "staleness_p95_s": staleness_p95,
        "stale_incidents": stale_incidents,
        "healthy_pct": healthy_pct,
        "degraded_pct": degraded_pct,
        "stale_pct": stale_pct,
    }


def _append_regression_event(out_dir: Path, payload: dict[str, Any]) -> None:
    events_path = out_dir / "control_plane_events.ndjson"
    state = ControlPlaneState(artifact_dir=Path("outputs/smoke_replay"), ops_state_path=out_dir / "state.json")
    state.runtime_event_log = events_path
    state._append_runtime_event("WS_SLO_REGRESSION", payload)  # noqa: SLF001


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate ws soak trend dashboard and optional gate")
    parser.add_argument("--out-dir", default="outputs/ops")
    parser.add_argument("--gate", action="store_true")
    parser.add_argument("--window", type=int, default=5, help="history window for baseline comparison")
    parser.add_argument("--slo-staleness-p95-max", type=float, default=15.0)
    parser.add_argument("--slo-gaps-avg-max", type=float, default=3.0)
    parser.add_argument("--slo-reconnects-hour-max", type=float, default=20.0)
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    index_path = out_dir / "ws_soak_index.json"
    index_payload = _load_json(index_path, default={})
    entries = index_payload.get("entries", []) if isinstance(index_payload, dict) else []
    if not isinstance(entries, list) or not entries:
        print("ws_soak_trend_skipped no_history")
        return 0

    rows: list[dict[str, Any]] = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        file_path = Path(str(entry.get("file", "")))
        report = _load_json(file_path, default={})
        if not isinstance(report, dict):
            continue
        rows.append(_compute_row(report, str(file_path)))

    if not rows:
        print("ws_soak_trend_skipped no_valid_reports")
        return 0

    recent = rows[-max(1, args.window) :]
    latest = recent[-1]
    reconnect_rates = [float(row["reconnects_per_hour"]) for row in recent]
    gaps_values = [float(row["core_gaps_max"]) for row in recent]
    p95_values = [float(row["staleness_p95_s"]) for row in recent]
    stale_incidents = [float(row["stale_incidents"]) for row in recent]
    healthy_pcts = [float(row["healthy_pct"]) for row in recent]
    degraded_pcts = [float(row["degraded_pct"]) for row in recent]
    stale_pcts = [float(row["stale_pct"]) for row in recent]

    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "runs_analyzed": len(recent),
        "latest": latest,
        "reconnects_per_hour_avg": mean(reconnect_rates),
        "core_gaps_avg": mean(gaps_values),
        "staleness_p95_avg": mean(p95_values),
        "stale_incidents_avg": mean(stale_incidents),
        "healthy_pct_avg": mean(healthy_pcts),
        "degraded_pct_avg": mean(degraded_pcts),
        "stale_pct_avg": mean(stale_pcts),
        "thresholds": {
            "staleness_p95_max": float(args.slo_staleness_p95_max),
            "core_gaps_avg_max": float(args.slo_gaps_avg_max),
            "reconnects_per_hour_max": float(args.slo_reconnects_hour_max),
        },
    }

    regressions: list[str] = []
    if float(latest["staleness_p95_s"]) > float(args.slo_staleness_p95_max):
        regressions.append("staleness_p95_exceeded")
    if mean(gaps_values) > float(args.slo_gaps_avg_max):
        regressions.append("core_gaps_avg_exceeded")
    if float(latest["reconnects_per_hour"]) > float(args.slo_reconnects_hour_max):
        regressions.append("reconnect_rate_exceeded")
    if len(recent) >= 2:
        baseline = recent[:-1]
        baseline_reconnect = mean([float(row["reconnects_per_hour"]) for row in baseline])
        baseline_p95 = mean([float(row["staleness_p95_s"]) for row in baseline])
        if baseline_reconnect > 0 and float(latest["reconnects_per_hour"]) > baseline_reconnect * 1.25:
            regressions.append("reconnect_rate_regression")
        if baseline_p95 > 0 and float(latest["staleness_p95_s"]) > baseline_p95 * 1.25:
            regressions.append("staleness_regression")

    summary["regressions"] = sorted(set(regressions))
    summary["gate_passed"] = len(regressions) == 0

    out_json = out_dir / "ws_soak_trend.json"
    out_md = out_dir / "ws_soak_trend.md"
    out_csv = out_dir / "ws_soak_trend.csv"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    lines = [
        "# WS Soak Trend",
        "",
        f"- Runs analyzed: {summary['runs_analyzed']}",
        f"- Latest report: {latest['file']}",
        f"- Latest reconnects/hour: {latest['reconnects_per_hour']:.2f}",
        f"- Latest staleness p95 (s): {latest['staleness_p95_s']:.2f}",
        f"- Avg core gaps_5m: {summary['core_gaps_avg']:.2f}",
        f"- Avg HEALTHY/DEGRADED/STALE (%): {summary['healthy_pct_avg']:.2f} / {summary['degraded_pct_avg']:.2f} / {summary['stale_pct_avg']:.2f}",
    ]
    if regressions:
        lines.append(f"- Regression detected: {', '.join(sorted(set(regressions)))}")
    else:
        lines.append("- Regression detected: none")
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")

    with out_csv.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        for row in rows:
            writer.writerow(row)

    if regressions:
        _append_regression_event(
            out_dir,
            {
                "regressions": sorted(set(regressions)),
                "latest": latest,
                "thresholds": summary["thresholds"],
            },
        )

    if args.gate and regressions:
        print(f"ws_soak_gate_fail regressions={','.join(sorted(set(regressions)))}")
        return 2

    print(f"ws_soak_trend_ok runs={len(rows)} gate_passed={summary['gate_passed']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
