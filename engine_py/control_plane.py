from __future__ import annotations

import argparse
import hashlib
import json
import os
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from urllib.request import urlopen

from engine_py.charter_gate import check_charters
from engine_py.export.validate import validate_artifact_dir
from engine_py.feed_quality import (
    FEED_QUALITY_DEGRADED,
    FEED_QUALITY_DOWN,
    FEED_QUALITY_HEALTHY,
    FEED_QUALITY_STALE,
    FeedQualityConfig,
    classify_feed_quality,
    worse_feed_quality,
)
from engine_py.ops_state import DEFAULT_STATE_PATH, load_state, save_state


class ControlPlaneState:
    def __init__(
        self,
        artifact_dir: Path,
        ops_state_path: Path | None = None,
        binance_status_url: str = "",
    ) -> None:
        self.artifact_dir = artifact_dir
        self.ops_state_path = ops_state_path or DEFAULT_STATE_PATH
        self.binance_status_url = binance_status_url.strip()
        self.runtime_event_log = self.ops_state_path.parent / "control_plane_events.ndjson"
        self.venue_mode = os.environ.get("VENUE_MODE", "market_data_only").strip()
        self.execution_mode = os.environ.get("EXECUTION_MODE", "local_paper").strip()
        self.live_trading_enabled = os.environ.get("LIVE_TRADING_ENABLED", "0").strip() in {"1", "true", "yes", "on"}
        self.trading_symbol = os.environ.get("TRADING_SYMBOL", "BTCUSDT").strip().upper()
        self.ws_stale_s = float(os.environ.get("WS_STALE_S", "15"))
        self.ws_gap_tolerance_s = float(os.environ.get("WS_GAP_TOLERANCE_S", "70"))
        self.gap_hard_count_5m = int(os.environ.get("GAP_HARD_COUNT_5M", "3"))
        self.status_seq_stall_s = float(os.environ.get("STATUS_SEQ_STALL_S", "5"))
        self.status_seq_hard_stall_s = float(os.environ.get("STATUS_SEQ_HARD_STALL_S", "15"))
        ready_states = os.environ.get("MARKET_READY_WS_STATES", "HEALTHY,DEGRADED")
        self.market_ready_ws_states = {part.strip().upper() for part in ready_states.split(",") if part.strip()}

    def _load_ops(self) -> dict:
        return load_state(self.ops_state_path)

    def _load_json(self, path: Path, default: dict | list | str | None = None):
        if not path.exists():
            return default
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return default

    def _load_events(self, limit: int = 400) -> list[dict]:
        events_path = self.artifact_dir / "events.ndjson"
        if not events_path.exists():
            return []
        events: list[dict] = []
        for line in events_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        return events[-limit:]

    @staticmethod
    def _now_ts() -> str:
        return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

    @staticmethod
    def _now_wall_ts() -> float:
        return datetime.now(timezone.utc).timestamp()

    @staticmethod
    def _float_or_none(value) -> float | None:
        if isinstance(value, (int, float)):
            return float(value)
        return None

    def _append_runtime_event(self, event_type: str, payload: dict) -> None:
        events_path = self.runtime_event_log
        events: list[dict] = []
        if events_path.exists():
            for line in events_path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                try:
                    events.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
        step = 0
        if events:
            try:
                step = int(events[-1].get("step", 0))
            except (TypeError, ValueError):
                step = 0
        event = {"type": event_type, "ts": self._now_ts(), "step": step, "payload": payload}
        if events:
            previous = dict(events[-1])
            encoded = json.dumps(previous, sort_keys=True, separators=(",", ":")).encode("utf-8")
            event["hash_prev"] = hashlib.sha256(encoded).hexdigest()
        events_path.parent.mkdir(parents=True, exist_ok=True)
        with events_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(event, sort_keys=True) + "\n")

    @staticmethod
    def _latest_of_type(events: list[dict], event_type: str) -> dict | None:
        for event in reversed(events):
            if event.get("type") == event_type:
                return event
        return None

    def _drift_payload(self) -> dict:
        drift_report = self.artifact_dir / "drift_report.json"
        drift = self._load_json(drift_report, default=None)
        if drift is None:
            drift_dir = self.artifact_dir / "drift"
            if drift_dir.exists() and drift_dir.is_dir():
                files = sorted(drift_dir.glob("drift_report_*.json"))
                if files:
                    drift = self._load_json(files[-1], default=None)
        if drift is None:
            drift = {"go_live_state": "unknown", "paper_only": True, "reasons": ["missing_drift_report"]}
        if not isinstance(drift, dict):
            return {"go_live_state": "unknown", "paper_only": True, "reasons": ["invalid_drift_report"]}
        if "drift_state" in drift and "go_live_state" not in drift:
            state = str(drift.get("drift_state", "UNKNOWN")).lower()
            drift["go_live_state"] = state
            drift["paper_only"] = state == "red"
            drift["reasons"] = [str(drift.get("reason", "drift_state"))]
        return drift

    def _calibration_payload(self) -> dict:
        root = Path(os.environ.get("CALIBRATION_DIR", "outputs/calibration"))
        defaults = self._load_json(root / "recommended_defaults_multi.json", default={})
        drift = self._load_json(root / "recommended_drift_thresholds.json", default={})
        safe = self._load_json(root / "safe_universes.json", default={})
        thresholds = {}
        if isinstance(drift, dict):
            thresholds = drift.get("recommended_drift_thresholds", {}) if isinstance(drift.get("recommended_drift_thresholds"), dict) else {}
        if not thresholds and isinstance(defaults, dict):
            thresholds = defaults.get("recommended_drift_thresholds", {}) if isinstance(defaults.get("recommended_drift_thresholds"), dict) else {}
        safe_universes: list[str] = []
        if isinstance(safe, dict) and isinstance(safe.get("safe_universes"), list):
            safe_universes = [str(item) for item in safe.get("safe_universes", []) if isinstance(item, str)]
        elif isinstance(defaults, dict) and isinstance(defaults.get("safe_universes"), list):
            safe_universes = [str(item) for item in defaults.get("safe_universes", []) if isinstance(item, str)]
        return {
            "safe_universes": safe_universes,
            "green_threshold": thresholds.get("green_threshold"),
            "red_threshold": thresholds.get("red_threshold"),
            "summary_hash": defaults.get("summary_hash") if isinstance(defaults, dict) else None,
            "reference_profiles_by_mode": defaults.get("reference_profiles_by_mode", {}) if isinstance(defaults, dict) else {},
        }

    def _binance_payload(self) -> dict:
        default_payload = {
            "instance_id": None,
            "started_at_ts": None,
            "status_seq": None,
            "last_status_emit_ts": None,
            "ws_state": "UNKNOWN",
            "feed_quality_state": "UNKNOWN",
            "staleness_s": None,
            "last_message_ts": None,
            "reconnects_total": 0,
            "gaps_detected_total": 0,
            "gaps_detected_5m": 0,
            "bars_received_5m": 0,
            "last_kline_close_ts": None,
            "symbols_available": [],
            "symbol_status": {},
            "fault_inject": {},
            "policy": "market_data_only",
        }
        if not self.binance_status_url:
            payload = dict(default_payload)
            payload["detail"] = "binance_status_url_not_configured"
            return payload
        try:
            with urlopen(self.binance_status_url, timeout=2.0) as response:
                raw = response.read().decode("utf-8")
                parsed = json.loads(raw)
        except Exception as exc:
            payload = dict(default_payload)
            payload["ws_state"] = "DOWN"
            payload["detail"] = str(exc)
            return payload

        if not isinstance(parsed, dict):
            payload = dict(default_payload)
            payload["ws_state"] = "DOWN"
            payload["detail"] = "invalid_binance_status_payload"
            return payload

        payload = dict(default_payload)
        payload.update(
            {
                "instance_id": parsed.get("instance_id"),
                "started_at_ts": parsed.get("started_at_ts"),
                "status_seq": parsed.get("status_seq"),
                "last_status_emit_ts": parsed.get("last_status_emit_ts"),
                "ws_state": str(parsed.get("ws_state", "UNKNOWN")).upper(),
                "feed_quality_state": str(parsed.get("feed_quality_state", parsed.get("ws_state", "UNKNOWN"))).upper(),
                "staleness_s": parsed.get("staleness_s"),
                "last_message_ts": parsed.get("last_message_ts"),
                "reconnects_total": int(parsed.get("reconnects_total", 0) or 0),
                "gaps_detected_total": int(parsed.get("gaps_detected_total", 0) or 0),
                "gaps_detected_5m": int(parsed.get("gaps_detected_5m", 0) or 0),
                "bars_received_5m": int(parsed.get("bars_received_5m", 0) or 0),
                "last_kline_close_ts": parsed.get("last_kline_close_ts"),
                "symbols_available": parsed.get("symbols_available", []),
                "symbol_status": parsed.get("symbol_status", {}),
                "fault_inject": parsed.get("fault_inject", {}),
                "policy": str(parsed.get("policy", "market_data_only")),
            }
        )
        return payload

    def pause(self) -> dict:
        state = self._load_ops()
        state["paused"] = True
        state["reason"] = "api_pause"
        return save_state(state, self.ops_state_path)

    def resume(self) -> dict:
        state = self._load_ops()
        state["paused"] = False
        state["reason"] = ""
        return save_state(state, self.ops_state_path)

    def switch_mode(self, mode: str) -> dict:
        if mode not in {"replay", "paper", "live"}:
            raise ValueError(f"invalid mode: {mode}")

        drift = self._drift_payload()
        if mode == "live" and bool(drift.get("paper_only", False)):
            raise ValueError("live mode blocked while drift gate is red")

        state = self._load_ops()
        state["mode"] = mode
        return save_state(state, self.ops_state_path)

    def status_payload(self) -> dict:
        ops_state = self._load_ops()
        drift = self._drift_payload()
        calibration = self._calibration_payload()
        events = self._load_events()
        latest_tick = self._latest_of_type(events, "tick.close")
        latest_council = self._latest_of_type(events, "COUNCIL_DECISION")
        latest_policy = self._latest_of_type(events, "POLICY_SET")
        mode = ops_state.get("mode", "replay")
        paused = bool(ops_state.get("paused", False))
        binance = self._binance_payload()
        now_wall_ts = self._now_wall_ts()
        ws_state = str(binance.get("ws_state", "UNKNOWN")).upper()
        feed_quality_reported = str(binance.get("feed_quality_state", ws_state)).upper()
        symbol_status = binance.get("symbol_status")
        core_staleness_values: list[float] = []
        core_gap_values: list[int] = []
        symbol_feed_states: list[dict[str, object]] = []
        if isinstance(symbol_status, dict):
            core_worst = FEED_QUALITY_HEALTHY
            noncore_worst = FEED_QUALITY_HEALTHY
            for symbol, raw in symbol_status.items():
                if not isinstance(symbol, str) or not isinstance(raw, dict):
                    continue
                sym_state = str(raw.get("feed_quality_state", raw.get("ws_state", "UNKNOWN"))).upper()
                sym_stale = self._float_or_none(raw.get("staleness_s"))
                sym_gaps = int(raw.get("gaps_detected_5m", 0) or 0)
                symbol_feed_states.append(
                    {
                        "symbol": symbol,
                        "feed_quality_state": sym_state,
                        "staleness_s": sym_stale,
                        "gaps_detected_5m": sym_gaps,
                        "reason": str(raw.get("fault_reason", "")),
                    }
                )
                if symbol.startswith("BTC") or symbol.startswith("ETH"):
                    core_worst = worse_feed_quality(core_worst, sym_state)
                    if sym_stale is not None:
                        core_staleness_values.append(sym_stale)
                    core_gap_values.append(sym_gaps)
                else:
                    noncore_worst = worse_feed_quality(noncore_worst, sym_state)
            if core_worst in {FEED_QUALITY_STALE, FEED_QUALITY_DOWN}:
                feed_quality_reported = FEED_QUALITY_STALE
            elif core_worst == FEED_QUALITY_HEALTHY and noncore_worst in {
                FEED_QUALITY_STALE,
                FEED_QUALITY_DOWN,
                FEED_QUALITY_DEGRADED,
            }:
                feed_quality_reported = FEED_QUALITY_DEGRADED
        if core_staleness_values:
            staleness_s = max(core_staleness_values)
        else:
            staleness_s = self._float_or_none(binance.get("staleness_s"))
        if core_gap_values:
            gaps_detected_5m = max(core_gap_values)
        else:
            gaps_detected_5m = int(binance.get("gaps_detected_5m", 0) or 0)
        last_market_bar_close_ts = binance.get("last_kline_close_ts") if isinstance(binance.get("last_kline_close_ts"), str) else None
        raw_instance_id = binance.get("instance_id")
        instance_id = raw_instance_id.strip() if isinstance(raw_instance_id, str) and raw_instance_id.strip() else None
        raw_started_at_ts = binance.get("started_at_ts")
        started_at_ts = raw_started_at_ts.strip() if isinstance(raw_started_at_ts, str) and raw_started_at_ts.strip() else None
        status_seq_raw = binance.get("status_seq")
        status_seq = int(status_seq_raw) if isinstance(status_seq_raw, (int, float)) else None

        state_changed = False
        previous_raw_instance_id = ops_state.get("binance_instance_id_last")
        previous_instance_id = (
            previous_raw_instance_id.strip()
            if isinstance(previous_raw_instance_id, str) and previous_raw_instance_id.strip()
            else None
        )
        previous_status_seq = ops_state.get("binance_status_seq_last")
        previous_status_seq_i = int(previous_status_seq) if isinstance(previous_status_seq, (int, float)) else None
        restart_count = int(ops_state.get("binance_restart_count", 0) or 0)

        if instance_id:
            if previous_instance_id and previous_instance_id != instance_id:
                restart_count += 1
                self._append_runtime_event(
                    "SIDECAR_RESTARTED",
                    {
                        "previous_instance_id": previous_instance_id,
                        "instance_id": instance_id,
                        "started_at_ts": started_at_ts,
                        "restart_count": restart_count,
                    },
                )
                state_changed = True
            if ops_state.get("binance_instance_id_last") != instance_id:
                ops_state["binance_instance_id_last"] = instance_id
                state_changed = True
        if started_at_ts and ops_state.get("binance_instance_started_at_last") != started_at_ts:
            ops_state["binance_instance_started_at_last"] = started_at_ts
            state_changed = True
        if restart_count != int(ops_state.get("binance_restart_count", 0) or 0):
            ops_state["binance_restart_count"] = restart_count
            state_changed = True

        if status_seq is not None:
            if previous_status_seq_i is None or status_seq > previous_status_seq_i:
                ops_state["binance_last_seen_wall_ts"] = now_wall_ts
                state_changed = True
            if previous_status_seq_i != status_seq:
                ops_state["binance_status_seq_last"] = status_seq
                state_changed = True
        binance_last_seen_wall_ts = self._float_or_none(ops_state.get("binance_last_seen_wall_ts"))

        if last_market_bar_close_ts and last_market_bar_close_ts != ops_state.get("last_market_bar_close_ts"):
            ops_state["last_market_bar_close_ts"] = last_market_bar_close_ts
            ops_state["last_market_bar_advanced_wall_ts"] = now_wall_ts
            state_changed = True

        last_market_bar_advanced_wall_ts = self._float_or_none(ops_state.get("last_market_bar_advanced_wall_ts"))
        feed_quality_state = classify_feed_quality(
            staleness_s,
            gaps_detected_5m,
            down=ws_state == FEED_QUALITY_DOWN,
            config=FeedQualityConfig(stale_s=self.ws_stale_s, gap_hard_count_5m=self.gap_hard_count_5m),
        )
        if feed_quality_reported in {FEED_QUALITY_HEALTHY, FEED_QUALITY_DEGRADED, FEED_QUALITY_STALE, FEED_QUALITY_DOWN}:
            feed_quality_state = worse_feed_quality(feed_quality_state, feed_quality_reported)

        close_adv_ok = (
            last_market_bar_close_ts is not None
            and last_market_bar_advanced_wall_ts is not None
            and (now_wall_ts - last_market_bar_advanced_wall_ts) <= self.ws_gap_tolerance_s
        )
        if feed_quality_state != FEED_QUALITY_DOWN and not close_adv_ok:
            feed_quality_state = FEED_QUALITY_STALE

        if (
            feed_quality_state in {FEED_QUALITY_HEALTHY, FEED_QUALITY_DEGRADED}
            and staleness_s is not None
            and staleness_s <= self.ws_stale_s
        ):
            if binance_last_seen_wall_ts is None:
                feed_quality_state = FEED_QUALITY_DEGRADED
            else:
                status_seq_age = max(0.0, now_wall_ts - binance_last_seen_wall_ts)
                if status_seq_age >= self.status_seq_hard_stall_s:
                    feed_quality_state = FEED_QUALITY_STALE
                elif status_seq_age >= self.status_seq_stall_s:
                    feed_quality_state = FEED_QUALITY_DEGRADED

        market_data_ready = feed_quality_state in {FEED_QUALITY_HEALTHY, FEED_QUALITY_DEGRADED}
        paper_allowed = self.execution_mode == "local_paper" and self.venue_mode == "market_data_only"
        paper_path_active = paper_allowed and mode in {"replay", "paper", "live"}

        stale_incident = paper_path_active and feed_quality_state in {FEED_QUALITY_STALE, FEED_QUALITY_DOWN}
        incident_flag = bool(ops_state.get("data_stale_incident", False))
        if stale_incident and not incident_flag:
            self._append_runtime_event(
                "DATA_STALE",
                {
                    "feed_quality_state": feed_quality_state,
                    "ws_state": ws_state,
                    "staleness_s": binance.get("staleness_s"),
                    "reconnects_total": binance.get("reconnects_total", 0),
                    "gaps_detected_total": binance.get("gaps_detected_total", 0),
                    "gaps_detected_5m": gaps_detected_5m,
                },
            )
            ops_state["data_stale_incident"] = True
            state_changed = True
        elif (not stale_incident) and incident_flag:
            ops_state["data_stale_incident"] = False
            self._append_runtime_event(
                "DATA_RECOVERED",
                {
                    "feed_quality_state": feed_quality_state,
                    "ws_state": ws_state,
                    "last_kline_close_ts": binance.get("last_kline_close_ts"),
                },
            )
            state_changed = True

        degraded_active = paper_path_active and feed_quality_state == FEED_QUALITY_DEGRADED
        degraded_flag = bool(ops_state.get("data_degraded_incident", False))
        if degraded_active and not degraded_flag:
            self._append_runtime_event(
                "DATA_DEGRADED",
                {
                    "ws_state": ws_state,
                    "staleness_s": staleness_s,
                    "gaps_detected_5m": gaps_detected_5m,
                },
            )
            ops_state["data_degraded_incident"] = True
            state_changed = True
        elif (not degraded_active) and degraded_flag:
            if paper_path_active and feed_quality_state == FEED_QUALITY_HEALTHY:
                self._append_runtime_event(
                    "DATA_HEALTHY",
                    {
                        "ws_state": ws_state,
                        "staleness_s": staleness_s,
                    },
                )
            ops_state["data_degraded_incident"] = False
            state_changed = True

        stall_incident_active = bool(ops_state.get("stall_incident_active", False))
        execution_frozen = bool(ops_state.get("execution_frozen", False)) or stale_incident or stall_incident_active
        frozen_reason = str(ops_state.get("frozen_reason", "")).strip() or None
        if stale_incident:
            frozen_reason = "DATA_STALE"
        elif stall_incident_active:
            frozen_reason = "SIM_STALL"
        elif not execution_frozen:
            frozen_reason = None

        if state_changed:
            save_state(ops_state, self.ops_state_path)

        paper_execution_enabled = paper_path_active and not paused and market_data_ready and not execution_frozen
        broker_execution_ready = False
        live_trading_enabled = False
        binance_payload = dict(binance)
        binance_payload["instance_id"] = instance_id
        binance_payload["started_at_ts"] = started_at_ts
        binance_payload["status_seq"] = status_seq
        binance_payload["restart_count"] = restart_count
        binance_payload["last_seen_wall_ts"] = binance_last_seen_wall_ts
        binance_payload["feed_quality_state"] = feed_quality_state
        tick_payload = latest_tick.get("payload", {}) if isinstance(latest_tick, dict) else {}
        council_payload = latest_council.get("payload", {}) if isinstance(latest_council, dict) else {}
        policy_payload = latest_policy.get("payload", {}) if isinstance(latest_policy, dict) else {}
        policy_vector = policy_payload.get("policy", {}) if isinstance(policy_payload, dict) else {}
        drift_symbol_states_raw = tick_payload.get("drift_symbol_states", {})
        drift_symbol_states_list: list[dict[str, str]] = []
        if isinstance(drift_symbol_states_raw, dict):
            drift_symbol_states_list = [
                {"symbol": str(symbol), "drift_state": str(state)}
                for symbol, state in sorted(drift_symbol_states_raw.items(), key=lambda item: str(item[0]))
            ]
        farm_budgets = tick_payload.get("farm_budgets_remaining", {})
        farm_trades = tick_payload.get("farm_trades_today", {})
        farm_turnover = tick_payload.get("farm_turnover_per_day", {})
        farm_budget_rows: list[dict[str, object]] = []
        if isinstance(farm_budgets, dict):
            farm_types = sorted({str(key) for key in farm_budgets.keys() if isinstance(key, str)})
            for farm_type in farm_types:
                farm_budget_rows.append(
                    {
                        "farm_type": farm_type,
                        "budget_remaining": int(farm_budgets.get(farm_type, 0) or 0),
                        "trades_today": int(farm_trades.get(farm_type, 0) or 0) if isinstance(farm_trades, dict) else 0,
                        "turnover_per_day": float(farm_turnover.get(farm_type, 0.0) or 0.0)
                        if isinstance(farm_turnover, dict)
                        else 0.0,
                    }
                )
        symbol_feed_states.sort(key=lambda row: str(row.get("symbol", "")))

        return {
            "mode": mode,
            "paused": paused,
            "ops_reason": ops_state.get("reason", ""),
            "drift": drift,
            "drift_state": str(drift.get("drift_state", drift.get("go_live_state", "unknown"))).upper(),
            "go_live_state": drift.get("go_live_state", "unknown"),
            "market_data_ready": market_data_ready,
            "execution_frozen": execution_frozen,
            "frozen_reason": frozen_reason,
            "feed_quality_state": feed_quality_state,
            "ws_state": ws_state,
            "staleness_s": staleness_s,
            "last_market_bar_close_ts": last_market_bar_close_ts,
            "last_sim_bar_close_ts": ops_state.get("last_sim_bar_close_ts"),
            "paper_execution_enabled": paper_execution_enabled,
            "broker_execution_ready": broker_execution_ready,
            "live_trading_enabled": live_trading_enabled,
            "nav_total": tick_payload.get("nav_total", tick_payload.get("sim_nav")),
            "food_total": tick_payload.get("food_total", tick_payload.get("food_reserve")),
            "go_score_current": tick_payload.get("go_score_current"),
            "go_score_rolling_7d": tick_payload.get("go_score_rolling_7d"),
            "turnover_today": tick_payload.get("turnover_per_day"),
            "fee_drag_today": tick_payload.get("fee_drag"),
            "slippage_drag_today": tick_payload.get("slippage_drag"),
            "trades_today": tick_payload.get("trades_today"),
            "farm_budgets_remaining": tick_payload.get("farm_budgets_remaining", {}),
            "farm_trades_today": tick_payload.get("farm_trades_today", {}),
            "farm_turnover_per_day": tick_payload.get("farm_turnover_per_day", {}),
            "farm_budget_rows": farm_budget_rows,
            "venture_quarantine_active": tick_payload.get("venture_quarantine_active", False),
            "active_symbols": tick_payload.get("active_symbols", []),
            "disabled_symbols": tick_payload.get("disabled_symbols", []),
            "active_symbol_scores": tick_payload.get("active_symbol_scores", {}),
            "core_allocation_split": tick_payload.get("core_allocation_split", {}),
            "drift_top_contributors": tick_payload.get("drift_top_contributors", []),
            "drift_symbol_states": tick_payload.get("drift_symbol_states", {}),
            "drift_symbol_states_list": drift_symbol_states_list,
            "symbol_feed_states": symbol_feed_states,
            "drift_reference_profile_id": tick_payload.get("drift_reference_profile_id", drift.get("reference_profile_id")),
            "drift_reference_profile_hash": tick_payload.get("drift_reference_profile_hash", drift.get("reference_profile_hash")),
            "drift_reference_mode_id": tick_payload.get("drift_reference_mode_id", drift.get("reference_mode_id")),
            "drift_reference_dataset_hash": tick_payload.get("drift_reference_dataset_hash", drift.get("reference_dataset_hash")),
            "settlements": {
                "villages": tick_payload.get("villages_count"),
                "towns": tick_payload.get("towns_count"),
                "cities": tick_payload.get("cities_count"),
            },
            "era": {
                "index": tick_payload.get("era_index", 0),
                "name": tick_payload.get("era_name", "EXPLORATION"),
            },
            "admin": {
                "admin_load": tick_payload.get("admin_load"),
                "maintenance_multiplier": tick_payload.get("maintenance_multiplier"),
                "population_total": tick_payload.get("population_total"),
            },
            "council_summary": council_payload.get("summary", ""),
            "policy_runtime": {
                "tax_rate": policy_vector.get("tax_rate"),
                "budget_research": policy_vector.get("budget_research"),
                "budget_scouting": policy_vector.get("budget_scouting"),
                "budget_enforcement": policy_vector.get("budget_enforcement"),
                "budget_automation": policy_vector.get("budget_automation"),
                "risk_aversion": policy_vector.get("risk_aversion"),
                "venture_cap": policy_vector.get("venture_cap"),
                "admission_strictness": policy_vector.get("admission_strictness"),
                "split_tolerance": policy_vector.get("split_tolerance"),
                "preset_name": policy_payload.get("preset_name", tick_payload.get("policy_preset_name")),
                "reasons": policy_payload.get("reasons", []),
            },
            "calibration": calibration,
            "binance": binance_payload,
            "policy": {
                "venue_mode": self.venue_mode,
                "execution_mode": self.execution_mode,
                "binance_marketdata_only": True,
                "trading_symbol": self.trading_symbol,
            },
            "updated_at": self._now_ts(),
        }

    def forecast_payload(self) -> dict:
        events = self._load_events()
        latest_tick = self._latest_of_type(events, "tick.close")
        latest_decision = self._latest_of_type(events, "COUNCIL_DECISION")
        drift = self._drift_payload()

        moodix = 0.5
        if latest_tick and isinstance(latest_tick.get("payload"), dict):
            moodix = float(latest_tick["payload"].get("moodix_score", 0.5))

        if drift.get("go_live_state") == "red":
            regime = "defensive"
            confidence = 0.9
            reason = "drift gate is red"
        elif moodix >= 0.66:
            regime = "favorable"
            confidence = 0.75
            reason = "moodix trend supportive"
        elif moodix >= 0.33:
            regime = "neutral"
            confidence = 0.62
            reason = "mixed moodix signal"
        else:
            regime = "defensive"
            confidence = 0.7
            reason = "moodix below risk threshold"

        if latest_decision and isinstance(latest_decision.get("payload"), dict):
            confidence = max(confidence, float(latest_decision["payload"].get("confidence", confidence)))

        return {
            "forecast": regime,
            "confidence": round(min(max(confidence, 0.0), 0.99), 3),
            "moodix_score": round(moodix, 4),
            "reason": reason,
        }

    def checklist_payload(self) -> dict:
        checks: list[dict] = []

        # Artifact contract check
        try:
            validate_artifact_dir(self.artifact_dir)
            checks.append({"name": "artifacts_valid", "ok": True, "detail": "schemas validated"})
        except Exception as exc:
            checks.append({"name": "artifacts_valid", "ok": False, "detail": str(exc)})

        # Charter contract check
        repo_root = Path(__file__).resolve().parents[1]
        charter_failures = check_charters(repo_root)
        checks.append(
            {
                "name": "charters_valid",
                "ok": len(charter_failures) == 0,
                "detail": "ok" if not charter_failures else "; ".join(charter_failures),
            }
        )

        # Runtime artifact presence
        runtime_files = ["events.ndjson", "frames.csv", "run_meta.json", "manifest.json", "drift_report.json"]
        missing = [name for name in runtime_files if not (self.artifact_dir / name).exists()]
        checks.append(
            {
                "name": "runtime_files_present",
                "ok": len(missing) == 0,
                "detail": "ok" if not missing else f"missing: {', '.join(missing)}",
            }
        )

        if all(item["ok"] for item in checks):
            state = "green"
        elif any(item["name"] == "artifacts_valid" and not item["ok"] for item in checks):
            state = "red"
        else:
            state = "yellow"

        return {"step": "global", "state": state, "checks": checks}

    def minutes_payload(self) -> dict:
        minutes_path = self.artifact_dir / "council_minutes.md"
        if minutes_path.exists():
            text = minutes_path.read_text(encoding="utf-8")
            return {"available": True, "minutes": text, "source": str(minutes_path)}

        events = self._load_events()
        council_events = [evt for evt in events if evt.get("type") in {"COUNCIL_MEETING", "COUNCIL_DECISION"}]
        if not council_events:
            return {"available": False, "minutes": "", "source": "none"}

        lines = ["# Council Minutes", ""]
        for event in council_events[-8:]:
            lines.append(f"- {event.get('type', 'UNKNOWN')} step={event.get('step', 0)}")
        return {"available": True, "minutes": "\n".join(lines) + "\n", "source": "events.ndjson"}

    def ask(self, question: str) -> dict:
        question_lc = question.lower().strip()
        if not question_lc:
            raise ValueError("empty question")

        status = self.status_payload()
        forecast = self.forecast_payload()
        checklist = self.checklist_payload()
        minutes = self.minutes_payload()
        digest = self._load_json(self.artifact_dir / "digest.json", default={})

        if "status" in question_lc or "mode" in question_lc:
            answer = (
                f"mode={status['mode']} paused={status['paused']} go_live={status['go_live_state']} "
                f"reason={status['ops_reason'] or 'none'}"
            )
            return {"answer": answer, "sources": ["ops_state", "drift_report"]}

        if "drift" in question_lc or "go-live" in question_lc or "golive" in question_lc:
            drift = status["drift"]
            answer = (
                f"go_live_state={drift.get('go_live_state', 'unknown')} "
                f"paper_only={drift.get('paper_only', True)} reasons={drift.get('reasons', [])}"
            )
            return {"answer": answer, "sources": ["drift_report"]}

        if "checklist" in question_lc or "ready" in question_lc:
            answer = f"checklist_state={checklist['state']}"
            return {"answer": answer, "sources": ["manifest", "charters", "schemas"]}

        if "minute" in question_lc or "council" in question_lc:
            excerpt = minutes["minutes"].splitlines()[:6]
            answer = " | ".join(excerpt) if excerpt else "no council minutes available"
            return {"answer": answer, "sources": [minutes["source"]]}

        digest_summary = ""
        if isinstance(digest, dict):
            digest_summary = str(digest.get("summary", ""))[:220]
        answer = (
            f"forecast={forecast['forecast']} confidence={forecast['confidence']} "
            f"moodix={forecast['moodix_score']}. "
            f"digest={digest_summary or 'unavailable'}"
        )
        return {"answer": answer, "sources": ["forecast", "digest", "minutes"]}


