from __future__ import annotations

import json
import shutil
import subprocess
import time
import urllib.request
from pathlib import Path

from engine_py.core.simcore import Engine, EngineConfig
from sidecars.binance.config import from_env
from jsonschema import Draft202012Validator


def _get(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=5) as response:
        return json.loads(response.read().decode("utf-8"))


def _post(url: str, payload: dict) -> dict:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST", headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=5) as response:
        return json.loads(response.read().decode("utf-8"))


def main() -> int:
    status_schema = json.loads(Path("protocol/schemas/status.schema.json").read_text(encoding="utf-8"))
    status_validator = Draft202012Validator(status_schema)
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
        status_validator.validate(status)
        assert "mode" in status and "go_live_state" in status
        assert "binance" in status and "ws_state" in status["binance"]
        assert "market_data_ready" in status
        assert "feed_quality_state" in status
        assert "paper_execution_enabled" in status
        assert "broker_execution_ready" in status
        assert "live_trading_enabled" in status
        assert "policy_runtime" in status
        assert "risk_aversion" in status["policy_runtime"]
        assert "instance_id" in status["binance"]
        assert "status_seq" in status["binance"]
        assert "restart_count" in status["binance"]
        assert "symbols_available" in status["binance"]
        assert "drift_reference_profile_id" in status
        assert "calibration" in status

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

        anti_scalp = Engine(
            seed=97,
            mode="paper",
            market_data_gate_enabled=False,
            farm_flip_policy=True,
            farm_hysteresis_delta=0.0,
            farm_confirm_steps=1,
        )
        anti_scalp.run_steps(24 * 60)
        day1_fills = [
            evt
            for evt in anti_scalp.state.events
            if evt.get("type") == "FARM_FILL" and str(evt.get("ts", "")).startswith("2026-01-01")
        ]
        day1_budget = sum(max(0, int(farm.daily_trade_budget)) for farm in anti_scalp.state.farms)
        assert len(day1_fills) <= day1_budget

        day1_ticks = [
            evt
            for evt in anti_scalp.state.events
            if evt.get("type") == "tick.close" and str(evt.get("ts", "")).startswith("2026-01-01")
        ]
        assert day1_ticks
        turnover_values = [float(evt.get("payload", {}).get("turnover_per_day", 0.0)) for evt in day1_ticks]
        assert max(turnover_values) >= 0.0

        two_day_dir = Path("outputs/runtime_dual_curves_smoke")
        if two_day_dir.exists():
            shutil.rmtree(two_day_dir)
        two_day = Engine(
            seed=101,
            mode="paper",
            config=EngineConfig(sim_tick_minutes=60, generation_interval_minutes=6, council_interval_minutes=24),
            market_data_gate_enabled=False,
            farm_flip_policy=True,
            farm_hysteresis_delta=0.0,
            farm_confirm_steps=1,
            artifact_dir=two_day_dir,
        )
        two_day.run_steps(48)
        two_day_fills = [evt for evt in two_day.state.events if evt.get("type") == "FARM_FILL"]
        assert len(two_day_fills) <= 2 * sum(max(0, int(farm.daily_trade_budget)) for farm in two_day.state.farms)
        assert (two_day_dir / "metrics_step.csv").exists()
        assert (two_day_dir / "metrics_day.csv").exists()
        assert (two_day_dir / "council" / "minutes_2026-01-01.md").exists()
        assert (two_day_dir / "council" / "minutes_2026-01-02.md").exists()
        assert two_day.state.go_score_current >= 0.0

        multi_day_dir = Path("outputs/runtime_multi_symbol_smoke")
        if multi_day_dir.exists():
            shutil.rmtree(multi_day_dir)
        multi_day = Engine(
            seed=111,
            mode="paper",
            config=EngineConfig(sim_tick_minutes=60, generation_interval_minutes=6, council_interval_minutes=24),
            market_data_gate_enabled=False,
            farm_flip_policy=True,
            farm_hysteresis_delta=0.0,
            farm_confirm_steps=1,
            artifact_dir=multi_day_dir,
            universe_mode="btc_eth",
            initial_population=120,
            eth_unlock_population=150,
        )
        multi_day.run_steps(48)
        day1_core_fills = [
            evt
            for evt in multi_day.state.events
            if evt.get("type") == "FARM_FILL"
            and evt.get("payload", {}).get("farm_type") in {"CORE_BTC", "CORE_ETH"}
            and str(evt.get("ts", "")).startswith("2026-01-01")
        ]
        assert len(day1_core_fills) <= 4
        assert (multi_day_dir / "drift" / "drift_report_2026-01-01.json").exists()
        assert (multi_day_dir / "drift" / "drift_report_2026-01-02.json").exists()
        report_day2 = json.loads((multi_day_dir / "drift" / "drift_report_2026-01-02.json").read_text(encoding="utf-8"))
        assert "reference_profile_id" in report_day2
        assert "reference_profile_hash" in report_day2
        assert multi_day.state.villages_count >= 1
        assert multi_day.state.towns_count >= 1
        assert multi_day.state.cities_count >= 1
        day1_ticks = [
            evt
            for evt in multi_day.state.events
            if evt.get("type") == "tick.close" and str(evt.get("ts", "")).startswith("2026-01-01")
        ]
        day2_ticks = [
            evt
            for evt in multi_day.state.events
            if evt.get("type") == "tick.close" and str(evt.get("ts", "")).startswith("2026-01-02")
        ]
        assert day1_ticks and day2_ticks
        assert "ETHUSDT" not in (day1_ticks[0].get("payload", {}).get("active_symbols", []))
        assert any("ETHUSDT" in (evt.get("payload", {}).get("active_symbols", [])) for evt in day2_ticks)

        curated_dir = Path("outputs/runtime_curated_small_smoke")
        if curated_dir.exists():
            shutil.rmtree(curated_dir)
        curated = Engine(
            seed=121,
            mode="paper",
            config=EngineConfig(sim_tick_minutes=60, generation_interval_minutes=6, council_interval_minutes=24),
            market_data_gate_enabled=False,
            farm_flip_policy=True,
            farm_hysteresis_delta=0.0,
            farm_confirm_steps=1,
            artifact_dir=curated_dir,
            universe_mode="curated_list",
            curated_symbols=("BTCUSDT", "ETHUSDT", "SOLUSDT"),
            max_symbols=3,
            initial_population=220,
            eth_unlock_population=150,
        )
        curated.run_steps(48)
        assert (curated_dir / "drift" / "drift_report_2026-01-01.json").exists()
        assert (curated_dir / "drift" / "drift_report_2026-01-02.json").exists()
        curated_day1 = [
            evt
            for evt in curated.state.events
            if evt.get("type") == "FARM_FILL" and str(evt.get("ts", "")).startswith("2026-01-01")
        ]
        curated_budget = sum(max(0, int(farm.daily_trade_budget)) for farm in curated.state.farms)
        assert len(curated_day1) <= curated_budget

        now = {"t": 20_000.0}

        def fake_clock() -> float:
            return now["t"]

        feed_gate = Engine(
            seed=112,
            mode="paper",
            market_data_gate_enabled=True,
            clock=fake_clock,
            universe_mode="curated_list",
            curated_symbols=("BTCUSDT", "ETHUSDT", "SOLUSDT"),
            max_symbols=3,
            initial_population=200,
        )
        feed_gate.update_market_data_status(
            {
                "instance_id": "binance-rt",
                "status_seq": 1,
                "symbols_available": ["BTCUSDT", "ETHUSDT", "SOLUSDT"],
                "symbol_status": {
                    "BTCUSDT": {"ws_state": "HEALTHY", "staleness_s": 1.0, "gaps_detected_5m": 0, "last_kline_close_ts": "2026-01-01T00:01:00Z"},
                    "ETHUSDT": {"ws_state": "HEALTHY", "staleness_s": 1.0, "gaps_detected_5m": 0, "last_kline_close_ts": "2026-01-01T00:01:00Z"},
                    "SOLUSDT": {"ws_state": "STALE", "staleness_s": 80.0, "gaps_detected_5m": 4, "last_kline_close_ts": "2026-01-01T00:00:00Z"},
                },
            }
        )
        noncore_evt = feed_gate.tick_sim()
        assert noncore_evt["type"] != "ENGINE_FROZEN"
        assert "SOLUSDT" in feed_gate.state.disabled_symbols
        assert feed_gate.state.execution_frozen is False

        now["t"] += 1.0
        feed_gate.update_market_data_status(
            {
                "instance_id": "binance-rt",
                "status_seq": 2,
                "symbols_available": ["BTCUSDT", "ETHUSDT", "SOLUSDT"],
                "symbol_status": {
                    "BTCUSDT": {"ws_state": "STALE", "staleness_s": 90.0, "gaps_detected_5m": 4, "last_kline_close_ts": "2026-01-01T00:01:00Z"},
                    "ETHUSDT": {"ws_state": "HEALTHY", "staleness_s": 1.0, "gaps_detected_5m": 0, "last_kline_close_ts": "2026-01-01T00:02:00Z"},
                    "SOLUSDT": {"ws_state": "HEALTHY", "staleness_s": 1.0, "gaps_detected_5m": 0, "last_kline_close_ts": "2026-01-01T00:02:00Z"},
                },
            }
        )
        core_evt = feed_gate.tick_sim()
        assert core_evt["type"] == "ENGINE_FROZEN"
        assert feed_gate.state.execution_frozen is True

    finally:
        control_plane.terminate()
        binance.terminate()
        control_plane.wait(timeout=5)
        binance.wait(timeout=5)

    print("runtime_tests_ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
