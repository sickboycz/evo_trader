# Policy Preset Library v1

This library provides deterministic policy presets for State governance.

## Contents
- `policy_preset.schema.json` — schema for presets
- `presets/*.json` — individual preset files

## Step/bounds
- tax_rate: 0.02/0.05/0.08/0.12 (1 step per generation max)
- budgets: 0.05 increments; each <= 0.40; L1 delta <= 0.10 per generation
- risk_aversion: 0..4 (1 step per generation max)
- venture_cap: 0.02/0.05/0.08 (1 step per generation max)
- admission_strictness: 0.30/0.45/0.60/0.75
- split_tolerance: 0.0/0.25/0.5/0.75/1.0

## Recommended usage
- Start new states with BALANCED.
- Use CONSERVATIVE in CRASH-heavy or high drift conditions.
- Use ROBOTOCRACY when admin drag dominates and automation projects are available.
- OPEN_DOORS is risky without strong enforcement; intended for expansion eras.