class ControlPlaneHandler(BaseHTTPRequestHandler):
    state: ControlPlaneState

    def log_message(self, format: str, *args) -> None:  # noqa: A003
        return

    def _send_json(self, code: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw.decode("utf-8"))
            return payload if isinstance(payload, dict) else {}
        except json.JSONDecodeError:
            return {}

    def do_GET(self) -> None:  # noqa: N802
        if self.path == "/status":
            self._send_json(200, self.state.status_payload())
            return
        if self.path == "/forecast":
            self._send_json(200, self.state.forecast_payload())
            return
        if self.path == "/checklist":
            self._send_json(200, self.state.checklist_payload())
            return
        if self.path == "/minutes":
            self._send_json(200, self.state.minutes_payload())
            return
        if self.path == "/health":
            self._send_json(200, {"status": "ok"})
            return
        self._send_json(404, {"error": "not_found"})

    def do_POST(self) -> None:  # noqa: N802
        if self.path == "/pause":
            ops = self.state.pause()
            self._send_json(200, {"paused": True, "mode": ops.get("mode", "replay")})
            return

        if self.path == "/resume":
            ops = self.state.resume()
            self._send_json(200, {"paused": False, "mode": ops.get("mode", "replay")})
            return

        if self.path.startswith("/switch-mode"):
            query = parse_qs(urlparse(self.path).query)
            payload = self._read_json_body()
            mode = payload.get("mode") or (query.get("mode") or [""])[0]
            try:
                ops = self.state.switch_mode(str(mode))
            except ValueError as exc:
                self._send_json(409, {"error": "mode_switch_blocked", "detail": str(exc)})
                return
            self._send_json(200, {"mode": ops["mode"], "paused": ops["paused"]})
            return

        if self.path == "/ask":
            payload = self._read_json_body()
            question = str(payload.get("q", "")).strip()
            if not question:
                self._send_json(400, {"error": "missing_question"})
                return
            try:
                self._send_json(200, self.state.ask(question))
            except ValueError as exc:
                self._send_json(400, {"error": "invalid_question", "detail": str(exc)})
            return

        self._send_json(404, {"error": "not_found"})


