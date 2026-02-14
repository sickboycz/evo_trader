# Product Charter (Draft)
Version: 1.0.0

## Default stance (recommended)
Treat v1 as an **internal prop trading research + ops tool**.

This avoids premature promises and regulatory complications while the engineering matures.

## Target user (v1)
- You (operator) as internal prop desk
- Later: small systematic teams / prop shops (licensing)

## Primary use case
- Replay -> paper forward -> controlled live trading
- Calibration lab for realistic execution and robustness
- Strategy export and audit trails

## Success metric (first milestone)
- Daily replay-to-paper runs complete reliably.
- Sidecars uptime >= 99.9% (paper).
- Data loss < 0.1%.
- Go-live gating produces conservative decisions and prevents live during drift.

## Out of scope (until legal review)
- managing external client funds
- marketing claims of “guaranteed” performance
- any language implying advisory services
