# Unity Status Binding (v2.4)

## Contract
Unity panels bind to control-plane `/status` at fixed cadence (default 2Hz).

Key fields consumed:
- feed: `feed_quality_state`, `execution_frozen`, `frozen_reason`, `staleness_s`
- symbols: `active_symbols`, `disabled_symbols`, `symbol_feed_states[]`
- drift: `drift_state`, `drift_score`, `drift_reason`, `drift_top_contributors[]`, `drift_symbol_states_list[]`
- farms: `trades_today`, `farm_budget_rows[]`, `venture_quarantine_active`
- settlements/admin: `settlements`, `admin`
- policy: `policy_runtime`
- calibration: `calibration`

## Editor-Authored Assets
Assets are generated/wired by:
- `unity_client/Assets/Editor/StatusDashboardBuilder.cs`
- menu: `EvoCiv/Build/Status Dashboard Assets`
- CLI: `scripts/unity_build_assets.sh` (`-executeMethod EvoCiv.Editor.StatusDashboardBuilder.BuildAll`)

Generated assets:
- Scene: `unity_client/Assets/Scenes/StatusDashboard.unity`
- Prefabs:
  - `unity_client/Assets/Prefabs/StatusPanels/StatusHud.prefab`
  - `unity_client/Assets/Prefabs/StatusPanels/DriftPanel.prefab`
  - `unity_client/Assets/Prefabs/StatusPanels/FarmsPanel.prefab`
  - `unity_client/Assets/Prefabs/StatusPanels/SettlementsPanel.prefab`
  - `unity_client/Assets/Prefabs/StatusPanels/PolicyPanel.prefab`
  - `unity_client/Assets/Prefabs/StatusPanels/CalibrationPanel.prefab`

All status prefabs include `StatusPrefabMarker` with version `v2.4`.

## Runtime Components
- Typed status model:
  - `unity_client/Assets/Scripts/Networking/StatusModels.cs`
- Poller:
  - `unity_client/Assets/Scripts/Networking/StatusPoller.cs`
- Dashboard dispatcher:
  - `unity_client/Assets/Scripts/UI/Status/StatusDashboardController.cs`
- Binder contract:
  - `unity_client/Assets/Scripts/UI/Status/IStatusPanelBinder.cs`
- Panel binders:
  - `unity_client/Assets/Scripts/UI/Status/DriftPanelBinder.cs`
  - `unity_client/Assets/Scripts/UI/Status/FarmsPanelBinder.cs`
  - `unity_client/Assets/Scripts/UI/Status/SettlementsPanelBinder.cs`
  - `unity_client/Assets/Scripts/UI/Status/PolicyPanelBinder.cs`
  - `unity_client/Assets/Scripts/UI/Status/CalibrationPanelBinder.cs`
  - `unity_client/Assets/Scripts/UI/Status/StatusHudBinder.cs`

## UI state rules
- If no fresh status update for `staleAfterSeconds`: show `STALE UI DATA`.
- If `execution_frozen=true`: show freeze banner and disable advance actions in scene wiring.
- If drift is RED: show warning badge and panel explanation.
- If symbol is disabled: render it with plain-text reason from `symbol_feed_states[].reason`.
- Binders are push-updated by controller; no runtime `FindObjectOfType`/hidden binder polling paths.

## Fixture Mode
`StatusDashboardController` supports deterministic fixture rendering:
- `STATUS_FIXTURE_MODE=1`
- `STATUS_FIXTURE_FILE=status_samples/status_healthy` (Resources path or file path)
- Editor fixture cycle key (optional): `F8`

Resources fixtures:
- `unity_client/Assets/Resources/status_samples/status_healthy.json`
- `unity_client/Assets/Resources/status_samples/status_degraded.json`
- `unity_client/Assets/Resources/status_samples/status_stale_frozen.json`
- `unity_client/Assets/Resources/status_samples/status_drift_symbol_disabled.json`
- `unity_client/Assets/Resources/status_samples/status_sidecar_restart.json`

## No-JSON guarantee
- Presenter/binder text must be human-readable only.
- CI/dev checks:
  - `scripts/check_unity_no_raw_json.py`
  - `scripts/unity_status_smoke.py`
  - `scripts/unity_playmode_ci.py`
  - fixture samples in `unity_client/Assets/Resources/status_samples/*.json`
  - playmode tests in `unity_client/Assets/Tests/PlayMode/StatusDashboardPlayModeTests.cs`
  - editmode wiring tests in `unity_client/Assets/Tests/EditMode/PrefabReferenceValidationTests.cs`

## Smoke
- `make unity_status_smoke`
- `make unity_playmode_tests`
- `make unity_tests_headless` (requires local Unity executable)
