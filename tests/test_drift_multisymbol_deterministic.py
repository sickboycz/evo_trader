from engine_py.drift.metrics import compute_drift_report


def test_multisymbol_drift_report_deterministic() -> None:
    reference = {
        "BTCUSDT": [0.0012 * ((i % 9) - 4) for i in range(80)],
        "ETHUSDT": [0.0015 * ((i % 7) - 3) for i in range(80)],
        "SOLUSDT": [0.0019 * ((i % 5) - 2) for i in range(80)],
    }
    current = {
        "BTCUSDT": [0.0010 * ((i % 8) - 3) for i in range(80)],
        "ETHUSDT": [0.0014 * ((i % 6) - 2) for i in range(80)],
        "SOLUSDT": [0.0017 * ((i % 4) - 1) for i in range(80)],
    }

    a = compute_drift_report(reference, current)
    b = compute_drift_report(reference, current)

    assert a == b
    assert a["drift_state"] in {"GREEN", "YELLOW", "RED"}
    assert 0.0 <= float(a["drift_score"]) <= 1.0
    assert "symbol_metrics" in a
    assert set(a["symbol_metrics"].keys()) == {"BTCUSDT", "ETHUSDT", "SOLUSDT"}
