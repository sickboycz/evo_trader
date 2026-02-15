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
    staleness_avg = _safe_float(report.get("avg_staleness_s", report.get("staleness_avg_s", 0.0)))
    staleness_p95 = _safe_float(report.get("staleness_p95_s", 0.0))
    gaps_avg = _safe_float(report.get("gaps_5m_avg", report.get("core_gaps_max", 0.0)))
    gaps_p95 = _safe_float(report.get("gaps_5m_p95", report.get("core_gaps_max", 0.0)))
    healthy_pct = _safe_float(report.get("healthy_pct", report.get("percent_healthy", 0.0)))
    degraded_pct = _safe_float(report.get("degraded_pct", report.get("percent_degraded", 0.0)))
    stale_pct = _safe_float(report.get("stale_pct", report.get("percent_stale", 0.0)))
    down_pct = _safe_float(report.get("down_pct", report.get("percent_down", 0.0)))
    reconnects_per_hour = reconnects / (duration_s / 3600.0)
    return {
        "file": file_path,
        "duration_s": duration_s,
        "reconnects_max": reconnects,
        "reconnects_per_hour": reconnects_per_hour,
        "avg_staleness_s": staleness_avg,
        "staleness_p95_s": staleness_p95,
        "gaps_5m_avg": gaps_avg,
        "gaps_5m_p95": gaps_p95,
        "healthy_pct": healthy_pct,
        "degraded_pct": degraded_pct,
        "stale_pct": stale_pct,
        "down_pct": down_pct,
    }


def _append_regression_event(out_dir: Path, payload: dict[str, Any]) -> None:
    events_path = out_dir / "control_plane_events.ndjson"
    state = ControlPlaneState(artifact_dir=Path("outputs/smoke_replay"), ops_state_path=out_dir / "state.json")
    state.runtime_event_log = events_path
    state._append_runtime_event("WS_SLO_REGRESSION", payload)  # noqa: SLF001


def _load_baseline_7d(out_dir: Path) -> dict[str, Any]:
    path = out_dir / "ws_baselines" / "baseline_7d.json"
    payload = _load_json(path, default={})
    return payload if isinstance(payload, dict) else {}


