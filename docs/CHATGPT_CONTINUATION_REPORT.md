# ChatGPT Continuation Report
Version: 2.1.0
Date: 2026-02-14

## 1) Current State
- Branch: `main`
- Baseline before this patch: `7c0863b`
- Focus delivered: curated universe expansion, multi-symbol drift gate v2, symbol-level stale handling, Unity deep presenter panels, policy preset runtime display wiring, and calibration batch artifacts

## 2) Policy Locked In (This Cycle)
- `VENUE_MODE=market_data_only`
- `EXECUTION_MODE=local_paper`
- `LIVE_TRADING_ENABLED=0`
- `BINANCE_MARKETDATA_ONLY=1`
- No Binance private endpoints, no orders, no brokers

## 3) v2.1 Scope Delivered

### Curated universe governance
- `engine_py/policy/symbols.py`
  - Added governed curated policy controls:
    - `DEFAULT_CURATED_BASE_ALLOWLIST`
    - `CURATED_POLICY_STRICT|PERMISSIVE`
    - `parse_allowlist(...)`
    - `validate_symbol_for_curated_policy(...)`
- `sidecars/binance/config.py`
  - Added env policy fields:
    - `base_allowlist`, `quote_allowlist`, `curated_policy`
  - Validation now enforces strict/permissive behavior with stablecoin quote constraints
- `scripts/validate_runtime_config.py`
  - Added validation for `BASE_ALLOWLIST`, `QUOTE_ALLOWLIST`, `CURATED_POLICY`
- `config/runtime.env.example`
  - Added:
    - `BASE_ALLOWLIST`
    - `QUOTE_ALLOWLIST`
    - `CURATED_POLICY`
    - `DEFAULT_PRESET`

### Deterministic active symbol selection
- `engine_py/core/simcore.py`
  - Deterministic active-set logic when `MAX_SYMBOLS < CURATED_SYMBOLS`:
    - core priority first (`BTC`, then unlocked `ETH`)
    - remaining slots selected via deterministic eligibility scoring from past-only OHLC-derived signals
      - realized volatility
      - range/friction
      - jump/tail frequency
  - Added `active_symbol_scores` surface in state/tick payload.

### Sidecar multi-stream + symbol-level status
- `sidecars/binance/app.py`
  - Added `MultiSymbolStream` wrapper with multi-symbol orchestration.
  - `--symbols` support with deterministic ordering.
  - `/status` now includes:
    - `symbols_available`
    - `symbol_status` (per-symbol feed data)
    - aggregate worst-case feed quality
  - `/next_bar` supports optional `?symbol=...`.
- `engine_py/control_plane.py`
  - Passes through symbol-level binance status fields.
  - Core-aware feed interpretation for status freeze semantics.

### Engine symbol-level stale behavior
- `engine_py/core/simcore.py`
  - Added symbol-level feed state tracking:
    - `symbol_feed_quality`, `disabled_symbols`
  - If core symbol stale/down (`BTC`/`ETH`) -> freeze.
  - If non-core stale/down -> disable symbol and emit:
    - `SYMBOL_DISABLED_STALE`
    - `SYMBOL_REENABLED` on recovery.

### Drift gate v2 (multi-symbol)
- `engine_py/drift/metrics.py`
  - Extended drift report to multi-symbol aggregate + per-symbol metrics:
    - per-symbol regime JSD
    - per-symbol PSI
    - vol-ratio penalty
    - correlation drift via matrix Frobenius distance
  - Deterministic normalized score:
    - `drift_score = w_jsd*jsd + w_psi*psi + w_corr*corr + w_vol_ratio*vol_ratio`
  - Added top contributors and per-symbol drift states.
- `engine_py/core/simcore.py`
  - Drift actions:
    - `DRIFT_RED_CORE`: defensive clamp, tighter risk, venture cap clamp
    - `DRIFT_RED_SYMBOL`: disable non-core symbol without freezing core path
    - `DRIFT_RECOVERED`: emitted on symbol/aggregate recovery
  - Daily drift artifacts now include per-symbol details and top contributors.

