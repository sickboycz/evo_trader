# Drift Weather Reference Profiles (v2.2)

## Purpose
Runtime drift gating now compares current market weather against persisted calibration reference profiles.

## Profile artifacts
For each mode (`btc_only`, `btc_eth`, `curated_small`, `curated_medium`):
- `outputs/calibration/drift/reference_profiles/<mode_id>/<profile_id>.json`
- `outputs/calibration/drift/reference_profiles/<mode_id>/<profile_id>.md`
- `outputs/calibration/drift/reference_profiles/index.json`

Each profile includes:
- `mode_id`
- `dataset_hash`
- `calibration_id`
- `reference_window`
- baseline regime distributions
- baseline feature histograms (PSI bins)
- baseline correlation matrix
- baseline volatility stats
- baseline reference returns per symbol

## Build flow
1. Run calibration batch:
   - `make calibrate_batch`
2. Or rebuild profile catalog directly:
   - `make build_reference_profiles`

`run_exec_calibration_multi(...)` writes `reference_profiles_by_mode` into calibration outputs and upserts profile entries in the catalog.

## Runtime selection rules
Engine selects profile deterministically by:
1. `mode_id` exact match
2. curated symbols signature match when available
3. `dataset_hash` exact match preferred
4. fallback to most recent catalog entry for that mode/signature
5. deterministic tie-break by catalog order + profile id

## Runtime outputs
Daily drift report now includes:
- `reference_profile_id`
- `reference_profile_hash`
- `reference_mode_id`
- `reference_dataset_hash`

Control-plane `/status` mirrors these fields for UI binders.

## Operational checks
- Verify profile catalog exists: `outputs/calibration/drift/reference_profiles/index.json`
- Verify daily report contains reference id/hash.
- If reference mismatch is suspected, set `DRIFT_DATASET_HASH` explicitly to force preferred matching.
