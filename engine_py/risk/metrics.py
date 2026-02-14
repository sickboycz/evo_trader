from __future__ import annotations

import math


def _mean(values: list[float]) -> float:
    if not values:
        return 0.0
    return sum(values) / len(values)


def _std(values: list[float]) -> float:
    if len(values) < 2:
        return 0.0
    m = _mean(values)
    variance = sum((x - m) ** 2 for x in values) / (len(values) - 1)
    return math.sqrt(max(variance, 0.0))


def sharpe(returns: list[float], annualization: float = 252.0) -> float:
    sigma = _std(returns)
    if sigma == 0:
        return 0.0
    return (_mean(returns) / sigma) * math.sqrt(annualization)


def sortino(returns: list[float], annualization: float = 252.0) -> float:
    downside = [r for r in returns if r < 0]
    sigma_down = _std(downside)
    if sigma_down == 0:
        return 0.0
    return (_mean(returns) / sigma_down) * math.sqrt(annualization)


def max_drawdown(curve: list[float]) -> float:
    if not curve:
        return 0.0
    peak = curve[0]
    worst = 0.0
    for value in curve:
        peak = max(peak, value)
        dd = (value - peak) / peak if peak else 0.0
        worst = min(worst, dd)
    return abs(worst)


def calmar(returns: list[float], curve: list[float], annualization: float = 252.0) -> float:
    dd = max_drawdown(curve)
    if dd == 0:
        return 0.0
    annual_return = _mean(returns) * annualization
    return annual_return / dd


def volatility(returns: list[float], annualization: float = 252.0) -> float:
    return _std(returns) * math.sqrt(annualization)


def cvar(returns: list[float], alpha: float = 0.95) -> float:
    if not returns:
        return 0.0
    ordered = sorted(returns)
    tail_count = max(1, int((1.0 - alpha) * len(ordered)))
    tail = ordered[:tail_count]
    return abs(_mean(tail))


def turnover(notional_traded: list[float], nav_curve: list[float]) -> float:
    if not notional_traded or not nav_curve:
        return 0.0
    avg_nav = _mean(nav_curve)
    if avg_nav == 0:
        return 0.0
    return sum(abs(n) for n in notional_traded) / avg_nav


def farm_turnover_per_day(turnover_notional_total: float, days: int) -> float:
    return float(turnover_notional_total) / max(1, int(days))


def trades_per_day(trades_today: int) -> int:
    return max(0, int(trades_today))
