# 05 AI Decision System (State + Farms + Council)

## Three decision layers
1) Farms (minute): decide exposure with hysteresis and trade budgets.
2) State government (generation): set policy sliders and allocate labor/budgets.
3) Council (daily): evaluate performance, drift, news/macro, approve changes.

## Policy sliders (State)
pi = { tax_rate, budgets: research/scout/enforce/automation, risk_aversion, venture_cap, admission_strictness }

Policy selection must be:
- deterministic (grid search over small candidate set)
- inertia-penalized to avoid thrashing

## Farm decision gating (anti-scalping)
NEAT/ML controller outputs target exposure x*.
Execution changes only if:
- |x* - x| >= hysteresis_delta
- persists confirm_steps
- trade budget allows
- min-hold and cooldown satisfied

## Admissions (coalitions)
Coalitions apply to join a State with proof-of-edge.
Acceptance utility:
U_accept = expected improvement + diversity - integration cost - risk
Probation is per-family; no tribe expulsion.

## Austerity + emigration
When Food Security Index FS < 1 for prolonged time:
- austerity cuts budgets
- later, emigration wave
- eventually, deaths if energy <= 0
