#!/usr/bin/env bash
set -euo pipefail

make smoke_replay
.venv/bin/python -m engine_py.export.validate outputs/smoke_replay
python3 scripts/unity_smoke_render.py
python3 scripts/check_unity_no_raw_json.py
python3 scripts/ops.py pause --reason "smoke"
python3 scripts/ops.py resume
.venv/bin/python -m sidecars.email.app --since 24h --out outputs/smoke_replay/digest.json
.venv/bin/python -m sidecars.ibkr.app --paper-test
echo "e2e_smoke_ok"
