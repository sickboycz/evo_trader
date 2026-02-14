from __future__ import annotations

import subprocess
import sys


def test_unity_presenters_no_json_strings() -> None:
    proc = subprocess.run(
        [sys.executable, "scripts/check_unity_no_raw_json.py"],
        check=False,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "unity_presenter_check_ok" in proc.stdout