### Era mechanics (lightweight)
- `engine_py/core/simcore.py`
  - Added deterministic era fields:
    - `era_index`, `era_name`
  - Added day-level symbol coverage + non-red streak tracking.
  - Emits `ERA_SHIFT` to `OPTIMIZATION` when curated symbols are observed and drift is stable for required days.

### Policy preset wiring (runtime display)
- `engine_py/core/simcore.py`
  - `DEFAULT_PRESET` fallback integrated (if `POLICY_PRESET_ID` not set).
  - `policy_preset_name` surfaced into runtime state/tick payload.
  - `POLICY_SET` payload now includes `preset_name`.
- `engine_py/control_plane.py`
  - `/status.policy_runtime.preset_name` exposed for UI.

### Unity deep presenter layer (plain text only)
- `unity_client/Assets/Scripts/Presenters/HudPresenter.cs`
  - Added deep panel formatters:
    - Drift panel summary
    - Settlements/Admin panel summary
    - Farm panel row with symbol exposures and gate state
    - Policy panel summary (preset + reasons)
    - Calibration panel summary (safe universes + drift thresholds)
- `unity_client/Assets/Scripts/TraderHudPresenter.cs`
  - Updated default status string to include symbols/drift/settlement posture.
- `scripts/check_unity_no_raw_json.py`
  - Added stricter JSON-like string detection.

### Calibration batch runner (v2.1)
- `engine_py/calibration/exec_calibrate.py`
  - Multi-mode calibration now covers:
    - `btc_only`
    - `btc_eth`
    - `curated_list_small` (`BTC,ETH,SOL`)
    - `curated_list_medium` (`BTC,ETH,SOL,BNB,XRP`)
  - Added distributions and incident/drift stats in mode outputs.
  - Added new artifacts:
    - `recommended_drift_thresholds.json`
    - `safe_universes.json`
- `scripts/calibration_batch_v21.py`
  - Added dedicated batch runner wrapper.
- `Makefile`
  - Added `make calibrate_batch`.

### Schema and validation
- `protocol/schemas/policy_decision.schema.json`
  - Budget fields moved from `multipleOf` to explicit enum grid (stable validator behavior across toolchains).

## 4) New/Updated Tests
- Added:
  - `tests/test_curated_symbol_allowlist_strict.py`
  - `tests/test_active_symbol_selection_deterministic.py`
  - `tests/test_multisymbol_feed_quality_aggregation.py`
  - `tests/test_drift_multisymbol_deterministic.py`
  - `tests/test_symbol_drop_on_stale_noncore.py`
  - `tests/test_unity_presenters_no_json_strings.py`
- Updated:
  - `tests/test_binance_sidecar.py`
  - `tests/test_binance_signing.py`
  - `tests/test_runtime_policy_config.py`
  - `tests/test_drift_gate_behavior.py`
  - `scripts/runtime_tests.py` integration smoke coverage

## 5) Docs Updated
- `README.md`
- `config/runtime.env.example`
- `docs/ops/MODE_SWITCH.md`
- `docs/ops/EXECUTION_CALIBRATION.md`
- `docs/ops/DATA_OUTAGE.md`
- `docs/CHATGPT_CONTINUATION_REPORT.md`

## 6) Verified Commands (current pass)
```bash
make test
make runtime_tests
make runtime_chaos
make verify_all
```

## 7) Remaining Work Candidates
1. Add richer Unity scene wiring to bind deep panel presenter outputs directly to live control-plane payloads.
2. Add explicit persisted drift reference datasets per universe mode for stricter weather matching.
3. Extend sidecar live WS multi-stream resiliency testing with long-run reconnect churn and per-symbol fault injection.

## 8) Continuation Rule
- After each commit, update this report with scope, validation, and next actions.
