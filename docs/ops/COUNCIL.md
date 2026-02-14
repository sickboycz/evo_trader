# Council Operations (Policy Advisory)

## Default Mode
- `COUNCIL_AUTOPILOT=0` (advisory-only)
- Council emits suggestions but does not change runtime policy automatically.

## Inputs (Daily)
- Go score
- drawdown
- turnover
- fee/slippage drag
- feed incident counts (`DATA_DEGRADED`, `DATA_STALE`)
- food security index

## Deterministic Suggestion Rules
- DD breach: `risk_aversion +1`, `venture_cap` down one step (`DD_BREACH`)
- High turnover: tighten posture (`TURNOVER_HIGH`)
- High fee drag: tighten posture (`FEE_DRAG_HIGH`)
- Low food security: shift budget from research toward enforcement/automation (`FOOD_SECURITY_LOW`)
- Frequent degraded data incidents: tighten posture (`DATA_DEGRADED`)

All suggestions are clamped to per-generation max deltas from the policy engine config.

## Outputs
- `COUNCIL_MEETING` event
- `COUNCIL_DECISION` event with plain-text summary
- Council minutes:
  - `council/minutes_YYYY-MM-DD.md`
  - `council/minutes_YYYY-MM-DD.json`
- Policy snapshot lookup:
  - `policy_decision_YYYY-MM-DD_<gen>_council.json`

## Autopilot
If `COUNCIL_AUTOPILOT=1`, suggestions may be auto-applied, but still bounded by:
- risk step <= 1
- venture step <= 1
- budget L1 <= 0.10
- tax/admission/split step <= 1
