#!/usr/bin/env bash
set -euo pipefail

.venv/bin/python scripts/verify_soak.py --iterations 15 --cmd "make runtime_tests"
