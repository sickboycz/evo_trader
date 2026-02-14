# ChatGPT Continuation Report
Version: 1.9.3
Date: 2026-02-14

## 1) Current State
- Branch: `main`
- Baseline before this patch: `04fde1f`
- Focus delivered: preset-derived limits table import + deterministic adaptive/venture budget derivation from core risk mapping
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
  - `/status` now includes sidecar heartbeat fields:
    - `instance_id`, `started_at_ts`, `status_seq`, `last_status_emit_ts`
    - `gaps_detected_5m`, `bars_received_5m`, `feed_quality_state`
  - CLI `--symbol` now defaults to `TRADING_SYMBOL` and is policy-validated
  - Self-check now includes `instance_id` and verifies `status_seq` increments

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
    - `feed_quality_state`
    - `ws_state`
    - `staleness_s`
    - `last_market_bar_close_ts`
    - `last_sim_bar_close_ts`
  - `/status.binance` now exposes:
    - `instance_id`
    - `status_seq`
    - `restart_count`
    - `last_seen_wall_ts`
    - `feed_quality_state`
  - `paper_execution_enabled=false` whenever execution is frozen

### Feed-aware engine hardening
- `engine_py/core/state.py`
  - Added freeze/stall tracking fields:
    - `execution_frozen`, `frozen_reason`
    - `last_sim_step_advanced_wall_ts`
    - `last_market_bar_close_ts`, `last_sim_bar_close_ts`
    - `data_stale_incident_active`, `data_degraded_incident_active`, `stall_incident_active`
    - sidecar heartbeat memory:
      - `binance_instance_id_last`, `binance_instance_started_at_last`
      - `binance_status_seq_last`, `binance_last_seen_wall_ts`, `binance_restart_count`
- `engine_py/core/simcore.py`
  - Feed quality state machine now supports `HEALTHY/DEGRADED/STALE/DOWN`
  - `market_data_ready` requires `HEALTHY|DEGRADED` and advancing closed-bar timestamps
  - DEGRADED mode behavior:
    - stepping remains enabled
    - exposure clamp via `DEGRADED_EXPOSURE_CAP` (default 0.25)
    - trade budget factor via `DEGRADED_TRADE_BUDGET_FACTOR` (default 0.5)
    - one-time `DATA_DEGRADED` and `DATA_HEALTHY` transition events
  - Sidecar restart detection emits `SIDECAR_RESTARTED` when `instance_id` changes
  - Heartbeat `status_seq` stall degrades/stales feed quality over configured windows
  - On stale feed:
    - freeze stepping, fills, fees/slippage application, and NAV market movement updates
    - emit one-time `DATA_STALE`, then `DATA_RECOVERED` once recovered
  - Stall watchdog (`STALL_S`, default 30s):
    - if feed is ready but sim step does not advance, emit one-time `SIM_STALL` and freeze
    - emit `SIM_RESUMED` when progression resumes
  - Incident events are written to run events and ops NDJSON log

### Farms-only execution + anti-scalp gates (v1.7.0)
- `engine_py/core/state.py`
  - Farm registry expanded with deterministic gate/budget fields:
    - `daily_trade_budget`, `budget_remaining`, `trades_today`
    - `min_hold_min`, `cooldown_min`
    - `pending_target_exposure`, `confirm_counter`, `last_gate_reason`
    - `next_allowed_trade_ts`, per-farm cost/turnover accumulators
  - Runtime state fields for budget reset + venture quarantine lifecycle
- `engine_py/farms/gates.py` (+ `engine_py/farms/__init__.py`)
  - Added `apply_trade_gates(...) -> (new_target, reason_code)` with reasons:
    - `OK`, `BUDGET_EXHAUSTED`, `BELOW_HYSTERESIS`, `CONFIRM_NOT_MET`
    - `MIN_HOLD_ACTIVE`, `COOLDOWN_ACTIVE`, `DATA_DEGRADED_CLAMP`, `EXEC_FROZEN`
- `engine_py/core/simcore.py`
  - Enforces farms-only order routing (`farm_id` required for all intents)
  - Integrates gate module before any order intent routing
  - Daily UTC budget reset with `FARM_BUDGET_RESET` events
  - `FARM_BUDGET_EXHAUSTED` and sparse `FARM_GATE_BLOCKED` emission
  - State-level trade counter invariant enforcement:
    - `trade_count == number of FARM_FILL events`
  - Tick payload now includes:
    - state trades/day
    - per-farm trades/day
    - per-farm budget remaining
    - per-farm turnover/day
    - venture quarantine active flag
  - Venture quarantine:
    - triggers on DD/vol threshold breach
    - emits `VENTURE_QUARANTINED`
    - clamps venture weight to quarantine target for N generations
    - emits `VENTURE_UNQUARANTINED` on release
- `engine_py/execution/router.py`
  - Fill application decrements per-farm budget on executed fills only
  - Per-farm trade/cost counters updated on fill (stable trade semantics)
