# ChatGPT Continuation Report
Version: 1.5.0
Date: 2026-02-14

## 1) Current State
- Branch: `main`
- Baseline before this patch: `dd0399c`
- Focus delivered: feed-aware execution freeze, stall watchdog, control-plane freeze fields, and Unity freeze banner for market-data-only operations
- Additional hardening delivered: enforced `BTC` vs stablecoin-only symbol policy across config, sidecar, engine, and runtime checks

## 2) Policy Locked In (This Cycle)
- `VENUE_MODE=market_data_only`
- `EXECUTION_MODE=local_paper`
- `LIVE_TRADING_ENABLED=0`
- `BINANCE_MARKETDATA_ONLY=1`
- `TRADING_SYMBOL=BTCUSDT` (or other `BTC`-stablecoin pair such as `BTCUSDC`)
- `STABLECOIN_QUOTES=USDT,USDC,FDUSD,TUSD,BUSD,DAI`

Implications:
- Binance is public market data only (WS + public REST).
- Trading symbol policy is enforced as `BTC` base + configured stablecoin quote.
- No Binance private endpoints and no Binance orders.
- No broker execution path enabled.
- Live trading disabled.

## 3) What Was Implemented

### Binance sidecar + client
- `sidecars/binance/client.py`
  - Public-only REST client (`/api/v3/time`, `/api/v3/exchangeInfo`)
  - Policy guard blocks private endpoint paths in market-data-only mode
- `sidecars/binance/config.py`
  - Runtime policy parsing + validation, including symbol enforcement (`BTC` vs stablecoin)
- `sidecars/binance/app.py`
  - Self-check now market-data-only and keyless
  - JSON output fields: `market_data_ready`, `trade_ready=false`, `trade_ready_reason=policy_market_data_only`, `overall`
  - Self-check/status now include resolved trading pair details and symbol
  - Exit code 0 when market data is ready
  - `/status` includes WS liveness + `policy: market_data_only`
  - CLI `--symbol` now defaults to `TRADING_SYMBOL` and is policy-validated

### Symbol policy module
- `engine_py/policy/symbols.py` (+ `engine_py/policy/__init__.py`)
  - Canonical symbol normalization, stablecoin quote parsing, pair splitting, and `BTC`-base enforcement
  - Shared across sidecar config, runtime config validator, and engine

### Control-plane state model
- `engine_py/control_plane.py`
  - Replaced ambiguous execution flag with:
    - `market_data_ready`
    - `paper_execution_enabled`
    - `broker_execution_ready` (always false)
    - `live_trading_enabled` (always false)
  - DATA_STALE / DATA_RECOVERED incident logging moved to ops runtime log (`outputs/ops/control_plane_events.ndjson`)
  - `/status` policy payload now includes `trading_symbol`
  - `/status` now exposes:
    - `execution_frozen`
    - `frozen_reason`
    - `ws_state`
    - `staleness_s`
    - `last_market_bar_close_ts`
    - `last_sim_bar_close_ts`
  - `paper_execution_enabled=false` whenever execution is frozen

### Feed-aware engine hardening
- `engine_py/core/state.py`
  - Added freeze/stall tracking fields:
    - `execution_frozen`, `frozen_reason`
    - `last_sim_step_advanced_wall_ts`
    - `last_market_bar_close_ts`, `last_sim_bar_close_ts`
    - `data_stale_incident_active`, `stall_incident_active`
- `engine_py/core/simcore.py`
  - `market_data_ready` semantics now require:
    - WS state in configurable ready set (default `HEALTHY|DEGRADED`)
    - `staleness_s <= WS_STALE_S`
    - closed-kline close timestamp advancing within tolerance (`WS_GAP_TOLERANCE_S`)
  - On stale feed:
    - freeze stepping, fills, fees/slippage application, and NAV market movement updates
    - emit one-time `DATA_STALE`, then `DATA_RECOVERED` once recovered
  - Stall watchdog (`STALL_S`, default 30s):
    - if feed is ready but sim step does not advance, emit one-time `SIM_STALL` and freeze
    - emit `SIM_RESUMED` when progression resumes
  - Incident events are written to run events and ops NDJSON log

### Local paper execution realism
- `engine_py/execution/fill_models.py`
  - Deterministic fill model with fees/slippage/latency/limit behavior
- `engine_py/execution/router.py`
  - Pending-order lifecycle with latency and limit TTL handling
- `engine_py/core/simcore.py`
  - No-lookahead cadence:
    - decision uses prior bar
    - fill occurs on later bar open according to `LATENCY_STEPS`
  - Emits `FARM_TRADE_OPEN`, `FARM_FILL`, `FARM_TRADE_CLOSE`
  - Tracks fee/slippage/turnover/trade counters in state
  - Uses `TRADING_SYMBOL` (validated) instead of hardcoded pair
- `engine_py/core/state.py`
  - Added policy and execution-metric fields, including `trading_symbol`/`stablecoin_quotes`

### Calibration
- `engine_py/calibration/exec_calibrate.py`
  - Multi-seed execution realism sweep
  - Reports Sharpe/Sortino/Calmar/maxDD/turnover/fee+slippage drag/death waves/stability score
  - Produces `recommended_defaults`, `safe_ranges`, and summary hash
- New make target:
  - `make calibrate_exec`

### Runtime gates and scripts
- `scripts/smoke_binance_self_check.sh`
  - Runs market-data-only self-check and uses configured `TRADING_SYMBOL` by default
- `scripts/runtime_tests.py`, `scripts/runtime_chaos_tests.py`
  - Assert new control-plane status fields and dynamic configured symbol
- `scripts/validate_runtime_config.py`
  - Enforces runtime policy consistency, including `BTC` vs stablecoin symbol constraint

### Unity/UX minimal updates
- `unity_client/Assets/Scripts/Presenters/HudPresenter.cs`
  - Added formatter helpers for freeze banner and last market bar timestamp
- `unity_client/Assets/Scripts/TraderHudPresenter.cs`
  - Default HUD text reflects market-data-only + local paper posture

## 4) New/Updated Tests
- `tests/test_binance_signing.py` (policy blocking of private endpoint paths)
- `tests/test_runtime_policy_config.py`
- `tests/test_symbol_policy.py`
- `tests/test_paper_execution_realism.py`
- `tests/test_binance_sidecar.py` (self-check market-data-only semantics)
- `tests/test_control_plane_state.py` (new status fields + stale/recovery incident behavior)
- `tests/test_feed_gate_freezes_step.py`
- `tests/test_feed_recovery_resumes.py`
- `tests/test_stall_watchdog.py`
- Existing suites remain green

## 5) Docs Updated
- `README.md`
- `config/runtime.env.example`
- `docs/OPS_RELIABILITY_MANUAL.md`
- `docs/ops/KILL_SWITCH.md`
- `docs/ops/DATA_OUTAGE.md`
- `docs/ops/MODE_SWITCH.md`
- `docs/ops/DISCORD_OPERATIONS.md`
- `docs/ops/EXECUTION_CALIBRATION.md`

## 6) Verified Commands (current pass)
```bash
make test
make smoke_replay
make calibrate_exec
make runtime_tests
make runtime_chaos
make verify_all
```

## 7) Remaining Work Candidates
1. Wire live Binance WS liveness telemetry directly into engine runtime loop in deployed process orchestration (beyond current control-plane gating).
2. Extend local-paper model with queue position / partial-fill simulation if needed.
3. Keep broker execution disabled until explicit policy flip and dedicated hardening pass.

## 8) Continuation Rule
- After each commit, update this document with new scope, validation, and next actions.
