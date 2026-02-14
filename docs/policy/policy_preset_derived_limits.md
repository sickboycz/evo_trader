# Policy Presets → Derived Farm Limits Table

This table translates each policy preset into **farm-level operational limits** (exposure caps, trade budgets, hysteresis), derived deterministically from `risk_aversion (ρ)`.

## Mapping rules

**Risk aversion mapping (ρ → limits)**  
- Exposure caps and core trades/day come from the fixed ρ lookup table.
- `adaptive_trades_per_day_suggested = min(core_trades_per_day + 2, 8)`
- `venture_trades_per_day_suggested = min(core_trades_per_day + 6, 10)`
- `venture_cap` is still a hard allocation cap (2%, 5%, 8%) even if venture trades/day is higher.

These are **suggested operational defaults** for farm gates; you can override them per run config if needed.

---
| preset_id    |   risk_aversion_rho |   core_exposure_cap |   adaptive_exposure_cap |   venture_exposure_cap |   hysteresis_delta |   core_trades_per_day |   adaptive_trades_per_day_suggested |   venture_trades_per_day_suggested |   venture_cap |   tax_rate |   bud_research |   bud_enforcement |   bud_automation |   admission_strictness |
|:-------------|--------------------:|--------------------:|------------------------:|-----------------------:|-------------------:|----------------------:|------------------------------------:|-----------------------------------:|--------------:|-----------:|---------------:|------------------:|-----------------:|-----------------------:|
| BALANCED     |                   2 |                0.7  |                    0.65 |                   0.5  |               0.25 |                     4 |                                   6 |                                 10 |          0.05 |       0.05 |           0.15 |              0.1  |             0.1  |                   0.6  |
| CONSERVATIVE |                   4 |                0.4  |                    0.35 |                   0.25 |               0.35 |                     2 |                                   4 |                                  8 |          0.02 |       0.08 |           0.1  |              0.2  |             0.15 |                   0.75 |
| ENFORCEMENT  |                   3 |                0.55 |                    0.5  |                   0.35 |               0.3  |                     3 |                                   5 |                                  9 |          0.02 |       0.08 |           0.1  |              0.3  |             0.1  |                   0.75 |
| GROWTH       |                   1 |                0.85 |                    0.8  |                   0.7  |               0.2  |                     5 |                                   7 |                                 10 |          0.08 |       0.05 |           0.25 |              0.05 |             0.05 |                   0.45 |
| HARD_BORDERS |                   3 |                0.55 |                    0.5  |                   0.35 |               0.3  |                     3 |                                   5 |                                  9 |          0.02 |       0.08 |           0.1  |              0.2  |             0.1  |                   0.75 |
| INNOVATION   |                   2 |                0.7  |                    0.65 |                   0.5  |               0.25 |                     4 |                                   6 |                                 10 |          0.05 |       0.08 |           0.35 |              0.1  |             0.1  |                   0.6  |
| OPEN_DOORS   |                   2 |                0.7  |                    0.65 |                   0.5  |               0.25 |                     4 |                                   6 |                                 10 |          0.05 |       0.05 |           0.15 |              0.2  |             0.05 |                   0.3  |
| ROBOTOCRACY  |                   2 |                0.7  |                    0.65 |                   0.5  |               0.25 |                     4 |                                   6 |                                 10 |          0.05 |       0.12 |           0.1  |              0.1  |             0.35 |                   0.75 |
