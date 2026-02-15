from __future__ import annotations

import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

import pytest

from engine_py.core.simcore import Engine


pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_LIVE_TESTS", "0") != "1",
    reason="set RUN_LIVE_TESTS=1 to enable ws soak runtime tests",
)


def _get_json(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=5) as response:
        return json.loads(response.read().decode("utf-8"))


def test_binance_multisymbol_soak_fault_injection() -> None:
    duration_s = int(os.environ.get("WS_SOAK_SECONDS", "900"))
    port = int(os.environ.get("WS_SOAK_PORT", "8022"))
    symbols = "BTCUSDT,ETHUSDT,SOLUSDT"
    status_url = f"http://127.0.0.1:{port}/status"

    env = os.environ.copy()
    env["ALLOW_FAULT_INJECT"] = "1"
    proc = subprocess.Popen(
        [
            ".venv/bin/python",
            "-m",
            "sidecars.binance.app",
            "--serve",
            "--mode",
            "synthetic",
            "--port",
            str(port),
            "--symbol",
            "BTCUSDT",
            "--symbols",
            symbols,
            "--fault-inject",
            "drop_symbol=SOLUSDT,disconnect_every_s=12,delay_ms=10",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
    )

    observed_status_seq: list[int] = []
    reconnects_max = 0
    core_gaps_max = 0
    engine_frozen_samples = 0
    engine = Engine(
        seed=777,
        mode="paper",
        market_data_gate_enabled=True,
        universe_mode="curated_list",
        curated_symbols=("BTCUSDT", "ETHUSDT", "SOLUSDT"),
        max_symbols=3,
        initial_population=240,
        market_status_provider=lambda: _get_json(status_url),
    )

    try:
        time.sleep(1.0)
        deadline = time.time() + max(30, duration_s)
        while time.time() < deadline:
            status = _get_json(status_url)
            observed_status_seq.append(int(status.get("status_seq", 0) or 0))
            reconnects_max = max(reconnects_max, int(status.get("reconnects_total", 0) or 0))
            symbol_status = status.get("symbol_status", {}) if isinstance(status, dict) else {}
            if isinstance(symbol_status, dict):
                for sym in ("BTCUSDT", "ETHUSDT"):
                    sym_payload = symbol_status.get(sym, {})
                    if isinstance(sym_payload, dict):
                        core_gaps_max = max(core_gaps_max, int(sym_payload.get("gaps_detected_5m", 0) or 0))
            event = engine.tick_sim()
            if event.get("type") == "ENGINE_FROZEN":
                engine_frozen_samples += 1
            time.sleep(0.2)

        incidents = [evt for evt in engine.state.events if evt.get("type") == "SYMBOL_DISABLED_STALE"]
        assert incidents, "expected non-core stale symbol disable incident"
        assert observed_status_seq and max(observed_status_seq) > min(observed_status_seq)
        assert reconnects_max > 0, "expected reconnect churn during soak"
        assert core_gaps_max <= int(os.environ.get("WS_SOAK_CORE_MAX_GAPS_5M", "3"))

        report = {
            "duration_s": duration_s,
            "status_seq_first": observed_status_seq[0],
            "status_seq_last": observed_status_seq[-1],
            "reconnects_max": reconnects_max,
            "core_gaps_max": core_gaps_max,
            "symbol_disabled_stale_events": len(incidents),
            "engine_frozen_samples": engine_frozen_samples,
        }
        out_path = Path("outputs/ops/ws_soak_report.json")
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    finally:
        proc.terminate()
        proc.wait(timeout=5)
