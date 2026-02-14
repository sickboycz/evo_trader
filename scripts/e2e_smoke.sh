#!/usr/bin/env bash
set -euo pipefail

make smoke_replay
.venv/bin/python -m engine_py.export.validate outputs/smoke_replay
.venv/bin/python scripts/unity_smoke_render.py
.venv/bin/python scripts/check_unity_no_raw_json.py
.venv/bin/python scripts/ops.py pause --reason "smoke"
.venv/bin/python scripts/ops.py resume
.venv/bin/python -m sidecars.email.app --since 24h --out outputs/smoke_replay/digest.json
.venv/bin/python -m sidecars.ibkr.app --paper-test
.venv/bin/python scripts/discord_smoke.py
echo "e2e_smoke_ok"
