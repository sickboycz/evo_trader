from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from itertools import product
from typing import Any


@dataclass(frozen=True)
class PolicyVector:
    tax_rate: float
    budget_research: float
    budget_scouting: float
    budget_enforcement: float
    budget_automation: float
    risk_aversion: int
    venture_cap: float
    admission_strictness: float
    split_tolerance: float

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        for key in (
            "tax_rate",
            "budget_research",
            "budget_scouting",
            "budget_enforcement",
            "budget_automation",
            "venture_cap",
            "admission_strictness",
            "split_tolerance",
        ):
            payload[key] = round(float(payload[key]), 6)
        payload["risk_aversion"] = int(payload["risk_aversion"])
        return payload

    def budget_sum(self) -> float:
        return (
            float(self.budget_research)
            + float(self.budget_scouting)
            + float(self.budget_enforcement)
            + float(self.budget_automation)
        )


@dataclass(frozen=True)
class PolicyConfig:
    tax_rate_grid: tuple[float, ...] = (0.02, 0.05, 0.08, 0.12)
    venture_cap_grid: tuple[float, ...] = (0.02, 0.05, 0.08)
    admission_strictness_grid: tuple[float, ...] = (0.30, 0.45, 0.60, 0.75)
    split_tolerance_grid: tuple[float, ...] = (0.0, 0.25, 0.50, 0.75, 1.0)
    budget_step: float = 0.05
    tax_step: int = 1
    budgets_l1: float = 0.10
    risk_step: int = 1
    venture_step: int = 1
    admission_step: int = 1
    split_step: int = 1
    lambda_sigma: float = 0.6
    mu_mdd: float = 1.2
    nu_turnover: float = 0.20
    eta_project_delta: float = 0.20
    kappa_roi: float = 0.15
    inertia_lambda: float = 0.35

    @staticmethod
    def default_policy() -> PolicyVector:
        return PolicyVector(
            tax_rate=0.12,
            budget_research=0.40,
            budget_scouting=0.20,
            budget_enforcement=0.20,
            budget_automation=0.20,
            risk_aversion=2,
            venture_cap=0.05,
            admission_strictness=0.60,
            split_tolerance=0.50,
        )


@dataclass(frozen=True)
class DerivedFarmLimits:
    core_cap: float
    adaptive_cap: float
    venture_cap: float
    core_trades: int
    hysteresis: float

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["core_trades"] = int(payload["core_trades"])
        for key in ("core_cap", "adaptive_cap", "venture_cap", "hysteresis"):
            payload[key] = round(float(payload[key]), 6)
        return payload


DERIVED_FARM_LIMITS_TABLE: dict[int, DerivedFarmLimits] = {
    0: DerivedFarmLimits(core_cap=1.00, adaptive_cap=1.00, venture_cap=1.00, core_trades=6, hysteresis=0.15),
    1: DerivedFarmLimits(core_cap=0.85, adaptive_cap=0.80, venture_cap=0.70, core_trades=5, hysteresis=0.20),
    2: DerivedFarmLimits(core_cap=0.70, adaptive_cap=0.65, venture_cap=0.50, core_trades=4, hysteresis=0.25),
    3: DerivedFarmLimits(core_cap=0.55, adaptive_cap=0.50, venture_cap=0.35, core_trades=3, hysteresis=0.30),
    4: DerivedFarmLimits(core_cap=0.40, adaptive_cap=0.35, venture_cap=0.25, core_trades=2, hysteresis=0.35),
}

ALLOWED_REASON_CODES: set[str] = {
    "DEFAULT_POLICY",
    "DD_BREACH",
    "TURNOVER_HIGH",
    "FEE_DRAG_HIGH",
    "SLIPPAGE_DRAG_HIGH",
    "VENTURE_QUARANTINED",
    "FOOD_SECURITY_LOW",
    "DATA_DEGRADED",
    "DATA_STALE",
    "DRIFT_YELLOW",
    "DRIFT_RED",
    "POPULATION_DECLINE",
    "ADMISSION_PRESSURE",
    "ADMIN_DRAG_HIGH",
}


def derived_farm_limits_for_risk(risk_aversion: int) -> DerivedFarmLimits:
    rho = max(0, min(4, int(risk_aversion)))
    return DERIVED_FARM_LIMITS_TABLE[rho]


def suggested_trade_budgets_from_core(core_trades_per_day: int) -> tuple[int, int]:
    core = max(0, int(core_trades_per_day))
    adaptive = min(core + 2, 8)
    venture = min(core + 6, 10)
    return adaptive, venture


