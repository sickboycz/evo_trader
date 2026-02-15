SHELL := /bin/bash
PYTHON ?= $(shell command -v python3.11 2>/dev/null || command -v python3)
VENV ?= .venv
PY := $(VENV)/bin/python
PIP := $(VENV)/bin/pip

.PHONY: bootstrap test smoke_replay check_charters check_config check_config_full secret_hygiene smoke_unity lint_unity calibration calibrate_exec calibrate_batch build_reference_profiles unity_status_smoke unity_playmode_tests unity_tests_headless unity_build_assets unity_ci_prebuild smoke_e2e runtime_tests runtime_chaos ws_soak ws_soak_trend ws_soak_gate ws_baseline_7d ws_baseline_30d ws_soak_gate_7d soak_runtime verify_all clean

$(VENV)/bin/activate:
	$(PYTHON) -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)'
	$(PYTHON) -m venv $(VENV)
	$(PIP) install --upgrade pip
	$(PIP) install -e ".[dev]"

bootstrap: $(VENV)/bin/activate

test: bootstrap
	$(PY) -m pytest

smoke_replay: bootstrap
	$(PY) -m engine_py.smoke_replay --out outputs/smoke_replay
	$(PY) -m engine_py.export.validate outputs/smoke_replay

check_charters: bootstrap
	$(PY) scripts/check_charters.py

check_config: bootstrap
	$(PY) scripts/validate_runtime_config.py --env-file config/runtime.env --profile binance-only

check_config_full: bootstrap
	$(PY) scripts/validate_runtime_config.py --env-file config/runtime.env --profile full

secret_hygiene: bootstrap
	$(PY) scripts/check_secret_hygiene.py

smoke_unity: bootstrap
	$(PY) scripts/unity_smoke_render.py

lint_unity: bootstrap
	$(PY) scripts/check_unity_no_raw_json.py

calibration: bootstrap
	$(PY) -m engine_py.calibration.run_sweep --out outputs/calibration/calibration_summary.json

calibrate_exec: bootstrap
	$(PY) -m engine_py.calibration.exec_calibrate --out outputs/calibration/exec_calibration_summary.json

calibrate_batch: bootstrap
	$(PY) scripts/calibration_batch_v21.py --out-dir outputs/calibration

build_reference_profiles: bootstrap
	$(PY) scripts/build_reference_profiles.py --out-dir outputs/calibration

unity_status_smoke: bootstrap
	$(PY) scripts/unity_status_smoke.py

unity_playmode_tests: bootstrap
	$(PY) scripts/unity_playmode_ci.py

unity_build_assets:
	./scripts/unity_build_assets.sh

unity_ci_prebuild:
	./scripts/unity_ci_prebuild.sh

unity_tests_headless:
	./scripts/unity_headless_tests.sh

smoke_e2e: bootstrap
	./scripts/e2e_smoke.sh

runtime_tests: bootstrap
	./scripts/runtime_tests.sh

runtime_chaos: bootstrap
	./scripts/runtime_chaos_tests.sh

ws_soak: bootstrap
	@if [[ "$${RUN_LIVE_TESTS:-0}" == "1" ]]; then \
		$(PY) -m pytest -q tests_runtime/test_binance_multisymbol_soak.py ; \
		$(PY) scripts/ws_soak_history.py --report outputs/ops/ws_soak_report.json --out-dir outputs/ops ; \
	else \
		echo "ws_soak_skipped RUN_LIVE_TESTS=0"; \
	fi

ws_soak_trend: bootstrap
	$(PY) scripts/ws_soak_trend.py --out-dir outputs/ops

ws_soak_gate: bootstrap
	@if [[ "$${RUN_LIVE_TESTS:-0}" == "1" ]]; then \
		$(PY) scripts/ws_soak_trend.py --out-dir outputs/ops --gate ; \
	else \
		echo "ws_soak_gate_skipped RUN_LIVE_TESTS=0"; \
	fi

ws_baseline_7d: bootstrap
	@if [[ "$${RUN_LIVE_TESTS:-0}" == "1" ]]; then \
		$(PY) scripts/ws_soak_baseline.py --out-dir outputs/ops --window 7d ; \
	else \
		echo "ws_baseline_7d_skipped RUN_LIVE_TESTS=0"; \
	fi

ws_baseline_30d: bootstrap
	@if [[ "$${RUN_LIVE_TESTS:-0}" == "1" ]]; then \
		$(PY) scripts/ws_soak_baseline.py --out-dir outputs/ops --window 30d ; \
	else \
		echo "ws_baseline_30d_skipped RUN_LIVE_TESTS=0"; \
	fi

ws_soak_gate_7d: bootstrap
	@if [[ "$${RUN_LIVE_TESTS:-0}" == "1" ]]; then \
		$(PY) scripts/ws_soak_baseline.py --out-dir outputs/ops --window 7d ; \
		$(PY) scripts/ws_soak_trend.py --out-dir outputs/ops --gate ; \
	else \
		echo "ws_soak_gate_7d_skipped RUN_LIVE_TESTS=0"; \
	fi

soak_runtime: bootstrap
	./scripts/verify_soak.sh

verify_all: bootstrap
	./scripts/verify_all.sh

clean:
	rm -rf $(VENV) outputs .pytest_cache