- `engine_py/risk/metrics.py`
  - Added helper metrics for trades/day and per-farm turnover/day

### Operator truth layer + council lite (v1.8.0)
- `engine_py/core/state.py`
  - Added dual-curve and score fields:
    - `nav_total`, `food_total`
    - `nav_core`, `nav_adaptive`, `nav_venture`
    - `food_security_index`
    - `go_score_current`, `go_score_rolling_7d`, `go_score_components`
    - `council_last_summary`, `council_last_day`
- `engine_py/scoring/state_score.py`
  - Added deterministic Go Score function (`compute_go_score`) with 0..100 output and weighted components:
    - Calmar 25%, Sharpe 20%, low-vol stability 20%, low-MDD 20%, low-turnover 10%, robustness 5%
  - Supports calibration safe-range normalization fallback
- `engine_py/core/simcore.py`
  - Maintains always-on dual curves from farm NAV aggregation + food reserve
  - Emits curve/score fields on `tick.close`
  - Writes step/day metrics artifacts when `artifact_dir` is provided:
    - `metrics_step.csv`
    - `metrics_day.csv`
  - Council Meeting Lite trigger moved to deterministic UTC day boundary
  - Daily council inputs include NAV/Food/risk/turnover/drag/incidents/quarantine counts
  - Writes daily minutes artifacts:
    - `council/minutes_YYYY-MM-DD.md`
    - `council/minutes_YYYY-MM-DD.json`
  - Advisory-only default (`COUNCIL_AUTOPILOT=0`), bounded recommendations:
    - risk aversion +/- 1 step
    - venture weight within [2%, 8%]
    - trade budgets tighten-only in this phase
- `engine_py/council/council.py`
  - Added `daily_meeting_lite(...)` deterministic bounded council logic
- `engine_py/export/smoke_artifacts.py`
  - Engine export now includes council directory + metrics files in artifact manifest
- `engine_py/export/validate.py` and `protocol/schemas/manifest.schema.json`
  - Validation/schema support for optional:
    - `metrics_step_file`, `metrics_day_file`, `council_dir`
- `engine_py/control_plane.py`
  - `/status` now includes truth-layer fields from latest runtime tick:
    - `nav_total`, `food_total`
    - `go_score_current`, `go_score_rolling_7d`
    - `turnover_today`, `fee_drag_today`, `slippage_drag_today`
    - `council_summary`

### Deterministic policy engine + council suggestions (v1.9.0)
- `engine_py/policy/policy_engine.py`
  - Added `PolicyVector`, `PolicyConfig`, `DerivedFarmLimits`
  - Deterministic bounded `choose_policy(...)` with:
    - constrained candidate generation
    - utility + inertia scoring
    - deterministic lexicographic tie-break
  - Added exact risk-aversion-to-farm-limits mapping table (`rho=0..4`)
- `engine_py/council/council_policy_suggest.py`
  - Deterministic advisory policy suggestions from daily metrics/incidents
  - Rule codes:
    - `DD_BREACH`, `TURNOVER_HIGH`, `FEE_DRAG_HIGH`, `FOOD_SECURITY_LOW`, `DATA_DEGRADED`
  - Suggestions clamped to per-generation max delta constraints
- `engine_py/core/simcore.py`
  - Generation-boundary policy update:
    - computes recent metrics + ROI estimate state
    - calls deterministic policy engine
    - applies derived farm limits (exposure caps, core trades/day, hysteresis)
  - Emits `POLICY_SET` events with reason text and full policy payload
  - Persists policy snapshots:
    - `policy_decision_YYYY-MM-DD_<gen>_policy_engine.json`
    - `policy_decision_YYYY-MM-DD_<gen>_council.json`
  - Council daily loop now writes bounded policy suggestions and advisory summary
- `protocol/schemas/policy_decision.schema.json`
  - Added schema for policy decision artifacts
- `protocol/schemas/policy_decision.schema.json` (v1.9.1 tightening)
  - Updated to strict required structure:
    - `schema_version=1.0`
    - `run_id`, `state_id`, `sim_day`, `generation_index`, `sim_ts_iso`
    - `policy`, `constraints`, `reasons`, optional `notes`
  - Enforced reason enum set and strict `additionalProperties=false`
  - Enforced policy budget shape (`0..0.4`, `multipleOf 0.05`, sum constraints)
- `engine_py/export/validate.py` + `protocol/schemas/manifest.schema.json`
  - Validator/manifest integration for `policy_decisions_dir`
- `engine_py/control_plane.py`
  - `/status.policy_runtime` added for UI-safe policy field display
- `unity_client/Assets/Scripts/Presenters/HudPresenter.cs`
  - Added plain-text policy formatting helpers:
    - tax, budget split, risk posture, venture cap, reason bullets
