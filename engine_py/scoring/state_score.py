from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ScoreInputs:
    sharpe: float
    sortino: float
    calmar: float
    mdd: float
    cvar: float
    volatility: float
    turnover: float
    nav_growth: float
    food_growth: float
    venture_fraction: float


def composite_score(inputs: ScoreInputs, venture_downweight: float = 0.5) -> float:
    quality = (
        0.22 * inputs.sharpe
        + 0.18 * inputs.sortino
        + 0.15 * inputs.calmar
        + 0.15 * inputs.nav_growth
        + 0.10 * inputs.food_growth
    )
    penalties = (
        0.08 * inputs.mdd
        + 0.05 * inputs.cvar
        + 0.04 * inputs.volatility
        + 0.03 * inputs.turnover
    )
    venture_penalty = inputs.venture_fraction * venture_downweight
    return quality - penalties - venture_penalty
