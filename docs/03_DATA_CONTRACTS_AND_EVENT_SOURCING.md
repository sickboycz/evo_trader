# 03 Data Contracts and Event Sourcing

## Why event sourcing
- Reproducibility: state can be rebuilt from events + seed + config.
- Auditability: every decision has a trace.
- Unity streaming: UI can subscribe to event stream + deltas.

## Core artifacts
- run_meta.json (seed, config snapshot, versions)
- manifest.json (paths + chunk map + extras flags)
- frames_*.parquet (entities per step; keep minimal)
- events_*.parquet or events.jsonl (semantic sparse events)
- metrics_step_*.parquet, metrics_day_*.parquet, metrics_gen_*.parquet
- lookups: families, states, farms, strategies, projects, cultures, genomes
- validation_report.json
- hash_chain.jsonl (optional forensic chain)

## Entity IDs
Deterministic IDs:
- fam_000001
- vil_000001
- twn_000001
- cty_000001
- st_000001
- fed_000001
- un_000001
- farm_core_btc_st_000001
etc.

## Frame rows (Unity needs)
Do not dump raw JSON objects.
Frames include only:
- positions, energy, NAV, membership ids, role codes, “what they are doing now”
Large objects (strategies, cultures, genomes) go to lookup endpoints/files.

## Presenter layer requirement
Unity must never display raw JSON.
All code paths to UI go through Presenters that:
- map codes to plain text
- format numbers consistently
- show schema mismatch warnings explicitly

## Contracts versioning
- schema_version in every artifact
- GUI warns on mismatch (no silent defaults)

## Minimal required event types (subset)
- FARM_TRADE_OPEN/CLOSE, FARM_POSITION_UPDATE
- COUNCIL_MEETING, COUNCIL_DECISION
- POLICY_SET
- ERA_SHIFT
- PROJECT_STARTED/PROGRESSED/COMPLETED
- FAMILY_BORN, FAMILY_DIED
- SETTLEMENT_FORMED (village/town/city)
- STATE_FORMED, FEDERATION_FORMED, UNION_FORMED
- ADMISSION_APPLICATION_SUBMITTED/ACCEPTED/REJECTED
- PROBATION_STARTED/PASSED/FAILED
- AUSTERITY_STARTED, EMIGRATION_WAVE
- EXPLOIT_FLAGGED
