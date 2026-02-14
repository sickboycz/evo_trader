# Implementation Status
Version: 1.0.0

## Summary
This repository has implemented Prompt 00 through Prompt 16 with deterministic replay-first behavior and runtime-tested sidecar/control-plane integrations.

Validation baseline (latest local run):
- `make verify_all` -> PASS
- `make check_charters` -> PASS
- `make runtime_chaos` -> PASS

## Prompt Completion Matrix
- Prompt 00: Complete
  - Charter docs exist and include version headers.
  - CI charter gate implemented in `.github/workflows/charter-check.yml`.
- Prompt 01: Complete
  - Repo scaffold and operational `Makefile` bootstrap/test/smoke targets.
- Prompt 02: Complete
  - Event sourcing schemas in `protocol/schemas/*.json`, validator in `engine_py/export/validate.py`.
- Prompt 03: Complete
  - Deterministic core in `engine_py/core/state.py` and `engine_py/core/simcore.py`.
- Prompt 04: Complete
  - Binance replay layer in `engine_py/market/binance_replay.py`.
- Prompt 05: Complete
  - Execution router and fill model in `engine_py/execution/router.py`, `engine_py/execution/fill_models.py`.
- Prompt 06: Complete
  - Civ settlement/job fields included in state and frame outputs.
- Prompt 07: Complete
  - Risk metrics and scoring in `engine_py/risk/metrics.py`, `engine_py/scoring/state_score.py`.
- Prompt 08: Complete
  - Council engine and offline RAG in `engine_py/council/council.py`, `engine_py/council/rag_store.py`.
- Prompt 09: Complete
  - Email ingest CLI in `sidecars/email/ingest.py`.
- Prompt 10: Complete
  - Discord control-plane bot in `sidecars/discord/bot.py`.
  - Integrated smoke coverage via `scripts/discord_smoke.py` (started from e2e runner).
- Runtime integration hardening: Complete
  - Control-plane returns computed status/forecast/checklist/ask responses from live artifacts and ops state.
  - Binance sidecar provides deterministic stream and live WebSocket mode (`--mode ws`) with reconnect handling.
  - Runtime process-level tests in `scripts/runtime_tests.py`.
  - Restart/failure resilience checks in `scripts/runtime_chaos_tests.py`.
- Prompt 11: Complete
  - Unity skeleton scenes and data source interfaces under `unity_client/Assets/`.
- Prompt 12: Complete
  - Presenter/UI scaffolds and no-raw-JSON guard in `scripts/check_unity_no_raw_json.py`.
- Prompt 13: Complete
  - Drift metrics and go-live gate in `engine_py/drift/metrics.py`, report artifact generation.
- Prompt 14: Complete
  - Calibration sweep runner in `engine_py/calibration/run_sweep.py`.
- Prompt 15: Complete
  - IBKR paper-first adapter skeleton in `sidecars/ibkr/adapter.py`.
- Prompt 16: Complete
  - Ops runbooks in `docs/ops/` and ops helper in `scripts/ops.py`.

## Verification Commands
```bash
make verify_all
```

Equivalent sequence:
```bash
make test
make smoke_replay
python -m engine_py.export.validate outputs/smoke_replay
make check_charters
make calibration
make smoke_unity
make lint_unity
make smoke_e2e
make runtime_tests
make runtime_chaos
```

## Git State Milestones
- `v1.1-patch-applied`
- `milestone-prompt-08`
- `milestone-prompt-12`
- `milestone-prompt-16`

Feature branches available:
- `feature/prompt-03-core` through `feature/prompt-16-ops`
