from __future__ import annotations

import subprocess
import time
from pathlib import Path


def main() -> int:
    cp_port = 8092
    artifact_dir = Path("outputs/smoke_replay")
    ops_state = Path("outputs/ops/state_discord_smoke.json")

    control_plane = subprocess.Popen(
        [
            ".venv/bin/python",
            "-m",
            "engine_py.control_plane",
            "--port",
            str(cp_port),
            "--artifact-dir",
            str(artifact_dir),
            "--ops-state",
            str(ops_state),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    try:
        time.sleep(0.6)
        bot = subprocess.run(
            [
                ".venv/bin/python",
                "-m",
                "sidecars.discord.app",
                "--control-plane",
                f"http://127.0.0.1:{cp_port}",
                "--mode",
                "forward",
                "--audit-out",
                "outputs/discord/audit.ndjson",
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        print(bot.stdout.strip())
    finally:
        control_plane.terminate()
        control_plane.wait(timeout=5)

    print("discord_smoke_ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