def policy_l1_distance(a: PolicyVector, b: PolicyVector) -> float:
    return (
        abs(a.tax_rate - b.tax_rate)
        + abs(a.budget_research - b.budget_research)
        + abs(a.budget_scouting - b.budget_scouting)
        + abs(a.budget_enforcement - b.budget_enforcement)
        + abs(a.budget_automation - b.budget_automation)
        + abs(a.risk_aversion - b.risk_aversion)
        + abs(a.venture_cap - b.venture_cap)
        + abs(a.admission_strictness - b.admission_strictness)
        + abs(a.split_tolerance - b.split_tolerance)
    )


def policy_reasons_to_english(reason_codes: list[str]) -> list[str]:
    mapping = {
        "DEFAULT_POLICY": "Policy remains on bounded default posture.",
        "DD_BREACH": "Drawdown pressure favors tighter risk.",
        "TURNOVER_HIGH": "Turnover above target favors fewer trades.",
        "FEE_DRAG_HIGH": "Execution drag favors reducing trade churn.",
        "SLIPPAGE_DRAG_HIGH": "Slippage drag favors reducing market impact.",
        "VENTURE_QUARANTINED": "Venture quarantine pressure favors tighter risk.",
        "FOOD_SECURITY_LOW": "Low food security shifts emphasis to resilience.",
        "DATA_DEGRADED": "Frequent degraded data incidents tighten posture.",
        "DATA_STALE": "Stale data incidents favor defensive controls.",
        "DRIFT_YELLOW": "Drift watch suggests caution.",
        "DRIFT_RED": "Drift alert suggests defensive posture.",
        "POPULATION_DECLINE": "Population decline favors stability-first policy.",
        "ADMISSION_PRESSURE": "Admission pressure requires tighter controls.",
        "ADMIN_DRAG_HIGH": "Administrative drag favors operational tightening.",
    }
    out: list[str] = []
    for code in reason_codes:
        out.append(mapping.get(code, code.replace("_", " ").title()))
    return out


def normalize_reason_codes(reason_codes: list[str]) -> list[str]:
    deduped: list[str] = []
    seen: set[str] = set()
    for raw in reason_codes:
        code = str(raw).strip().upper()
        if code not in ALLOWED_REASON_CODES:
            continue
        if code in seen:
            continue
        seen.add(code)
        deduped.append(code)
    if deduped:
        return deduped
    return ["DEFAULT_POLICY"]


def _sorted_unique(values: list[PolicyVector]) -> list[PolicyVector]:
    seen: set[tuple] = set()
    out: list[PolicyVector] = []
    for value in sorted(
        values,
        key=lambda p: (
            p.tax_rate,
            p.budget_research,
            p.budget_scouting,
            p.budget_enforcement,
            p.budget_automation,
            p.risk_aversion,
            p.venture_cap,
            p.admission_strictness,
            p.split_tolerance,
        ),
    ):
        key = (
            value.tax_rate,
            value.budget_research,
            value.budget_scouting,
            value.budget_enforcement,
            value.budget_automation,
            value.risk_aversion,
            value.venture_cap,
            value.admission_strictness,
            value.split_tolerance,
        )
        if key in seen:
            continue
        seen.add(key)
        out.append(value)
    return out


def _policy_sort_key(policy: PolicyVector) -> tuple:
    return (
        float(policy.tax_rate),
        float(policy.budget_research),
        float(policy.budget_scouting),
        float(policy.budget_enforcement),
        float(policy.budget_automation),
        int(policy.risk_aversion),
        float(policy.venture_cap),
        float(policy.admission_strictness),
        float(policy.split_tolerance),
    )


def _grid_neighbors(grid: tuple[float, ...], value: float, step: int) -> list[float]:
    idx = min(range(len(grid)), key=lambda i: abs(grid[i] - value))
    lo = max(0, idx - max(0, step))
    hi = min(len(grid) - 1, idx + max(0, step))
    return list(grid[lo : hi + 1])


