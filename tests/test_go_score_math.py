from engine_py.scoring.state_score import GoScoreInputs, compute_go_score


def test_go_score_math_deterministic_and_bounded() -> None:
    inputs = GoScoreInputs(
        calmar=1.0,
        sharpe=1.5,
        volatility=0.2,
        max_drawdown=0.1,
        turnover=5.0,
        robustness_penalty=0.2,
    )
    safe_ranges = {
        "calmar": [0.0, 2.0],
        "sharpe": [0.0, 2.0],
        "volatility": [0.0, 0.5],
        "max_drawdown": [0.0, 0.5],
        "turnover": [0.0, 10.0],
        "robustness_penalty": [0.0, 1.0],
    }

    score1, components1 = compute_go_score(inputs, safe_ranges=safe_ranges)
    score2, components2 = compute_go_score(inputs, safe_ranges=safe_ranges)

    assert score1 == score2
    assert components1 == components2
    assert score1 == 64.5
    assert 0.0 <= score1 <= 100.0
    assert set(components1.keys()) == {
        "calmar",
        "sharpe",
        "stability_low_vol",
        "low_mdd",
        "low_turnover",
        "robustness",
    }
