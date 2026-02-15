#!/usr/bin/env bash
set -euo pipefail

make test
make smoke_replay
make check_charters
make secret_hygiene
make calibration
make calibrate_exec
make smoke_unity
make unity_status_smoke
make unity_playmode_tests
make lint_unity
make smoke_e2e
make runtime_tests
make runtime_chaos

echo "verify_all_ok"
