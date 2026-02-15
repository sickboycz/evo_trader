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

## Dataset hash plumbing (v2.3)
Run metadata now tracks canonical provenance hashes:
- `market_cache_hash`
- `replay_segment_hash`
- `dataset_hash`
- `drift_reference_dataset_hash`
- `symbol_signature`
- `bar_alignment_policy`
- `gap_policy`

Engine reads optional orchestrator metadata from:
- `outputs/ops/orchestrator_metadata.json` (or `ORCHESTRATOR_METADATA_PATH`)

Expected metadata keys:
- `market_cache_hash`
- `replay_segment_hash` (optional)
- `dataset_hash` (optional fallback)
- `symbol_signature`
- `timeframe`
- `bar_alignment` / `bar_alignment_policy`
- `gap_policy`
- `calibration_id`
- `cache_location`
- `build_timestamp`

## Runtime selection rules
Reference profile selection is deterministic and uses this priority:
1. exact `mode_id` + exact `symbols_signature` + exact `dataset_hash`
2. exact `mode_id` + exact `symbols_signature` (latest)
3. exact `mode_id` (latest)

Tie-breakers:
- descending `catalog_order`
- ascending `profile_id`

## Runtime outputs
Daily drift report now includes:
- `reference_profile_id`
- `reference_profile_hash`
- `reference_mode_id`
- `reference_dataset_hash`

Control-plane `/status` mirrors these fields for UI binders, and `run_meta.json` persists dataset hash provenance.

## Operational checks
- Verify profile catalog exists: `outputs/calibration/drift/reference_profiles/index.json`
- Verify daily report contains reference id/hash.
- If reference mismatch is suspected, set `DRIFT_DATASET_HASH` explicitly to force preferred matching.
