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


@dataclass(frozen=True)
class GoScoreInputs:
    calmar: float
    sharpe: float
    volatility: float
    max_drawdown: float
    turnover: float
    robustness_penalty: float


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, value))


def _normalize_linear(value: float, low: float, high: float) -> float:
    if high <= low:
        return 0.5
    return _clamp01((value - low) / (high - low))


def compute_go_score(
    inputs: GoScoreInputs,
    safe_ranges: dict[str, list[float]] | None = None,
) -> tuple[float, dict[str, float]]:
    ranges = safe_ranges or {}
    calmar_range = ranges.get("calmar", [0.0, 2.0])
    sharpe_range = ranges.get("sharpe", [0.0, 2.0])
    volatility_range = ranges.get("volatility", [0.0, 0.60])
    drawdown_range = ranges.get("max_drawdown", [0.0, 0.60])
    turnover_range = ranges.get("turnover", [0.0, 20.0])
    robustness_range = ranges.get("robustness_penalty", [0.0, 1.0])

    comp_calmar = _normalize_linear(inputs.calmar, float(calmar_range[0]), float(calmar_range[1]))
    comp_sharpe = _normalize_linear(inputs.sharpe, float(sharpe_range[0]), float(sharpe_range[1]))
    comp_low_vol = 1.0 - _normalize_linear(inputs.volatility, float(volatility_range[0]), float(volatility_range[1]))
    comp_low_mdd = 1.0 - _normalize_linear(inputs.max_drawdown, float(drawdown_range[0]), float(drawdown_range[1]))
    comp_low_turnover = 1.0 - _normalize_linear(inputs.turnover, float(turnover_range[0]), float(turnover_range[1]))
    comp_robust = 1.0 - _normalize_linear(
        inputs.robustness_penalty,
        float(robustness_range[0]),
        float(robustness_range[1]),
    )

    components = {
        "calmar": round(comp_calmar, 6),
        "sharpe": round(comp_sharpe, 6),
        "stability_low_vol": round(comp_low_vol, 6),
        "low_mdd": round(comp_low_mdd, 6),
        "low_turnover": round(comp_low_turnover, 6),
        "robustness": round(comp_robust, 6),
    }
    weighted = (
        0.25 * comp_calmar
        + 0.20 * comp_sharpe
        + 0.20 * comp_low_vol
        + 0.20 * comp_low_mdd
        + 0.10 * comp_low_turnover
        + 0.05 * comp_robust
    )
    score = round(_clamp01(weighted) * 100.0, 4)
    return score, components