def _budget_candidates(prev: PolicyVector, cfg: PolicyConfig) -> list[tuple[float, float, float, float]]:
    base = [
        float(prev.budget_research),
        float(prev.budget_scouting),
        float(prev.budget_enforcement),
        float(prev.budget_automation),
    ]
    candidates = [tuple(base)]
    transfer = min(cfg.budget_step, cfg.budgets_l1 / 2.0)
    if transfer <= 0:
        return candidates
    for src in range(4):
        for dst in range(4):
            if src == dst:
                continue
            proposal = list(base)
            if proposal[src] + 1e-12 < transfer:
                continue
            proposal[src] -= transfer
            proposal[dst] += transfer
            if min(proposal) < -1e-12 or max(proposal) > 0.4 + 1e-12:
                continue
            if abs(sum(proposal) - 1.0) > 1e-6:
                continue
            l1 = sum(abs(proposal[i] - base[i]) for i in range(4))
            if l1 > cfg.budgets_l1 + 1e-9:
                continue
            candidates.append(tuple(round(max(0.0, proposal[i]), 6) for i in range(4)))
    return sorted(set(candidates))


def policy_within_bounds(policy: PolicyVector, cfg: PolicyConfig) -> bool:
    if round(policy.tax_rate, 6) not in {round(v, 6) for v in cfg.tax_rate_grid}:
        return False
    if round(policy.venture_cap, 6) not in {round(v, 6) for v in cfg.venture_cap_grid}:
        return False
    if round(policy.admission_strictness, 6) not in {round(v, 6) for v in cfg.admission_strictness_grid}:
        return False
    if round(policy.split_tolerance, 6) not in {round(v, 6) for v in cfg.split_tolerance_grid}:
        return False
    if not (0 <= int(policy.risk_aversion) <= 4):
        return False
    budgets = [
        float(policy.budget_research),
        float(policy.budget_scouting),
        float(policy.budget_enforcement),
        float(policy.budget_automation),
    ]
    if min(budgets) < -1e-9:
        return False
    if max(budgets) > 0.4 + 1e-9:
        return False
    if abs(sum(budgets) - 1.0) > 1e-6:
        return False
    for value in budgets:
        units = value * 20.0
        if abs(units - round(units)) > 1e-6:
            return False
    return True


def _snap_budget_vector_to_schema(target: list[float]) -> list[float]:
    best: tuple[float, tuple[int, int, int, int]] | None = None
    for u0 in range(0, 9):
        for u1 in range(0, 9):
            for u2 in range(0, 9):
                u3 = 20 - u0 - u1 - u2
                if u3 < 0 or u3 > 8:
                    continue
                units = (u0, u1, u2, u3)
                values = [u / 20.0 for u in units]
                score = (
                    abs(values[0] - target[0])
                    + abs(values[1] - target[1])
                    + abs(values[2] - target[2])
                    + abs(values[3] - target[3])
                )
                if best is None or score < best[0] - 1e-12 or (abs(score - best[0]) <= 1e-12 and units < best[1]):
                    best = (score, units)
    assert best is not None
    return [best[1][0] / 20.0, best[1][1] / 20.0, best[1][2] / 20.0, best[1][3] / 20.0]


def apply_delta_constraints(prev: PolicyVector, proposal: PolicyVector, cfg: PolicyConfig) -> PolicyVector:
    tax_choices = _grid_neighbors(cfg.tax_rate_grid, prev.tax_rate, cfg.tax_step)
    venture_choices = _grid_neighbors(cfg.venture_cap_grid, prev.venture_cap, cfg.venture_step)
    admission_choices = _grid_neighbors(cfg.admission_strictness_grid, prev.admission_strictness, cfg.admission_step)
    split_choices = _grid_neighbors(cfg.split_tolerance_grid, prev.split_tolerance, cfg.split_step)

    risk = max(prev.risk_aversion - cfg.risk_step, min(prev.risk_aversion + cfg.risk_step, int(proposal.risk_aversion)))
    budget_prev = [prev.budget_research, prev.budget_scouting, prev.budget_enforcement, prev.budget_automation]
    budget_prop = [proposal.budget_research, proposal.budget_scouting, proposal.budget_enforcement, proposal.budget_automation]
    delta = [float(budget_prop[i] - budget_prev[i]) for i in range(4)]
    l1 = sum(abs(d) for d in delta)
    if l1 > cfg.budgets_l1 and l1 > 0:
        scale = cfg.budgets_l1 / l1
        delta = [d * scale for d in delta]
    budget_new = [max(0.0, min(0.4, budget_prev[i] + delta[i])) for i in range(4)]
    total = sum(budget_new)
    if total <= 0:
        budget_new = [0.25, 0.25, 0.25, 0.25]
    else:
        budget_new = [value / total for value in budget_new]
    budget_new = _snap_budget_vector_to_schema(budget_new)

    out = PolicyVector(
        tax_rate=min(tax_choices, key=lambda x: abs(x - proposal.tax_rate)),
        budget_research=round(budget_new[0], 6),
        budget_scouting=round(budget_new[1], 6),
        budget_enforcement=round(budget_new[2], 6),
        budget_automation=round(budget_new[3], 6),
        risk_aversion=int(risk),
        venture_cap=min(venture_choices, key=lambda x: abs(x - proposal.venture_cap)),
        admission_strictness=min(admission_choices, key=lambda x: abs(x - proposal.admission_strictness)),
        split_tolerance=min(split_choices, key=lambda x: abs(x - proposal.split_tolerance)),
    )
    if policy_within_bounds(out, cfg):
        return out
    return cfg.default_policy()


