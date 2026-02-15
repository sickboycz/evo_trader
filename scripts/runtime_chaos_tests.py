from __future__ import annotations

import argparse
import json
import os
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


def start_binance(port: int, seed: int, symbol: str, symbols: str = "", fault_inject: str = "") -> subprocess.Popen:
    cmd = [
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
    ]
    if symbols:
        cmd.extend(["--symbols", symbols])
    if fault_inject:
        cmd.extend(["--fault-inject", fault_inject])
    env = os.environ.copy()
    if fault_inject:
        env["ALLOW_FAULT_INJECT"] = "1"
    return subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
    )


def restart(proc: subprocess.Popen, starter) -> subprocess.Popen:
    proc.terminate()
    proc.wait(timeout=5)
    return starter()


def wait_for_condition(checker, timeout_s: float, sleep_s: float = 0.1):
    deadline = time.time() + timeout_s
    last = None
    while time.time() < deadline:
        last = checker()
        if last:
            return last
        time.sleep(sleep_s)
    return None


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
    symbols = f"{expected_symbol},ETHUSDT,SOLUSDT"
    binance = start_binance(binance_port, seed=29, symbol=expected_symbol, symbols=symbols)

    rng = random.Random(29)
    try:
        time.sleep(0.8)
        initial_status = get_json(f"http://127.0.0.1:{cp_port}/status")
        initial_instance_id = initial_status.get("binance", {}).get("instance_id")

        if os.environ.get("RUN_CHAOS_LIVE", "1").strip().lower() in {"1", "true", "yes", "on"}:
            binance.terminate()
            binance.wait(timeout=5)

            frozen_status = wait_for_condition(
                lambda: (
                    status
                    if (
                        (status := get_json(f"http://127.0.0.1:{cp_port}/status")).get("execution_frozen") is True
                        and status.get("feed_quality_state") in {"STALE", "DOWN"}
                    )
                    else None
                ),
                timeout_s=2.0,
            )
            assert frozen_status is not None, "engine/control-plane did not freeze within 2s after sidecar kill"

            binance = start_binance(binance_port, seed=31, symbol=expected_symbol, symbols=symbols)
            recovered_status = wait_for_condition(
                lambda: (
                    status
                    if (
                        (status := get_json(f"http://127.0.0.1:{cp_port}/status")).get("binance", {}).get("restart_count", 0) >= 1
                        and status.get("binance", {}).get("instance_id") != initial_instance_id
                        and status.get("feed_quality_state") in {"HEALTHY", "DEGRADED"}
                    )
                    else None
                ),
                timeout_s=6.0,
            )
            assert recovered_status is not None, "sidecar restart was not detected or feed did not recover"

            # Non-core symbol fault should degrade but keep execution unfrozen.
            binance = restart(
                binance,
                lambda: start_binance(
                    binance_port,
                    seed=33,
                    symbol=expected_symbol,
                    symbols=symbols,
                    fault_inject="drop_symbol=SOLUSDT",
                ),
            )
            noncore_status = wait_for_condition(
                lambda: (
                    status
                    if (
                        (status := get_json(f"http://127.0.0.1:{cp_port}/status")).get("execution_frozen") is False
                        and status.get("feed_quality_state") in {"HEALTHY", "DEGRADED"}
                    )
                    else None
                ),
                timeout_s=3.0,
            )
            assert noncore_status is not None, "non-core symbol fault unexpectedly froze execution"

            # Core symbol fault should freeze quickly.
            binance = restart(
                binance,
                lambda: start_binance(
                    binance_port,
                    seed=37,
                    symbol=expected_symbol,
                    symbols=symbols,
                    fault_inject=f"drop_symbol={expected_symbol}",
                ),
            )
            core_fault_status = wait_for_condition(
                lambda: (
                    status
                    if (
                        (status := get_json(f"http://127.0.0.1:{cp_port}/status")).get("execution_frozen") is True
                        and status.get("feed_quality_state") in {"STALE", "DOWN"}
                    )
                    else None
                ),
                timeout_s=2.0,
            )
            assert core_fault_status is not None, "core symbol fault did not freeze execution within 2s"

            # Recover to healthy/degraded after removing faults.
            binance = restart(
                binance,
                lambda: start_binance(binance_port, seed=41, symbol=expected_symbol, symbols=symbols),
            )
            restored = wait_for_condition(
                lambda: (
                    status
                    if (
                        (status := get_json(f"http://127.0.0.1:{cp_port}/status")).get("execution_frozen") is False
                        and status.get("feed_quality_state") in {"HEALTHY", "DEGRADED"}
                    )
                    else None
                ),
                timeout_s=5.0,
            )
            assert restored is not None, "status did not recover after clearing core fault"

        for idx in range(args.cycles):
            status = get_json(f"http://127.0.0.1:{cp_port}/status")
            forecast = get_json(f"http://127.0.0.1:{cp_port}/forecast")
            checklist = get_json(f"http://127.0.0.1:{cp_port}/checklist")
            bar = get_json(f"http://127.0.0.1:{binance_port}/next_bar")

            assert "mode" in status
            assert "binance" in status and "ws_state" in status["binance"]
            assert "market_data_ready" in status
            assert "feed_quality_state" in status
            assert "paper_execution_enabled" in status
            assert "restart_count" in status["binance"]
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
                    binance = restart(
                        binance,
                        lambda: start_binance(binance_port, seed=29, symbol=expected_symbol, symbols=symbols),
                    )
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
