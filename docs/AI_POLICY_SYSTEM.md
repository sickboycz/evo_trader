# AI Policy System (Deterministic + Bounded)

## Scope
Policy Engine v1 defines a bounded policy vector `pi` and updates it deterministically at generation boundaries.

## Policy Vector
- `tax_rate`
- `budget_research`
- `budget_scouting`
- `budget_enforcement`
- `budget_automation`
- `risk_aversion` (`0..4`)
- `venture_cap` (`0.02`, `0.05`, `0.08`)
- `admission_strictness` (`0.30`, `0.45`, `0.60`, `0.75`)
- `split_tolerance` (`0.00..1.00` in `0.25` steps)

Budget fields are constrained to sum to `1.0`.

## Preset Library
- Presets are stored in `engine_py/policy/presets/*.json`.
- Presets validate against `protocol/schemas/policy_preset.schema.json`.
- Engine bootstrap can load a preset with:
  - `POLICY_PRESET_ID=<PRESET_NAME>`
  - optional `POLICY_PRESET_DIR=<path>`
- Preset policies are deterministically coerced into bounded engine policy space before use.
- Derived limits reference exported from presets:
  - `docs/policy/policy_preset_derived_limits.csv`
  - `docs/policy/policy_preset_derived_limits.md`
- Suggested budgets from core risk-derived budget:
  - `adaptive_trades_per_day = min(core_trades_per_day + 2, 8)`
  - `venture_trades_per_day = min(core_trades_per_day + 6, 10)`

## Bounded Deltas
Per generation, candidate policies are constrained by:
- `tax_step=1` grid step
- budgets `L1 <= 0.10`
- `risk_step=1`
- `venture_step=1`
- `admission_step=1`
- `split_step=1`

## Objective
Candidates are scored by:

`U = GM - lambda*sigma - mu*MDD - nu*Turnover + eta*log(1+DeltaP) + kappa*log(1+r_max)`

and inertia:

`U' = U - lambda_delta * L1(policy - prev_policy)`

Tie-breaking is deterministic lexicographic ordering over policy fields.

## Derived Farm Limits
Risk aversion maps to deterministic farm limits:
- exposure caps (`core/adaptive/venture`)
- `core_trades/day`
- global hysteresis

See `engine_py/policy/policy_engine.py` table (`derived_farm_limits_for_risk`).

## Artifacts + Events
- `POLICY_SET` event emitted each generation update
- `policy_decision_YYYY-MM-DD_<gen>_policy_engine.json`
- validated against `protocol/schemas/policy_decision.schema.json`

Council writes advisory snapshots:
- `policy_decision_YYYY-MM-DD_<gen>_council.json`

## Autopilot
- Council suggestions are advisory by default.
- `COUNCIL_AUTOPILOT=1` enables bounded auto-apply.