def coerce_policy_vector_to_bounds(policy: PolicyVector, config: PolicyConfig | None = None) -> PolicyVector:
    cfg = config or PolicyConfig()
    tax_rate = min(cfg.tax_rate_grid, key=lambda x: abs(x - float(policy.tax_rate)))
    venture_cap = min(cfg.venture_cap_grid, key=lambda x: abs(x - float(policy.venture_cap)))
    admission = min(cfg.admission_strictness_grid, key=lambda x: abs(x - float(policy.admission_strictness)))
    split_tol = min(cfg.split_tolerance_grid, key=lambda x: abs(x - float(policy.split_tolerance)))
    risk = max(0, min(4, int(policy.risk_aversion)))
    budget_vec = [
        max(0.0, min(0.4, float(policy.budget_research))),
        max(0.0, min(0.4, float(policy.budget_scouting))),
        max(0.0, min(0.4, float(policy.budget_enforcement))),
        max(0.0, min(0.4, float(policy.budget_automation))),
    ]
    total = sum(budget_vec)
    if total <= 0.0:
        budget_vec = [0.25, 0.25, 0.25, 0.25]
    else:
        budget_vec = [value / total for value in budget_vec]
    budget_vec = _snap_budget_vector_to_schema(budget_vec)

    out = PolicyVector(
        tax_rate=float(tax_rate),
        budget_research=round(float(budget_vec[0]), 6),
        budget_scouting=round(float(budget_vec[1]), 6),
        budget_enforcement=round(float(budget_vec[2]), 6),
        budget_automation=round(float(budget_vec[3]), 6),
        risk_aversion=risk,
        venture_cap=float(venture_cap),
        admission_strictness=float(admission),
        split_tolerance=float(split_tol),
    )
    if policy_within_bounds(out, cfg):
        return out
    return cfg.default_policy()


def _roi_bundle(roi_estimates: dict[str, float]) -> tuple[float, float]:
    mu_r = max(0.0, float(roi_estimates.get("mu_R", 0.0)))
    mu_s = max(0.0, float(roi_estimates.get("mu_S", 0.0)))
    mu_e = max(0.0, float(roi_estimates.get("mu_E", 0.0)))
    mu_a = max(0.0, float(roi_estimates.get("mu_A", 0.0)))
    sigma_r = max(0.0, float(roi_estimates.get("sigma_R", 0.0)))
    sigma_s = max(0.0, float(roi_estimates.get("sigma_S", 0.0)))
    sigma_e = max(0.0, float(roi_estimates.get("sigma_E", 0.0)))
    sigma_a = max(0.0, float(roi_estimates.get("sigma_A", 0.0)))
    kappa_u = max(0.0, float(roi_estimates.get("kappa_u", 0.35)))
    scores = [
        mu_r + kappa_u * sigma_r,
        mu_s + kappa_u * sigma_s,
        mu_e + kappa_u * sigma_e,
        mu_a + kappa_u * sigma_a,
    ]
    return sum(scores), max(scores) if scores else 0.0


