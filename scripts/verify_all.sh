#!/usr/bin/env bash
set -euo pipefail

make test
make smoke_replay
make check_charters
make calibration
make smoke_unity
make lint_unity
make smoke_e2e
make runtime_tests

echo "verify_all_ok"
