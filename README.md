# Unity EvoCiv Trader — Master Pack v1 (2026-02-14)

This pack is a **from-scratch** architecture + implementation playbook for a Unity-first rebuild of the EvoCryptoSocietySim / Crypto Hive concepts.

**What you get**
- `docs/` — architecture, math, science, governance, council, risk, calibration, go-live.
- `prompts/` — Codex/Cursor prompts to implement sequentially (one-by-one).
- `checklists/` — gate checks after each prompt.
- `anti_drift/` — drift detection + go-live safety documentation.
- `diagrams/` — Mermaid diagrams (paste into GitHub/Obsidian/Markdown viewer with Mermaid).
- `templates/` — council minutes, calibration plan, go-live report.

**Key design constraints**
- Determinism (same seed/config/dataset -> identical results)
- Farms trade; individuals do not (stable trade count)
- Dual equity: sim NAV vs food reserve
- Unity is a client; Python engine is authoritative
- Binance is market-data only in this cycle (public REST + WS)
- Execution is local paper-only in this cycle (no live trading)
- Brokers/venues run in sidecars (IBKR remains isolated for future phases)
- Backtest/calibration: Moodix only (no internet retrieval)
- Forward live: Moodix + local LLM with internet + Discord + daily email digest

Start at: `docs/00_INDEX.md` and `prompts/00_PROMPTS_INDEX.md`.

## Local Quickstart

### Prerequisites
- Python 3.11+
- macOS/Linux shell environment

### Setup
```bash
make bootstrap
```

### Credentials / Runtime Config
1. Edit `config/runtime.env` with your secrets and endpoints.
2. Keep runtime policy locked:
   - `VENUE_MODE=market_data_only`
   - `EXECUTION_MODE=local_paper`
   - `LIVE_TRADING_ENABLED=0`
   - `BINANCE_MARKETDATA_ONLY=1`
3. For multi-symbol phase, configure:
   - `UNIVERSE_MODE=btc_only|btc_eth|curated_list`
   - `CURATED_SYMBOLS` and `MAX_SYMBOLS`
   - `BASE_ALLOWLIST`, `QUOTE_ALLOWLIST`, `CURATED_POLICY=strict|permissive`
4. Validate config formatting/presence:
```bash
make check_config
```
For full-stack validation (email/discord/ibkr + binance):
```bash
make check_config_full
```

### Primary Validation Commands
```bash
make test
make smoke_replay
make check_charters
make calibration
make calibrate_exec
make smoke_unity
make lint_unity
make unity_playmode_tests
make smoke_e2e
make runtime_tests
make runtime_chaos
```

Or run everything:
```bash
make verify_all
```

## Unity CI and Headless Tests

Unity CI workflow:
- `.github/workflows/unity-tests.yml` (GameCI test runner, EditMode + PlayMode)

Required CI secrets:
- Preferred: `UNITY_LICENSE`
- Fallback: `UNITY_SERIAL`, `UNITY_USERNAME`, `UNITY_PASSWORD`

Local true headless Unity tests (if Unity is installed):
```bash
export UNITY_EXECUTABLE=/path/to/Unity
make unity_ci_prebuild
make unity_tests_headless
```

Regenerate dashboard assets from editor method:
```bash
make unity_build_assets
```

## Operational Entry Points
- Engine replay smoke: `python -m engine_py.smoke_replay --out outputs/smoke_replay`
- Artifact validator: `python -m engine_py.export.validate outputs/smoke_replay`
- Calibration runner: `python -m engine_py.calibration.run_sweep --out outputs/calibration/calibration_summary.json`
- Execution realism calibration: `python -m engine_py.calibration.exec_calibrate --out outputs/calibration/exec_calibration_summary.json`
- v2.1 calibration batch (curated universes): `python scripts/calibration_batch_v21.py --out-dir outputs/calibration`
- Control plane: `python -m engine_py.control_plane --port 8090 --artifact-dir outputs/smoke_replay`
- Control plane with explicit ops state file: `python -m engine_py.control_plane --port 8090 --artifact-dir outputs/smoke_replay --ops-state outputs/ops/state.json`
  - Endpoints: `GET /status /forecast /checklist /minutes /health`, `POST /pause /resume /switch-mode?mode=... /ask`
- Email sidecar: `python -m sidecars.email.app --since 24h --out outputs/smoke_replay/digest.json`
- Discord sidecar: `python -m sidecars.discord.app --control-plane http://127.0.0.1:8090 --mode forward --audit-out outputs/discord/audit.ndjson`
- Discord integration smoke: `python scripts/discord_smoke.py`
- IBKR sidecar paper check: `python -m sidecars.ibkr.app --paper-test`
- Binance sidecar runtime stream: `python -m sidecars.binance.app --serve --port 8011 --seed 7 --symbols BTCUSDT,ETHUSDT,SOLUSDT`
- Binance live WS mode: `python -m sidecars.binance.app --mode ws --serve --symbol BTCUSDT --interval 1m --port 8011`
- Binance self-check (market-data only, no API keys): `python -m sidecars.binance.app --mode ws --self-check --symbol BTCUSDT --interval 1m`
- Runtime chaos loop: `python scripts/runtime_chaos_tests.py --cycles 12`
- Runtime soak loop: `python scripts/verify_soak.py --iterations 15 --cmd "make runtime_tests"`

## Implementation Status
See `docs/IMPLEMENTATION_STATUS.md` for prompt-by-prompt completion and verification details.
