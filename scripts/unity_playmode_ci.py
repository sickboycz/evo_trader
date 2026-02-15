from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


def _required_files() -> list[Path]:
    return [
        Path("unity_client/Assets/Scenes/StatusDashboard.unity"),
        Path("unity_client/Assets/Tests/PlayMode/StatusDashboardPlayModeTests.cs"),
        Path("unity_client/Assets/Prefabs/StatusPanels/DriftPanel.prefab"),
        Path("unity_client/Assets/Prefabs/StatusPanels/FarmsPanel.prefab"),
        Path("unity_client/Assets/Prefabs/StatusPanels/SettlementsPanel.prefab"),
        Path("unity_client/Assets/Prefabs/StatusPanels/PolicyPanel.prefab"),
        Path("unity_client/Assets/Prefabs/StatusPanels/CalibrationPanel.prefab"),
        Path("unity_client/Assets/Prefabs/StatusPanels/StatusHud.prefab"),
    ]


def _run_unity_batch(unity_exe: str) -> int:
    cmd = [
        unity_exe,
        "-batchmode",
        "-nographics",
        "-projectPath",
        str(Path("unity_client").resolve()),
        "-runTests",
        "-testPlatform",
        "PlayMode",
        "-testResults",
        str(Path("outputs/unity/playmode-test-results.xml").resolve()),
        "-quit",
    ]
    proc = subprocess.run(cmd, check=False, text=True, capture_output=True)
    print(proc.stdout)
    if proc.returncode != 0:
        print(proc.stderr, file=sys.stderr)
    return proc.returncode


def main() -> int:
    missing = [path for path in _required_files() if not path.exists()]
    if missing:
        for path in missing:
            print(f"missing_unity_playmode_asset:{path}")
        return 1

    unity_exe = os.environ.get("UNITY_EXECUTABLE", "").strip()
    if not unity_exe:
        print("unity_playmode_ci_ok mode=static")
        return 0

    code = _run_unity_batch(unity_exe)
    if code != 0:
        return code
    print("unity_playmode_ci_ok mode=batch")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
