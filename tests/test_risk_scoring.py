from engine_py.risk.metrics import calmar, cvar, max_drawdown, sharpe, sortino, turnover, volatility
from engine_py.scoring.state_score import ScoreInputs, composite_score


def test_risk_metrics_basic() -> None:
    returns = [0.01, -0.02, 0.015, 0.005, -0.01]
    curve = [100, 101, 99, 100.5, 101.0]
    assert sharpe(returns) != 0
    assert sortino(returns) != 0
    assert max_drawdown(curve) > 0
    assert calmar(returns, curve) != 0
    assert volatility(returns) > 0
    assert cvar(returns, alpha=0.8) > 0
    assert turnover([10, 15, 5], curve) > 0


def test_state_score_venture_downweight() -> None:
    base = ScoreInputs(
        sharpe=1.2,
        sortino=1.1,
        calmar=0.8,
        mdd=0.2,
        cvar=0.1,
        volatility=0.3,
        turnover=0.5,
        nav_growth=0.7,
        food_growth=0.4,
        venture_fraction=0.1,
    )
    high_venture = ScoreInputs(**{**base.__dict__, "venture_fraction": 0.9})
    assert composite_score(base) > composite_score(high_venture)