def _gate_regressions(
    *,
    latest: dict[str, Any],
    recent: list[dict[str, Any]],
    regression_delta: float,
    baseline_7d: dict[str, Any],
    threshold_staleness: float,
    threshold_gaps_avg: float,
    threshold_reconnects_hour: float,
) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []

    if float(latest["staleness_p95_s"]) > threshold_staleness:
        findings.append(
            {
                "metric": "staleness_p95_s",
                "reason": "threshold_exceeded",
                "baseline_value": threshold_staleness,
                "last_value": float(latest["staleness_p95_s"]),
                "delta": float(latest["staleness_p95_s"]) - threshold_staleness,
            }
        )
    if float(latest["gaps_5m_avg"]) > threshold_gaps_avg:
        findings.append(
            {
                "metric": "gaps_5m_avg",
                "reason": "threshold_exceeded",
                "baseline_value": threshold_gaps_avg,
                "last_value": float(latest["gaps_5m_avg"]),
                "delta": float(latest["gaps_5m_avg"]) - threshold_gaps_avg,
            }
        )
    if float(latest["reconnects_per_hour"]) > threshold_reconnects_hour:
        findings.append(
            {
                "metric": "reconnects_per_hour",
                "reason": "threshold_exceeded",
                "baseline_value": threshold_reconnects_hour,
                "last_value": float(latest["reconnects_per_hour"]),
                "delta": float(latest["reconnects_per_hour"]) - threshold_reconnects_hour,
            }
        )

    baseline_stats = baseline_7d.get("stats", {}) if isinstance(baseline_7d, dict) else {}
    if isinstance(baseline_stats, dict):
        for metric, baseline_metric in [
            ("staleness_p95_s", "staleness_p95"),
            ("gaps_5m_p95", "gaps_5m_p95"),
            ("reconnects_per_hour", "reconnects_per_hour_p95"),
        ]:
            base = _safe_float(baseline_stats.get(baseline_metric))
            if base <= 0:
                continue
            last = _safe_float(latest.get(metric))
            limit = base * (1.0 + regression_delta)
            if last > limit:
                findings.append(
                    {
                        "metric": metric,
                        "reason": "baseline_regression",
                        "baseline_value": base,
                        "last_value": last,
                        "delta": last - base,
                    }
                )

    if len(recent) >= 2:
        trailing = recent[:-1]
        trail_staleness = mean([_safe_float(row.get("staleness_p95_s")) for row in trailing])
        trail_gaps = mean([_safe_float(row.get("gaps_5m_avg")) for row in trailing])
        if trail_staleness > 0 and _safe_float(latest.get("staleness_p95_s")) > trail_staleness * (1.0 + regression_delta):
            findings.append(
                {
                    "metric": "staleness_p95_s",
                    "reason": "trend_regression",
                    "baseline_value": trail_staleness,
                    "last_value": _safe_float(latest.get("staleness_p95_s")),
                    "delta": _safe_float(latest.get("staleness_p95_s")) - trail_staleness,
                }
            )
        if trail_gaps > 0 and _safe_float(latest.get("gaps_5m_avg")) > trail_gaps * (1.0 + regression_delta):
            findings.append(
                {
                    "metric": "gaps_5m_avg",
                    "reason": "trend_regression",
                    "baseline_value": trail_gaps,
                    "last_value": _safe_float(latest.get("gaps_5m_avg")),
                    "delta": _safe_float(latest.get("gaps_5m_avg")) - trail_gaps,
                }
            )

    # Deduplicate deterministic by metric+reason.
    dedup: dict[tuple[str, str], dict[str, Any]] = {}
    for finding in findings:
        dedup[(str(finding["metric"]), str(finding["reason"]))] = finding
    return [dedup[key] for key in sorted(dedup.keys())]


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate ws soak trend dashboard and optional regression gate")
    parser.add_argument("--out-dir", default="outputs/ops")
    parser.add_argument("--gate", action="store_true")
    parser.add_argument("--window", type=int, default=10, help="history window for trend summary")
    parser.add_argument("--slo-staleness-p95-max", type=float, default=15.0)
    parser.add_argument("--slo-gaps-avg-max", type=float, default=3.0)
    parser.add_argument("--slo-reconnects-hour-max", type=float, default=20.0)
    parser.add_argument("--regression-delta", type=float, default=0.25)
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
    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "runs_analyzed": len(recent),
        "latest": latest,
        "avg_staleness_s": mean([float(row["avg_staleness_s"]) for row in recent]),
        "p95_staleness_s": mean([float(row["staleness_p95_s"]) for row in recent]),
        "gaps_5m_avg": mean([float(row["gaps_5m_avg"]) for row in recent]),
        "gaps_5m_p95": mean([float(row["gaps_5m_p95"]) for row in recent]),
        "reconnects_per_hour_avg": mean([float(row["reconnects_per_hour"]) for row in recent]),
        "pct_time_healthy": mean([float(row["healthy_pct"]) for row in recent]),
        "pct_time_degraded": mean([float(row["degraded_pct"]) for row in recent]),
        "pct_time_stale": mean([float(row["stale_pct"]) for row in recent]),
        "pct_time_down": mean([float(row["down_pct"]) for row in recent]),
        "thresholds": {
            "staleness_p95_max": float(args.slo_staleness_p95_max),
            "gaps_5m_avg_max": float(args.slo_gaps_avg_max),
            "reconnects_per_hour_max": float(args.slo_reconnects_hour_max),
            "regression_delta": float(args.regression_delta),
        },
    }

    baseline_7d = _load_baseline_7d(out_dir)
    findings = _gate_regressions(
        latest=latest,
        recent=recent,
        regression_delta=float(args.regression_delta),
        baseline_7d=baseline_7d,
        threshold_staleness=float(args.slo_staleness_p95_max),
        threshold_gaps_avg=float(args.slo_gaps_avg_max),
        threshold_reconnects_hour=float(args.slo_reconnects_hour_max),
    )
    summary["baseline_7d"] = baseline_7d if baseline_7d else None
    summary["regressions"] = findings
    summary["gate_passed"] = len(findings) == 0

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
        f"- Avg staleness (s): {summary['avg_staleness_s']:.2f}",
        f"- p95 staleness (s): {summary['p95_staleness_s']:.2f}",
        f"- Avg/p95 gaps_5m: {summary['gaps_5m_avg']:.2f} / {summary['gaps_5m_p95']:.2f}",
        f"- Reconnects/hour avg: {summary['reconnects_per_hour_avg']:.2f}",
        f"- HEALTHY/DEGRADED/STALE/DOWN (%): {summary['pct_time_healthy']:.2f} / {summary['pct_time_degraded']:.2f} / {summary['pct_time_stale']:.2f} / {summary['pct_time_down']:.2f}",
    ]
    if findings:
        lines.append("- Regression detected:")
        for finding in findings:
            lines.append(
                f"  - {finding['metric']}: {finding['reason']} baseline={finding['baseline_value']:.4f} "
                f"last={finding['last_value']:.4f} delta={finding['delta']:.4f}"
            )
    else:
        lines.append("- Regression detected: none")
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")

    with out_csv.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        for row in rows:
            writer.writerow(row)

    if findings:
        for finding in findings:
            _append_regression_event(
                out_dir,
                {
                    "metric": finding["metric"],
                    "baseline_value": finding["baseline_value"],
                    "last_value": finding["last_value"],
                    "delta": finding["delta"],
                    "reason": finding["reason"],
                },
            )

    if args.gate and findings:
        print("ws_soak_gate_fail regressions=" + ",".join([str(f["metric"]) + ":" + str(f["reason"]) for f in findings]))
        return 2

    print(f"ws_soak_trend_ok runs={len(rows)} gate_passed={summary['gate_passed']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
