from engine_py.drift.metrics import compute_drift_report


def test_drift_report_is_deterministic_for_same_inputs() -> None:
    ref = {
        "BTCUSDT": [0.001 * ((i % 7) - 3) for i in range(60)],
        "ETHUSDT": [0.0014 * ((i % 5) - 2) for i in range(60)],
    }
    cur = {
        "BTCUSDT": [0.0008 * ((i % 6) - 2) for i in range(60)],
        "ETHUSDT": [0.0011 * ((i % 4) - 1) for i in range(60)],
    }

    a = compute_drift_report(ref, cur)
    b = compute_drift_report(ref, cur)

    assert a == b
    assert 0.0 <= float(a["drift_score"]) <= 1.0
    assert a["drift_state"] in {"GREEN", "YELLOW", "RED"}
