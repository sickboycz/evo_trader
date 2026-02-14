from __future__ import annotations

import json
import subprocess
import time
import urllib.request
from pathlib import Path

from sidecars.binance.config import from_env


def _get(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=5) as response:
        return json.loads(response.read().decode("utf-8"))


def _post(url: str, payload: dict) -> dict:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST", headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=5) as response:
        return json.loads(response.read().decode("utf-8"))


def main() -> int:
    expected_symbol = from_env("config/runtime.env").trading_symbol
    artifact_dir = Path("outputs/smoke_replay")
    ops_state = Path("outputs/ops/state_runtime_tests.json")

    control_plane = subprocess.Popen(
        [
            ".venv/bin/python",
            "-m",
            "engine_py.control_plane",
            "--port",
            "8093",
            "--artifact-dir",
            str(artifact_dir),
            "--ops-state",
            str(ops_state),
            "--binance-status-url",
            "http://127.0.0.1:8016/status",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    binance = subprocess.Popen(
        [
            ".venv/bin/python",
            "-m",
            "sidecars.binance.app",
            "--serve",
            "--port",
            "8016",
            "--seed",
            "13",
            "--symbol",
            expected_symbol,
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    try:
        time.sleep(0.8)

        status = _get("http://127.0.0.1:8093/status")
        assert "mode" in status and "go_live_state" in status
        assert "binance" in status and "ws_state" in status["binance"]
        assert "market_data_ready" in status
        assert "feed_quality_state" in status
        assert "paper_execution_enabled" in status
        assert "broker_execution_ready" in status
        assert "live_trading_enabled" in status
        assert "instance_id" in status["binance"]
        assert "status_seq" in status["binance"]
        assert "restart_count" in status["binance"]

        forecast = _get("http://127.0.0.1:8093/forecast")
        assert forecast["forecast"] in {"favorable", "neutral", "defensive"}

        checklist = _get("http://127.0.0.1:8093/checklist")
        assert checklist["state"] in {"green", "yellow", "red"}
        assert isinstance(checklist.get("checks"), list)

        minutes = _get("http://127.0.0.1:8093/minutes")
        assert "available" in minutes

        ask = _post("http://127.0.0.1:8093/ask", {"q": "status"})
        assert "answer" in ask

        switched = _post("http://127.0.0.1:8093/switch-mode?mode=paper", {})
        assert switched["mode"] == "paper"

        paused = _post("http://127.0.0.1:8093/pause", {})
        assert paused["paused"] is True

        resumed = _post("http://127.0.0.1:8093/resume", {})
        assert resumed["paused"] is False

        bar1 = _get("http://127.0.0.1:8016/next_bar")
        bar2 = _get("http://127.0.0.1:8016/next_bar")
        assert bar1["symbol"] == expected_symbol
        assert bar1["ts"] != bar2["ts"]
        assert bar1["close"] != bar2["close"]

    finally:
        control_plane.terminate()
        binance.terminate()
        control_plane.wait(timeout=5)
        binance.wait(timeout=5)

    print("runtime_tests_ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
