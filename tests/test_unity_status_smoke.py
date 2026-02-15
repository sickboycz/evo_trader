from __future__ import annotations

import subprocess
import sys


def test_unity_status_smoke() -> None:
    proc = subprocess.run(
        [sys.executable, "scripts/unity_status_smoke.py"],
        check=False,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "unity_status_smoke_ok" in proc.stdout
