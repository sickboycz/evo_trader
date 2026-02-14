from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from engine_py.policy.policy_engine import PolicyConfig, PolicyVector, apply_delta_constraints


@dataclass(frozen=True)
class CouncilSuggestConfig:
    mdd_breach: float = 0.10
    turnover_high: float = 8.0
    fee_drag_high: float = 0.0030
    slippage_drag_high: float = 0.0030
    food_security_low: float = 1.0
    degraded_incidents_high: int = 2


@dataclass(frozen=True)
class CouncilPolicySuggestion:
    suggested_policy: PolicyVector
    reasons: list[str]
    summary: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "suggested_policy": self.suggested_policy.to_dict(),
            "reasons": list(self.reasons),
            "summary": self.summary,
        }


def suggest_policy_adjustment(
    prev_policy: PolicyVector,
    yesterday_metrics: dict[str, Any],
    policy_config: PolicyConfig | None = None,
    suggest_config: CouncilSuggestConfig | None = None,
) -> CouncilPolicySuggestion:
    cfg = policy_config or PolicyConfig()
    scfg = suggest_config or CouncilSuggestConfig()
    reasons: list[str] = []

    mdd = float(yesterday_metrics.get("max_drawdown", 0.0))
    turnover = float(yesterday_metrics.get("turnover_trades_per_day", 0.0))
    fee_drag = float(yesterday_metrics.get("fee_drag", 0.0))
    slippage_drag = float(yesterday_metrics.get("slippage_drag", 0.0))
    food_security = float(yesterday_metrics.get("food_security_index", 1.0))
    degraded_count = int(yesterday_metrics.get("data_degraded_count", 0))

    risk_up = False
    venture_down = False

    if mdd >= scfg.mdd_breach:
        risk_up = True
        venture_down = True
        reasons.append("DD_BREACH")

    if turnover >= scfg.turnover_high:
        risk_up = True
        reasons.append("TURNOVER_HIGH")

    if fee_drag >= scfg.fee_drag_high:
        risk_up = True
        reasons.append("FEE_DRAG_HIGH")

    if slippage_drag >= scfg.slippage_drag_high:
        risk_up = True
        reasons.append("SLIPPAGE_DRAG_HIGH")

    if degraded_count >= scfg.degraded_incidents_high:
        risk_up = True
        reasons.append("DATA_DEGRADED")

    risk_target = min(4, prev_policy.risk_aversion + (1 if risk_up else 0))

    venture_grid = list(cfg.venture_cap_grid)
    venture_index = min(range(len(venture_grid)), key=lambda i: abs(venture_grid[i] - prev_policy.venture_cap))
    if venture_down:
        venture_index = max(0, venture_index - 1)
    venture_target = venture_grid[venture_index]

    budget_research = prev_policy.budget_research
    budget_scouting = prev_policy.budget_scouting
    budget_enforcement = prev_policy.budget_enforcement
    budget_automation = prev_policy.budget_automation
    if food_security < scfg.food_security_low:
        reasons.append("FOOD_SECURITY_LOW")
        shift = min(0.05, budget_research)
        budget_research -= shift
        if budget_enforcement <= budget_automation:
            budget_enforcement += shift
        else:
            budget_automation += shift

    proposal = PolicyVector(
        tax_rate=prev_policy.tax_rate,
        budget_research=round(budget_research, 6),
        budget_scouting=round(budget_scouting, 6),
        budget_enforcement=round(budget_enforcement, 6),
        budget_automation=round(budget_automation, 6),
        risk_aversion=int(risk_target),
        venture_cap=float(venture_target),
        admission_strictness=prev_policy.admission_strictness,
        split_tolerance=prev_policy.split_tolerance,
    )
    bounded = apply_delta_constraints(prev_policy, proposal, cfg)
    if not reasons:
        reasons = ["DEFAULT_POLICY"]

    summary = (
        "Council suggests "
        f"risk_aversion {prev_policy.risk_aversion}->{bounded.risk_aversion}, "
        f"venture_cap {prev_policy.venture_cap:.2%}->{bounded.venture_cap:.2%}, "
        f"budgets R/S/E/A "
        f"{prev_policy.budget_research:.0%}/{prev_policy.budget_scouting:.0%}/{prev_policy.budget_enforcement:.0%}/{prev_policy.budget_automation:.0%}"
        " -> "
        f"{bounded.budget_research:.0%}/{bounded.budget_scouting:.0%}/{bounded.budget_enforcement:.0%}/{bounded.budget_automation:.0%}"
    )
    return CouncilPolicySuggestion(suggested_policy=bounded, reasons=reasons, summary=summary)