def _candidate_utility(
    candidate: PolicyVector,
    prev_policy: PolicyVector,
    recent_metrics: dict[str, float],
    roi_estimates: dict[str, float],
    cfg: PolicyConfig,
    personality_bias: dict[str, float] | None,
) -> float:
    gm = float(recent_metrics.get("gm", recent_metrics.get("nav_growth", 0.0)))
    sigma = float(recent_metrics.get("volatility", 0.0))
    mdd = float(recent_metrics.get("mdd", recent_metrics.get("max_drawdown", 0.0)))
    turnover = float(recent_metrics.get("turnover", recent_metrics.get("turnover_trades_per_day", 0.0)))
    delta_p, r_max = _roi_bundle(roi_estimates)
    base = (
        gm
        - cfg.lambda_sigma * sigma
        - cfg.mu_mdd * mdd
        - cfg.nu_turnover * turnover
        + cfg.eta_project_delta * math.log1p(max(0.0, delta_p))
        + cfg.kappa_roi * math.log1p(max(0.0, r_max))
    )
    if personality_bias:
        base += float(personality_bias.get("risk_aversion_bias", 0.0)) * float(candidate.risk_aversion)
        base += float(personality_bias.get("venture_bias", 0.0)) * float(candidate.venture_cap)
    inertia = cfg.inertia_lambda * policy_l1_distance(candidate, prev_policy)
    return base - inertia


def choose_policy(
    prev_policy: PolicyVector,
    recent_metrics: dict[str, float],
    roi_estimates: dict[str, float],
    personality_bias: dict[str, float] | None = None,
    config: PolicyConfig | None = None,
) -> tuple[PolicyVector, list[str]]:
    cfg = config or PolicyConfig()
    tax_choices = _grid_neighbors(cfg.tax_rate_grid, prev_policy.tax_rate, cfg.tax_step)
    risk_choices = list(
        range(
            max(0, int(prev_policy.risk_aversion) - cfg.risk_step),
            min(4, int(prev_policy.risk_aversion) + cfg.risk_step) + 1,
        )
    )
    venture_choices = _grid_neighbors(cfg.venture_cap_grid, prev_policy.venture_cap, cfg.venture_step)
    admission_choices = _grid_neighbors(cfg.admission_strictness_grid, prev_policy.admission_strictness, cfg.admission_step)
    split_choices = _grid_neighbors(cfg.split_tolerance_grid, prev_policy.split_tolerance, cfg.split_step)
    budget_choices = _budget_candidates(prev_policy, cfg)

    candidates: list[PolicyVector] = []
    for tax_rate, budgets, risk, venture_cap, admission, split_tol in product(
        tax_choices,
        budget_choices,
        risk_choices,
        venture_choices,
        admission_choices,
        split_choices,
    ):
        candidate = PolicyVector(
            tax_rate=round(float(tax_rate), 6),
            budget_research=round(float(budgets[0]), 6),
            budget_scouting=round(float(budgets[1]), 6),
            budget_enforcement=round(float(budgets[2]), 6),
            budget_automation=round(float(budgets[3]), 6),
            risk_aversion=int(risk),
            venture_cap=round(float(venture_cap), 6),
            admission_strictness=round(float(admission), 6),
            split_tolerance=round(float(split_tol), 6),
        )
        if policy_within_bounds(candidate, cfg):
            candidates.append(candidate)
    candidates = _sorted_unique(candidates)
    if not candidates:
        return prev_policy, ["DEFAULT_POLICY"]

    best: PolicyVector | None = None
    best_score = -1e18
    for candidate in candidates:
        score = _candidate_utility(candidate, prev_policy, recent_metrics, roi_estimates, cfg, personality_bias)
        if score > best_score + 1e-12:
            best = candidate
            best_score = score
            continue
        if abs(score - best_score) <= 1e-12 and best is not None:
            if _policy_sort_key(candidate) < _policy_sort_key(best):
                best = candidate
    chosen = best if best is not None else prev_policy
    reason_codes: list[str] = []
    if float(recent_metrics.get("mdd", recent_metrics.get("max_drawdown", 0.0))) >= 0.10:
        reason_codes.append("DD_BREACH")
    if float(recent_metrics.get("turnover", recent_metrics.get("turnover_trades_per_day", 0.0))) >= 8.0:
        reason_codes.append("TURNOVER_HIGH")
    if float(recent_metrics.get("fee_drag", 0.0)) >= 0.003:
        reason_codes.append("FEE_DRAG_HIGH")
    if float(recent_metrics.get("slippage_drag", 0.0)) >= 0.003:
        reason_codes.append("SLIPPAGE_DRAG_HIGH")
    if float(recent_metrics.get("food_security_index", 1.0)) < 1.0:
        reason_codes.append("FOOD_SECURITY_LOW")
    if float(recent_metrics.get("data_degraded_count", 0.0)) >= 2.0:
        reason_codes.append("DATA_DEGRADED")
    if float(recent_metrics.get("data_stale_count", 0.0)) >= 1.0:
        reason_codes.append("DATA_STALE")
    return chosen, normalize_reason_codes(reason_codes)
