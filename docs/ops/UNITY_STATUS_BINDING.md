# Unity Status Binding (v2.2)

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

## Components
- `unity_client/Assets/Scripts/UI/Status/StatusModel.cs`
- `unity_client/Assets/Scripts/UI/Status/StatusPoller.cs`
- `unity_client/Assets/Scripts/UI/Status/DriftPanelBinder.cs`
- `unity_client/Assets/Scripts/UI/Status/FarmsPanelBinder.cs`
- `unity_client/Assets/Scripts/UI/Status/SettlementsPanelBinder.cs`
- `unity_client/Assets/Scripts/UI/Status/PolicyPanelBinder.cs`
- `unity_client/Assets/Scripts/UI/Status/CalibrationPanelBinder.cs`

## UI state rules
- If no fresh status update for `staleAfterSeconds`: show `STALE UI DATA`.
- If `execution_frozen=true`: show freeze banner and disable advance actions in scene wiring.
- If drift is RED: show warning badge and panel explanation.
- If symbol is disabled: render it with plain-text reason from `symbol_feed_states[].reason`.

## No-JSON guarantee
- Presenter/binder text must be human-readable only.
- CI/dev checks:
  - `scripts/check_unity_no_raw_json.py`
  - `scripts/unity_status_smoke.py`
  - fixture samples in `unity_client/Assets/Fixtures/status_samples/*.json`

## Smoke
- `make unity_status_smoke`
