# ChatGPT Continuation Report
Version: 2.2.0
Date: 2026-02-15

## 1) Current State
- Branch: `main`
- Baseline before this patch: `v2.1.0` (see prior report)
- Focus delivered: strict drift reference profile persistence/selection, Unity live `/status` binding scaffolding, and sidecar multi-stream resiliency fault-injection coverage.

## 2) Policy Locked In
- `VENUE_MODE=market_data_only`
- `EXECUTION_MODE=local_paper`
- `LIVE_TRADING_ENABLED=0`
- `BINANCE_MARKETDATA_ONLY=1`
- No Binance private endpoints, no orders, no brokers.

## 3) v2.2 Scope Delivered

### A) Persisted Drift Reference Profiles
- Added `engine_py/drift/reference_profiles.py`:
  - deterministic profile builder/hash
  - profile markdown rendering
  - catalog upsert/load
  - deterministic profile selection (`mode_id`, symbol signature, dataset hash preferred, fallback to latest mode profile)
- `engine_py/calibration/exec_calibrate.py` now:
  - builds and stores reference profiles per calibrated mode
  - writes catalog under `outputs/calibration/drift/reference_profiles/index.json`
  - includes `reference_profiles_by_mode` in calibration payloads.
- `engine_py/core/simcore.py` now:
  - loads selected runtime reference profile
  - uses it for drift scoring (`compute_drift_report_against_profile`) when available
  - writes selected profile metadata into drift/day artifacts and tick payload.
- `engine_py/drift/metrics.py`:
  - added `compute_drift_report_against_profile(...)`.

### B) Control-plane + Status Contract Updates
- `engine_py/control_plane.py`:
  - improved core/non-core symbol aggregation for feed semantics (non-core stale degrades without forcing freeze)
  - exposes typed-friendly arrays:
    - `symbol_feed_states[]`
    - `drift_symbol_states_list[]`
    - `farm_budget_rows[]`
  - exposes drift reference fields:
    - `drift_reference_profile_id`
    - `drift_reference_profile_hash`
    - `drift_reference_mode_id`
    - `drift_reference_dataset_hash`
  - adds calibration summary payload (`safe_universes`, drift thresholds, profile mapping)
  - propagates sidecar `fault_inject` status in `binance` payload.

### C) Sidecar Fault Injection + Resiliency
- `sidecars/binance/app.py`:
  - added test-only fault injection options (guarded by `ALLOW_FAULT_INJECT=1`):
    - `drop_symbol=<SYM>`
    - `delay_ms=<N>`
    - `disconnect_every_s=<N>`
    - `corrupt_payload_rate=<p>`
  - fault state exposed in `/status.fault_inject`
  - per-symbol status reflects injected stale/down conditions.
- `scripts/runtime_chaos_tests.py`:
  - added non-core drop scenario (degrade/no freeze)
  - added core drop scenario (freeze within 2s)
  - keeps restart/recovery assertions.
- Added guarded soak test:
  - `tests_runtime/test_binance_multisymbol_soak.py`
  - writes `outputs/ops/ws_soak_report.json`.

### D) Unity Live Binding Scaffolding (Typed, No Raw JSON)
- Added typed runtime UI model/poller/binders:
  - `unity_client/Assets/Scripts/UI/Status/StatusModel.cs`
  - `unity_client/Assets/Scripts/UI/Status/StatusPoller.cs`
  - `unity_client/Assets/Scripts/UI/Status/DriftPanelBinder.cs`
  - `unity_client/Assets/Scripts/UI/Status/FarmsPanelBinder.cs`
  - `unity_client/Assets/Scripts/UI/Status/SettlementsPanelBinder.cs`
  - `unity_client/Assets/Scripts/UI/Status/PolicyPanelBinder.cs`
  - `unity_client/Assets/Scripts/UI/Status/CalibrationPanelBinder.cs`
- Added sample status fixtures:
  - `unity_client/Assets/Fixtures/status_samples/status_healthy.json`
  - `unity_client/Assets/Fixtures/status_samples/status_stale.json`
- Extended no-raw-json checks:
  - `scripts/check_unity_no_raw_json.py` scans presenters + status binders
  - added `scripts/unity_status_smoke.py` and unit test.

### E) Build/Command Surface
- `Makefile`:
  - added `build_reference_profiles`
  - added `unity_status_smoke`
  - added `ws_soak` (guarded by `RUN_LIVE_TESTS=1`)
- Added script:
  - `scripts/build_reference_profiles.py`

## 4) New/Updated Tests
- Added:
  - `tests/test_reference_profile_catalog_deterministic.py`
  - `tests/test_drift_uses_selected_profile.py`
  - `tests/test_profile_hash_stable.py`
  - `tests/test_unity_status_smoke.py`
  - `tests_runtime/test_binance_multisymbol_soak.py` (guarded)
- Updated:
  - `tests/test_binance_sidecar.py`
  - `tests/test_control_plane_state.py`
  - `scripts/runtime_tests.py`
  - `scripts/runtime_chaos_tests.py`

## 5) Docs Updated
- `docs/ops/DATA_OUTAGE.md`
- `docs/ops/EXECUTION_CALIBRATION.md`
- `docs/ops/MODE_SWITCH.md`
- `docs/ops/DRIFT_WEATHER.md` (new)
- `docs/ops/UNITY_STATUS_BINDING.md` (new)
- `docs/CHATGPT_CONTINUATION_REPORT.md`

## 6) Commands
Required:
```bash
make test
make runtime_tests
make runtime_chaos
make verify_all
```
Optional guarded:
```bash
RUN_LIVE_TESTS=1 make ws_soak
```

## 7) Remaining Work Candidates
1. Promote Unity binders from scaffolding to fully wired scene prefabs and add playmode assertions in CI.
2. Expand reference dataset-hash matching to explicit replay/market cache hashes from orchestrator metadata.
3. Add longer-duration ws soak SLO trend dashboards from `ws_soak_report.json` history.

## 8) Continuation Rule
- After each commit, update this report with scope, validation, and next actions.
