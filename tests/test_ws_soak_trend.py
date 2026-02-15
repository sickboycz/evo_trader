from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


def _write_report(path: Path, *, duration_s: int, reconnects: int, gaps: int, p95: float) -> None:
    payload = {
        "duration_s": duration_s,
        "reconnects_max": reconnects,
        "core_gaps_max": gaps,
        "gaps_5m_avg": float(gaps),
        "gaps_5m_p95": float(gaps),
        "avg_staleness_s": p95 / 2.0,
        "staleness_p95_s": p95,
        "healthy_pct": 96.0,
        "degraded_pct": 3.0,
        "stale_pct": 1.0,
        "down_pct": 0.0,
        "symbol_disabled_stale_events": 1,
        "engine_frozen_samples": 0,
    }
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def test_ws_soak_history_and_trend_generation(tmp_path: Path) -> None:
    out_dir = tmp_path / "ops"
    out_dir.mkdir(parents=True, exist_ok=True)
    report = out_dir / "ws_soak_report.json"

    _write_report(report, duration_s=900, reconnects=3, gaps=1, p95=4.0)
    history_proc = subprocess.run(
        [sys.executable, "scripts/ws_soak_history.py", "--report", str(report), "--out-dir", str(out_dir)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert history_proc.returncode == 0, history_proc.stdout + history_proc.stderr

    trend_proc = subprocess.run(
        [sys.executable, "scripts/ws_soak_trend.py", "--out-dir", str(out_dir)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert trend_proc.returncode == 0, trend_proc.stdout + trend_proc.stderr
    assert (out_dir / "ws_soak_trend.json").exists()
    assert (out_dir / "ws_soak_trend.md").exists()
    assert (out_dir / "ws_soak_trend.csv").exists()
    index_payload = json.loads((out_dir / "ws_soak_index.json").read_text(encoding="utf-8"))
    assert "window_stats" in index_payload
    assert "7d" in index_payload["window_stats"]
    assert "30d" in index_payload["window_stats"]

    baseline_proc = subprocess.run(
        [sys.executable, "scripts/ws_soak_baseline.py", "--out-dir", str(out_dir), "--window", "7d"],
        check=False,
        capture_output=True,
        text=True,
    )
    assert baseline_proc.returncode == 0, baseline_proc.stdout + baseline_proc.stderr
    assert (out_dir / "ws_baselines" / "baseline_7d.json").exists()
    baseline_30d_proc = subprocess.run(
        [sys.executable, "scripts/ws_soak_baseline.py", "--out-dir", str(out_dir), "--window", "30d"],
        check=False,
        capture_output=True,
        text=True,
    )
    assert baseline_30d_proc.returncode == 0, baseline_30d_proc.stdout + baseline_30d_proc.stderr
    assert (out_dir / "ws_baselines" / "baseline_30d.json").exists()


def test_ws_soak_gate_detects_regression(tmp_path: Path) -> None:
    out_dir = tmp_path / "ops"
    out_dir.mkdir(parents=True, exist_ok=True)
    report = out_dir / "ws_soak_report.json"

    _write_report(report, duration_s=900, reconnects=2, gaps=1, p95=5.0)
    subprocess.run(
        [sys.executable, "scripts/ws_soak_history.py", "--report", str(report), "--out-dir", str(out_dir)],
        check=True,
    )
    subprocess.run(
        [sys.executable, "scripts/ws_soak_baseline.py", "--out-dir", str(out_dir), "--window", "7d"],
        check=True,
    )
    _write_report(report, duration_s=900, reconnects=30, gaps=8, p95=50.0)
    subprocess.run(
        [sys.executable, "scripts/ws_soak_history.py", "--report", str(report), "--out-dir", str(out_dir)],
        check=True,
    )

    gate_proc = subprocess.run(
        [sys.executable, "scripts/ws_soak_trend.py", "--out-dir", str(out_dir), "--gate"],
        check=False,
        capture_output=True,
        text=True,
    )
    assert gate_proc.returncode != 0
    assert "ws_soak_gate_fail" in gate_proc.stdout
    events_path = out_dir / "control_plane_events.ndjson"
    assert events_path.exists()
    lines = [line for line in events_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert lines
    latest = json.loads(lines[-1])
    assert latest.get("type") == "WS_SLO_REGRESSION"