- `engine_py/policy/preset_library.py` (v1.9.2)
  - Added deterministic preset library loader/validator
  - Validates presets against `protocol/schemas/policy_preset.schema.json`
  - Provides `load_policy_presets`, `get_policy_preset`, `list_policy_preset_ids`
- `engine_py/policy/presets/*.json` + `engine_py/policy/presets/README.md` (v1.9.2)
  - Imported preset set:
    - `BALANCED`, `CONSERVATIVE`, `GROWTH`, `INNOVATION`
    - `ENFORCEMENT`, `ROBOTOCRACY`, `OPEN_DOORS`, `HARD_BORDERS`
- `engine_py/core/simcore.py` (v1.9.2)
  - Bootstrap support for `POLICY_PRESET_ID` (+ optional `POLICY_PRESET_DIR`)
  - Preset policies are coerced into bounded engine policy space deterministically
- `engine_py/core/simcore.py` (v1.9.3)
  - Policy runtime now derives non-core farm trade budgets from core risk budget unless explicitly overridden:
    - `adaptive=min(core+2, 8)`
    - `venture=min(core+6, 10)`
- `docs/policy/policy_preset_derived_limits.csv` + `docs/policy/policy_preset_derived_limits.md` (v1.9.3)
  - Imported preset-to-derived-limits reference tables
- `tests/test_policy_preset_derived_limits.py` (v1.9.3)
  - Verifies preset rows match deterministic engine mapping + suggested budget formulas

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
  - Assert feed quality + heartbeat fields and dynamic configured symbol
  - Runtime anti-scalp smoke: 1-day high-churn policy run stays within farm daily budget bounds
  - Added 2-day integration smoke for:
    - NAV/Food curve artifact creation
    - Go Score availability
    - daily council minutes artifacts for two consecutive days
  - Chaos gate supports sidecar kill/restart assertion (`RUN_CHAOS_LIVE=1`)
  - Runtime status check now includes policy runtime fields
- `scripts/validate_runtime_config.py`
  - Enforces runtime policy consistency, including `BTC` vs stablecoin symbol constraint

### Unity/UX minimal updates
- `unity_client/Assets/Scripts/Presenters/HudPresenter.cs`
  - Added formatter helpers for:
    - feed quality + freeze/degraded banners
    - state trades today
    - per-farm budgets
    - venture quarantine badge
    - farm inspector summary row (NAV/exposure/trades/budget/next trade/gate reason)
    - NAV/Food sparkline text
    - Go Score + traffic-light label
    - turnover + drag line
    - council summary line
- `unity_client/Assets/Scripts/TraderHudPresenter.cs`
  - Default HUD text reflects market-data-only + local paper + farms-only + go-score posture

## 4) New/Updated Tests
- `tests/test_binance_signing.py` (policy blocking of private endpoint paths)
- `tests/test_runtime_policy_config.py`
- `tests/test_symbol_policy.py`
- `tests/test_paper_execution_realism.py`
- `tests/test_binance_sidecar.py` (self-check market-data-only semantics)
- `tests/test_control_plane_state.py` (new status fields + stale/recovery incident behavior)
- `tests/test_feed_state_machine.py`
- `tests/test_engine_degraded_clamps.py`
- `tests/test_sidecar_restart_detection.py`
- `tests/test_feed_gate_freezes_step.py`
- `tests/test_feed_recovery_resumes.py`
- `tests/test_stall_watchdog.py`
- `tests/test_farm_budget_reset.py`
- `tests/test_trade_budget_enforced.py`
- `tests/test_hysteresis_confirm_steps.py`
- `tests/test_min_hold_cooldown.py`
- `tests/test_trade_count_matches_fills.py`
- `tests/test_venture_quarantine.py`
- `tests/test_dual_curves_computation.py`
- `tests/test_go_score_math.py`
- `tests/test_council_daily_trigger.py`
- `tests/test_policy_bounds.py`
- `tests/test_policy_determinism.py`
- `tests/test_farm_limits_mapping.py`
- `tests/test_council_suggestions_bounded.py`
- `tests/test_policy_event_written.py`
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
- `docs/ops/MODE_SWITCH.md`
- `docs/AI_POLICY_SYSTEM.md`
- `docs/ops/COUNCIL.md`

## 6) Verified Commands (current pass)
```bash
make test
make smoke_replay
make calibrate_exec
make runtime_tests
make runtime_chaos
make verify_all
# optional strict chaos kill/restart gate
RUN_CHAOS_LIVE=1 make runtime_chaos
```

## 7) Remaining Work Candidates
1. Wire live Binance WS liveness telemetry directly into engine runtime loop in deployed process orchestration (beyond current control-plane gating).
2. Extend local-paper model with queue position / partial-fill simulation if needed.
3. Keep broker execution disabled until explicit policy flip and dedicated hardening pass.

## 8) Continuation Rule
- After each commit, update this document with new scope, validation, and next actions.
