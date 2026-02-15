# Unity Status Binding (v2.3)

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

## Scene + Prefabs
- Scene: `unity_client/Assets/Scenes/StatusDashboard.unity`
- Prefabs:
  - `unity_client/Assets/Prefabs/StatusPanels/StatusHud.prefab`
  - `unity_client/Assets/Prefabs/StatusPanels/DriftPanel.prefab`
  - `unity_client/Assets/Prefabs/StatusPanels/FarmsPanel.prefab`
  - `unity_client/Assets/Prefabs/StatusPanels/SettlementsPanel.prefab`
  - `unity_client/Assets/Prefabs/StatusPanels/PolicyPanel.prefab`
  - `unity_client/Assets/Prefabs/StatusPanels/CalibrationPanel.prefab`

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

## Fixture Mode
`StatusDashboardController` supports deterministic fixture rendering:
- `STATUS_FIXTURE_MODE=1`
- `STATUS_FIXTURE_FILE=unity_client/Assets/Fixtures/status_samples/status_healthy.json`

Resources fixtures are also supported (`unity_client/Assets/Resources/status_samples/*.txt`) for playmode execution.

## No-JSON guarantee
- Presenter/binder text must be human-readable only.
- CI/dev checks:
  - `scripts/check_unity_no_raw_json.py`
  - `scripts/unity_status_smoke.py`
  - `scripts/unity_playmode_ci.py`
  - fixture samples in `unity_client/Assets/Fixtures/status_samples/*.json`
  - playmode tests in `unity_client/Assets/Tests/PlayMode/StatusDashboardPlayModeTests.cs`

## Smoke
- `make unity_status_smoke`
- `make unity_playmode_tests`
