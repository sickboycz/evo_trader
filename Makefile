SHELL := /bin/bash
PYTHON ?= $(shell command -v python3.11 2>/dev/null || command -v python3)
VENV ?= .venv
PY := $(VENV)/bin/python
PIP := $(VENV)/bin/pip

.PHONY: bootstrap test smoke_replay check_charters smoke_unity lint_unity calibration smoke_e2e runtime_tests verify_all clean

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

smoke_unity: bootstrap
	$(PY) scripts/unity_smoke_render.py

lint_unity: bootstrap
	$(PY) scripts/check_unity_no_raw_json.py

calibration: bootstrap
	$(PY) -m engine_py.calibration.run_sweep --out outputs/calibration/calibration_summary.json

smoke_e2e: bootstrap
	./scripts/e2e_smoke.sh

runtime_tests: bootstrap
	./scripts/runtime_tests.sh

verify_all: bootstrap
	./scripts/verify_all.sh

clean:
	rm -rf $(VENV) outputs .pytest_cache
