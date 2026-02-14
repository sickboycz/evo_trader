from __future__ import annotations

import argparse
import json
import random
import subprocess
import time
import urllib.request
from pathlib import Path

from sidecars.binance.config import from_env


def get_json(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=5) as response:
        return json.loads(response.read().decode("utf-8"))


def start_control_plane(port: int, artifact_dir: Path, ops_state: Path, binance_status_url: str) -> subprocess.Popen:
    return subprocess.Popen(
        [
            ".venv/bin/python",
            "-m",
            "engine_py.control_plane",
            "--port",
            str(port),
            "--artifact-dir",
            str(artifact_dir),
            "--ops-state",
            str(ops_state),
            "--binance-status-url",
            binance_status_url,
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def start_binance(port: int, seed: int, symbol: str) -> subprocess.Popen:
    return subprocess.Popen(
        [
            ".venv/bin/python",
            "-m",
            "sidecars.binance.app",
            "--serve",
            "--port",
            str(port),
            "--seed",
            str(seed),
            "--symbol",
            symbol,
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def restart(proc: subprocess.Popen, starter) -> subprocess.Popen:
    proc.terminate()
    proc.wait(timeout=5)
    return starter()


def main() -> int:
    parser = argparse.ArgumentParser(description="Runtime chaos tests: restart services during traffic")
    parser.add_argument("--cycles", type=int, default=12)
    args = parser.parse_args()

    cp_port = 8094
    binance_port = 8017
    expected_symbol = from_env("config/runtime.env").trading_symbol
    artifact_dir = Path("outputs/smoke_replay")
    ops_state = Path("outputs/ops/state_runtime_chaos.json")

    binance_status_url = f"http://127.0.0.1:{binance_port}/status"
    control_plane = start_control_plane(cp_port, artifact_dir, ops_state, binance_status_url)
    binance = start_binance(binance_port, seed=29, symbol=expected_symbol)

    rng = random.Random(29)
    try:
        time.sleep(0.8)
        for idx in range(args.cycles):
            status = get_json(f"http://127.0.0.1:{cp_port}/status")
            forecast = get_json(f"http://127.0.0.1:{cp_port}/forecast")
            checklist = get_json(f"http://127.0.0.1:{cp_port}/checklist")
            bar = get_json(f"http://127.0.0.1:{binance_port}/next_bar")

            assert "mode" in status
            assert "binance" in status and "ws_state" in status["binance"]
            assert "market_data_ready" in status
            assert "paper_execution_enabled" in status
            assert forecast["forecast"] in {"favorable", "neutral", "defensive"}
            assert checklist["state"] in {"green", "yellow", "red"}
            assert bar["symbol"] == expected_symbol

            if idx % 3 == 2:
                if rng.random() < 0.5:
                    control_plane = restart(
                        control_plane,
                        lambda: start_control_plane(cp_port, artifact_dir, ops_state, binance_status_url),
                    )
                else:
                    binance = restart(binance, lambda: start_binance(binance_port, seed=29, symbol=expected_symbol))
                time.sleep(0.5)

    finally:
        control_plane.terminate()
        binance.terminate()
        control_plane.wait(timeout=5)
        binance.wait(timeout=5)

    print("runtime_chaos_ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
