# Anti-Drift Runbook (Ops)

## Daily process (paper/live)
1) Compute drift report at T-15min before council
2) If drift RED:
   - force paper only
   - reduce exposures (core clamp, adaptive rotate to cash)
   - schedule extra council agenda item “drift response”
3) If drift YELLOW:
   - keep paper, or live with reduced allocation
4) If drift GREEN:
   - normal operations, subject to other gates

## Emergency conditions (instant kill switch)
- drawdown exceeds live limit
- reconciliation mismatch beyond tolerance
- broker pacing violations
- exploit detector flags
- data feed gaps beyond threshold
