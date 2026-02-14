from pathlib import Path

from engine_py.drift.metrics import evaluate_go_live_gate, export_drift_report, js_divergence, population_stability_index


def test_drift_metrics_and_gate() -> None:
    jsd = js_divergence([0.6, 0.4], [0.4, 0.6])
    psi = population_stability_index([0.5, 0.5], [0.9, 0.1])
    gate = evaluate_go_live_gate(jsd, psi, corr=0.3)
    assert gate["go_live_state"] == "red"
    assert gate["paper_only"] is True


def test_export_drift_report(tmp_path: Path) -> None:
    path = tmp_path / "drift_report.json"
    report = export_drift_report(path, 0.01, 0.02, 0.03)
    assert path.exists()
    assert report["go_live_state"] in {"green", "yellow", "red"}