def serve(
    host: str,
    port: int,
    artifact_dir: Path,
    ops_state_path: Path | None = None,
    binance_status_url: str = "",
) -> None:
    state = ControlPlaneState(
        artifact_dir=artifact_dir,
        ops_state_path=ops_state_path,
        binance_status_url=binance_status_url,
    )

    class Handler(ControlPlaneHandler):
        pass

    Handler.state = state
    server = HTTPServer((host, port), Handler)
    print(f"control_plane_listening=http://{host}:{port}")
    server.serve_forever()


def main() -> int:
    parser = argparse.ArgumentParser(description="Run local engine control-plane server")
    env_binance_status_url = os.environ.get("BINANCE_STATUS_URL", "").strip()
    if not env_binance_status_url:
        stream_url = os.environ.get("BINANCE_STREAM_URL", "").strip().rstrip("/")
        if stream_url:
            env_binance_status_url = f"{stream_url}/status"
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", default=8090, type=int)
    parser.add_argument("--artifact-dir", default="outputs/smoke_replay")
    parser.add_argument("--ops-state", default=str(DEFAULT_STATE_PATH))
    parser.add_argument("--binance-status-url", default=env_binance_status_url)
    args = parser.parse_args()

    serve(
        args.host,
        args.port,
        Path(args.artifact_dir),
        Path(args.ops_state),
        args.binance_status_url,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
