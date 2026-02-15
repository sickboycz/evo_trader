# ChatGPT Continuation Report
Version: 2.3.0
Date: 2026-02-15

## 1) Current State
- Branch: `main`
- Baseline before this patch: `v2.2.0`
- Focus delivered: Unity prefab/scene wiring + CI playmode gate scaffold, drift dataset-hash provenance plumbing from orchestrator metadata, `/status` schema validation, and WS soak trend dashboard with regression gate.

## 2) Policy Locked In
- `VENUE_MODE=market_data_only`
- `EXECUTION_MODE=local_paper`
- `LIVE_TRADING_ENABLED=0`
- `BINANCE_MARKETDATA_ONLY=1`
- No Binance private endpoints, no orders, no brokers.

## 3) v2.3 Scope Delivered

### A) Unity StatusDashboard wiring + playmode gate scaffold
- Added controller-driven status dispatch path:
  - `unity_client/Assets/Scripts/UI/Status/StatusDashboardController.cs`
  - `unity_client/Assets/Scripts/UI/Status/IStatusPanelBinder.cs`
  - `unity_client/Assets/Scripts/UI/Status/StatusHudBinder.cs`
- Updated panel binders to support controller push binding:
  - `DriftPanelBinder.cs`
  - `FarmsPanelBinder.cs`
  - `SettlementsPanelBinder.cs`
  - `PolicyPanelBinder.cs`
  - `CalibrationPanelBinder.cs`
- Added dashboard assets:
  - `unity_client/Assets/Scenes/StatusDashboard.unity`
  - `unity_client/Assets/Prefabs/StatusPanels/*.prefab`
- Added deterministic fixture resources for runtime/playmode:
  - `unity_client/Assets/Resources/status_samples/status_healthy.txt`
  - `unity_client/Assets/Resources/status_samples/status_stale.txt`
- Added playmode test scaffold:
  - `unity_client/Assets/Tests/PlayMode/StatusDashboardPlayModeTests.cs`
- Added CI-facing playmode command:
  - `scripts/unity_playmode_ci.py`
  - `make unity_playmode_tests`
  - CI workflow now runs `make unity_playmode_tests`.

### B) Drift dataset-hash provenance plumbing
- `engine_py/core/simcore.py`
  - reads `outputs/ops/orchestrator_metadata.json` (or `ORCHESTRATOR_METADATA_PATH`)
  - dataset hash preference: env override -> orchestrator (`market_cache_hash`, then `replay_segment_hash`, then `dataset_hash`) -> deterministic fallback
  - writes run metadata snapshot including:
    - `market_cache_hash`
    - `replay_segment_hash`
    - `dataset_hash`
    - `drift_reference_dataset_hash`
    - `symbol_signature`
    - `bar_alignment_policy`
    - `gap_policy`
    - `orchestrator_metadata_path`
- `engine_py/export/smoke_artifacts.py`
  - mirrors orchestrator metadata fields into `run_meta.json`.
- `engine_py/drift/reference_profiles.py`
  - enforced deterministic selection priority:
    1. mode + symbol signature + dataset hash
    2. mode + symbol signature latest
    3. mode latest

### C) Status contract + typed rows stability
- Added schema:
  - `protocol/schemas/status.schema.json`
- `scripts/runtime_tests.py` now validates control-plane `/status` against schema.
- Added typed-row stability tests to guard list/object shape and prevent JSON dump strings in typed rows.

### D) WS soak history/trend/regression gate
- Added history archiver:
  - `scripts/ws_soak_history.py`
  - writes `outputs/ops/ws_soak_history/ws_soak_YYYYMMDD_HHMMSS.json`
  - appends `outputs/ops/ws_soak_index.json`
- Added trend + gate:
  - `scripts/ws_soak_trend.py`
  - writes:
    - `outputs/ops/ws_soak_trend.md`
    - `outputs/ops/ws_soak_trend.json`
    - `outputs/ops/ws_soak_trend.csv`
  - computes reconnect/staleness/gaps/health-state trends
  - emits `WS_SLO_REGRESSION` to ops events on regression
  - `--gate` returns non-zero when regression detected
- Updated make targets:
  - `ws_soak` archives history after soak run
  - `ws_soak_trend`
  - `ws_soak_gate` (guarded by `RUN_LIVE_TESTS=1`)
- Extended soak report payload with additional trend metrics in:
  - `tests_runtime/test_binance_multisymbol_soak.py`

### E) Unity no-raw-JSON hardening
- `scripts/check_unity_no_raw_json.py`
  - now scans scripts + prefab/scene/playmode files + rendered text artifacts
  - keeps audit utility file exempt from false-positive regex self-matches.
- `scripts/unity_status_smoke.py`
  - now verifies required StatusDashboard scene/prefab/playmode assets exist.

## 4) New/Updated Tests
- Added:
  - `tests/test_dataset_hash_priority_selection.py`
  - `tests/test_reference_profile_selection_deterministic_with_hashes.py`
  - `tests/test_orchestrator_metadata_written_to_run_meta.py`
  - `tests/test_status_schema_contract.py`
  - `tests/test_status_typed_rows.py`
  - `tests/test_ws_soak_trend.py`
- Updated:
  - `tests_runtime/test_binance_multisymbol_soak.py`
  - existing Unity smoke/no-json tests still pass.

## 5) Docs Updated
- `docs/ops/UNITY_STATUS_BINDING.md`
- `docs/ops/DRIFT_WEATHER.md`
- `docs/ops/DATA_OUTAGE.md`
- `docs/CHATGPT_CONTINUATION_REPORT.md`

## 6) Commands
Required:
```bash
make test
make runtime_tests
make runtime_chaos
make verify_all
```
Additional:
```bash
make unity_playmode_tests
make ws_soak_trend
```
Optional guarded:
```bash
RUN_LIVE_TESTS=1 make ws_soak
RUN_LIVE_TESTS=1 make ws_soak_gate
```

## 7) Remaining Work Candidates
1. Wire real Unity editor-authored prefab serialized references and full scene layout (current repo uses placeholder YAML assets).
2. Enable true Unity headless `-runTests` in CI with managed Unity executable/license runtime.
3. Add long-horizon ws soak baselining over larger history windows in production ops.

## 8) Continuation Rule
- After each commit, update this report with scope, validation, and next actions.
