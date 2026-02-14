#!/usr/bin/env bash
set -euo pipefail

.venv/bin/python scripts/runtime_chaos_tests.py --cycles 12
