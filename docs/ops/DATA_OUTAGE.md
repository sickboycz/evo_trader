# Data Outage Runbook

1. Switch mode to paper: `python scripts/ops.py switch-mode --mode paper`.
2. Verify `/status` feed quality:
   - `feed_quality_state=DEGRADED` means no freeze, but risk clamp is active:
     - exposure cap: `DEGRADED_EXPOSURE_CAP`
     - trade budget factor: `DEGRADED_TRADE_BUDGET_FACTOR`
   - `feed_quality_state=STALE|DOWN` means freeze:
     - `market_data_ready=false`
     - `execution_frozen=true`
     - `frozen_reason=DATA_STALE`
     - `paper_execution_enabled=false`
3. Symbol-level semantics (v2.1):
   - If any core symbol (`BTC`/`ETH`) is `STALE|DOWN`: engine freezes.
   - If only non-core symbols are `STALE|DOWN`:
     - engine does not freeze core execution
     - stale symbols are removed from active set
     - event emitted: `SYMBOL_DISABLED_STALE`
   - When a previously stale symbol recovers:
     - symbol can re-enter active set
     - event emitted: `SYMBOL_REENABLED`
4. Confirm HUD behavior:
   - DEGRADED: `DATA DEGRADED - RISK CLAMP ACTIVE`
   - STALE/DOWN: `EXECUTION FROZEN: DATA STALE`
   - Always show `last_market_bar_close_ts` and `staleness_s`
5. Check sidecar heartbeat fields:
   - `binance.instance_id`
   - `binance.status_seq`
   - `binance.restart_count`
   - `binance.last_seen_wall_ts`
   - `binance.symbol_status` and `binance.symbols_available`
6. If `instance_id` changes, verify `SIDECAR_RESTARTED` incident appears once.
7. Restart Binance sidecar and wait for `feed_quality_state=HEALTHY|DEGRADED` with advancing closed klines.
8. Confirm incidents:
   - `DATA_RECOVERED` after stale incident
   - `DATA_DEGRADED` / `DATA_HEALTHY` on degraded transitions
   - `DRIFT_RED_CORE` / `DRIFT_RED_SYMBOL` / `DRIFT_RECOVERED` as applicable
   - `SYMBOL_DISABLED_STALE` when a non-core symbol is automatically removed
9. If `market_data_ready=true` but engine is still frozen with `frozen_reason=SIM_STALL`, intervene and restart engine process.
10. Re-run smoke replay validation.
11. Document outage window and impact.

## v2.2 Notes
- Sidecar test-only fault injection can be enabled with `ALLOW_FAULT_INJECT=1` and `--fault-inject ...`.
- Control-plane now computes freeze/degrade using core-symbol liveness semantics when per-symbol status exists.
- Non-core stale should degrade/disable symbol, not freeze core execution.

## v2.3 Notes
- Core vs non-core stale behavior is unchanged:
  - core (`BTC`/`ETH`) stale/down => freeze
  - non-core stale/down => symbol disabled without core freeze
- Unity StatusDashboard now binds live typed `/status` payloads and surfaces `STALE UI DATA` when UI polling is stale.
