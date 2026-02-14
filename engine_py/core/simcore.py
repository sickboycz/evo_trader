from __future__ import annotations

import hashlib
import json
import os
import random
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

from engine_py.core.state import EngineState, Family, Farm, Holding, JobsOutput, Settlement, StateNode
from engine_py.council.council import CouncilEngine
from engine_py.council.rag_store import RAGStore
from engine_py.execution.fill_models import ExecutionConfig, MarketBar, OrderIntent
from engine_py.execution.router import ExecutionRouter, make_limit_intent
from engine_py.feed_quality import (
    FEED_QUALITY_DEGRADED,
    FEED_QUALITY_DOWN,
    FEED_QUALITY_HEALTHY,
    FEED_QUALITY_STALE,
    FeedQualityConfig,
    classify_feed_quality,
    worse_feed_quality,
)
from engine_py.policy.symbols import parse_stable_quotes, validate_btc_stable_symbol


class DeterministicIdGen:
    def __init__(self, seed: int) -> None:
        self.seed = seed
        self._counters: dict[str, int] = {}

    def next(self, namespace: str) -> str:
        count = self._counters.get(namespace, 0) + 1
        self._counters[namespace] = count
        return f"{namespace}_{self.seed}_{count:04d}"


class RNGStreams:
    def __init__(self, seed: int) -> None:
        self.seed = seed

    def stream(self, name: str) -> random.Random:
        digest = hashlib.sha256(f"{self.seed}:{name}".encode("utf-8")).hexdigest()
        stream_seed = int(digest[:16], 16)
        return random.Random(stream_seed)


@dataclass(frozen=True)
class EngineConfig:
    sim_tick_minutes: int = 1
    generation_interval_minutes: int = 30
    council_interval_minutes: int = 1440


class Engine:
    def __init__(
        self,
        seed: int,
        mode: str = "replay",
        config: EngineConfig | None = None,
        digest_path: Path | None = None,
        rag_root: Path | None = None,
        execution_config: ExecutionConfig | None = None,
        strategy_hysteresis: float = 0.0003,
        strategy_min_hold_steps: int = 2,
        market_status_provider: Callable[[], dict[str, Any]] | None = None,
        clock: Callable[[], float] | None = None,
        market_data_gate_enabled: bool | None = None,
        ws_ready_states: set[str] | None = None,
        ws_stale_s: float | None = None,
        ws_gap_tolerance_s: float | None = None,
        gap_hard_count_5m: int | None = None,
        degraded_exposure_cap: float | None = None,
        degraded_trade_budget_factor: float | None = None,
        status_seq_stall_s: float | None = None,
        status_seq_hard_stall_s: float | None = None,
        stall_s: float | None = None,
        ops_event_log_path: Path | None = None,
    ) -> None:
        self.seed = seed
        self.config = config or EngineConfig()
        run_id = f"run_seed_{seed}"
        self.idgen = DeterministicIdGen(seed=seed)
        self.rng_streams = RNGStreams(seed=seed)
        self.rng_sim = self.rng_streams.stream("sim")
        self.rng_generation = self.rng_streams.stream("generation")
        runtime_exec_cfg = execution_config or ExecutionConfig(
            maker_fee_bps=float(os.environ.get("MAKER_FEE_BPS", "2.0")),
            taker_fee_bps=float(os.environ.get("TAKER_FEE_BPS", "10.0")),
            slippage_k=float(os.environ.get("SLIPPAGE_K", "0.12")),
            slippage_max=float(os.environ.get("SLIPPAGE_MAX", "0.0025")),
            latency_steps=int(os.environ.get("LATENCY_STEPS", "1")),
            limit_ttl_steps=int(os.environ.get("LIMIT_TTL_STEPS", "3")),
            limit_offset_bps=float(os.environ.get("LIMIT_OFFSET_BPS", "5.0")),
            exec_mode_default=os.environ.get("EXEC_MODE_DEFAULT", "market").strip().lower(),
        )
        self.router = ExecutionRouter(config=runtime_exec_cfg)
        self.council = CouncilEngine()
        self.rag_store = RAGStore(root=rag_root or self._default_rag_root(run_id=run_id))
        self.digest_path = digest_path

        self._strategy_hysteresis = max(0.0, strategy_hysteresis)
        self._strategy_min_hold_steps = max(0, strategy_min_hold_steps)
        self._clock = clock or time.time
        self._market_status_provider = market_status_provider
        env_gate_enabled = os.environ.get("ENGINE_FEED_GATE_ENABLED", "1").strip().lower() in {"1", "true", "yes", "on"}
        default_gate_enabled = mode in {"paper", "live"} and env_gate_enabled
        self._market_data_gate_enabled = default_gate_enabled if market_data_gate_enabled is None else bool(market_data_gate_enabled)
        env_ready_states = {
            part.strip().upper()
            for part in os.environ.get("MARKET_READY_WS_STATES", "HEALTHY,DEGRADED").split(",")
            if part.strip()
        }
        self._ws_ready_states = ws_ready_states or (env_ready_states if env_ready_states else {"HEALTHY", "DEGRADED"})
        self._ws_stale_s = float(os.environ.get("WS_STALE_S", "15")) if ws_stale_s is None else float(ws_stale_s)
        self._ws_gap_tolerance_s = (
            float(os.environ.get("WS_GAP_TOLERANCE_S", "70")) if ws_gap_tolerance_s is None else float(ws_gap_tolerance_s)
        )
        self._gap_hard_count_5m = int(os.environ.get("GAP_HARD_COUNT_5M", "3")) if gap_hard_count_5m is None else int(gap_hard_count_5m)
        self._degraded_exposure_cap = (
            float(os.environ.get("DEGRADED_EXPOSURE_CAP", "0.25"))
            if degraded_exposure_cap is None
            else float(degraded_exposure_cap)
        )
        self._degraded_trade_budget_factor = (
            float(os.environ.get("DEGRADED_TRADE_BUDGET_FACTOR", "0.5"))
            if degraded_trade_budget_factor is None
            else float(degraded_trade_budget_factor)
        )
        self._status_seq_stall_s = (
            float(os.environ.get("STATUS_SEQ_STALL_S", "5")) if status_seq_stall_s is None else float(status_seq_stall_s)
        )
        self._status_seq_hard_stall_s = (
            float(os.environ.get("STATUS_SEQ_HARD_STALL_S", "15"))
            if status_seq_hard_stall_s is None
            else float(status_seq_hard_stall_s)
        )
        self._stall_s = float(os.environ.get("STALL_S", "30")) if stall_s is None else float(stall_s)
        self._ops_event_log_path = ops_event_log_path or Path(
            os.environ.get("OPS_EVENT_LOG_PATH", "outputs/ops/control_plane_events.ndjson")
        )
        self._last_market_close_epoch: float | None = None
        self._last_market_close_advanced_wall_ts = 0.0
        self._last_sim_stepped_market_close_epoch: float | None = None
        stable_quotes = parse_stable_quotes(os.environ.get("STABLECOIN_QUOTES", ""))
        trading_symbol = os.environ.get("TRADING_SYMBOL", "BTCUSDT").strip().upper()
        validate_btc_stable_symbol(trading_symbol, stable_quotes)
        self._trading_symbol = trading_symbol
        self._stable_quotes = stable_quotes

        family = Family(id=self.idgen.next("family"), name="Core Family")
        state_node = StateNode(id=self.idgen.next("state"), name="Core State", family_id=family.id)
        farm = Farm(
            id=self.idgen.next("farm"),
            name="BTC Farm",
            state_id=state_node.id,
            farm_type="core",
            eth_unlocked=True,
            holding=Holding(symbol=self._trading_symbol, qty=0.0, avg_price=0.0),
        )
        settlement = Settlement(
            village_id=self.idgen.next("village"),
            town_id=self.idgen.next("town"),
            city_id=self.idgen.next("city"),
            state_id=state_node.id,
        )
        self.state = EngineState(
            run_id=run_id,
            mode=mode,
            seed=seed,
            families=[family],
            states=[state_node],
            farms=[farm],
            settlement=settlement,
            jobs=JobsOutput(quant_output=0.5, risk_output=0.5, ops_output=0.5),
            venue_mode=os.environ.get("VENUE_MODE", "market_data_only").strip(),
            execution_mode=os.environ.get("EXECUTION_MODE", "local_paper").strip(),
            live_trading_enabled=os.environ.get("LIVE_TRADING_ENABLED", "0").strip() in {"1", "true", "yes", "on"},
            binance_marketdata_only=os.environ.get("BINANCE_MARKETDATA_ONLY", "1").strip().lower() in {"1", "true", "yes", "on"},
            trading_symbol=self._trading_symbol,
            stablecoin_quotes=list(self._stable_quotes),
        )
        if self.state.venue_mode == "market_data_only" and self.state.execution_mode != "local_paper":
            raise ValueError("EXECUTION_MODE must be local_paper when VENUE_MODE=market_data_only")
        if self.state.live_trading_enabled:
            raise ValueError("LIVE_TRADING_ENABLED must be disabled")
        self._t0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
        self._last_event_hash: str | None = None
        self._last_bar: MarketBar | None = None
        self._last_price = 40_000.0
        self._last_fill_step = -1
        self.state.last_sim_step_advanced_wall_ts = self._clock() if self._market_data_gate_enabled else 0.0
        if self._market_data_gate_enabled:
            self.state.execution_frozen = True
            self.state.frozen_reason = "DATA_STALE"
            self.state.execution_enabled = False
            self.state.binance_feed_quality_state = FEED_QUALITY_STALE

        self._append_event(
            {
                "type": "SETTLEMENT_FORMED",
                "ts": self._ts(),
                "step": self.state.step,
                "payload": {
                    "village_id": settlement.village_id,
                    "town_id": settlement.town_id,
                    "city_id": settlement.city_id,
                    "state_id": settlement.state_id,
                },
            }
        )
        self._append_event(
            {
                "type": "POLICY_UPDATE",
                "ts": self._ts(),
                "step": self.state.step,
                "payload": {
                    "farm_only_trading": True,
                    "eth_unlock": True,
                    "venue_mode": self.state.venue_mode,
                    "execution_mode": self.state.execution_mode,
                    "binance_marketdata_only": self.state.binance_marketdata_only,
                    "live_trading_enabled": self.state.live_trading_enabled,
                    "trading_symbol": self._trading_symbol,
                    "stablecoin_quotes": list(self._stable_quotes),
                },
            }
        )

    def _default_rag_root(self, run_id: str) -> Path:
        return Path("outputs") / "rag" / run_id

    def _ts(self) -> str:
        ts = self._t0 + timedelta(minutes=self.state.step * self.config.sim_tick_minutes)
        return ts.isoformat().replace("+00:00", "Z")

    def _append_event(self, event: dict) -> None:
        if self._last_event_hash is not None:
            event["hash_prev"] = self._last_event_hash
        encoded = json.dumps(event, sort_keys=True, separators=(",", ":")).encode("utf-8")
        self._last_event_hash = hashlib.sha256(encoded).hexdigest()
        self.state.append_event(event)

    @staticmethod
    def _parse_iso_ts(raw: str | None) -> float | None:
        if not isinstance(raw, str) or not raw.strip():
            return None
        try:
            return datetime.fromisoformat(raw.replace("Z", "+00:00")).timestamp()
        except ValueError:
            return None

    @staticmethod
    def _float_or_none(value: Any) -> float | None:
        if isinstance(value, (int, float)):
            return float(value)
        return None

    def _append_ops_incident(self, event: dict[str, Any]) -> None:
        events_path = self._ops_event_log_path
        events: list[dict[str, Any]] = []
        if events_path.exists():
            for line in events_path.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                try:
                    events.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
        out = {"type": event["type"], "ts": event["ts"], "step": event["step"], "payload": event["payload"]}
        if events:
            previous = dict(events[-1])
            encoded = json.dumps(previous, sort_keys=True, separators=(",", ":")).encode("utf-8")
            out["hash_prev"] = hashlib.sha256(encoded).hexdigest()
        events_path.parent.mkdir(parents=True, exist_ok=True)
        with events_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(out, sort_keys=True) + "\n")

    def _emit_incident(self, event_type: str, payload: dict[str, Any]) -> None:
        event = {
            "type": event_type,
            "ts": self._ts(),
            "step": self.state.step,
            "payload": payload,
        }
        self._append_event(event)
        self._append_ops_incident(event)

    def _set_execution_frozen(self, reason: str | None) -> None:
        self.state.execution_frozen = reason is not None
        self.state.frozen_reason = reason
        self.state.execution_enabled = not self.state.execution_frozen

    def _handle_data_stale_incident(self) -> None:
        if not self.state.data_stale_incident_active:
            self._emit_incident(
                "DATA_STALE",
                {
                    "ws_state": self.state.binance_ws_state,
                    "staleness_s": self.state.binance_staleness_s,
                    "reconnects_total": self.state.binance_reconnects_total,
                    "gaps_detected_total": self.state.binance_gaps_detected_total,
                    "last_kline_close_ts": self.state.last_market_bar_close_ts,
                },
            )
            self.state.data_stale_incident_active = True

    def _handle_data_recovered_incident(self) -> None:
        if self.state.data_stale_incident_active:
            self._emit_incident(
                "DATA_RECOVERED",
                {
                    "ws_state": self.state.binance_ws_state,
                    "last_kline_close_ts": self.state.last_market_bar_close_ts,
                },
            )
            self.state.data_stale_incident_active = False

    def _handle_data_degraded_incident(self) -> None:
        if self.state.data_degraded_incident_active:
            return
        self._emit_incident(
            "DATA_DEGRADED",
            {
                "ws_state": self.state.binance_ws_state,
                "feed_quality_state": self.state.binance_feed_quality_state,
                "staleness_s": self.state.binance_staleness_s,
                "gaps_detected_5m": self.state.binance_gaps_detected_5m,
                "degraded_exposure_cap": self._degraded_exposure_cap,
                "degraded_trade_budget_factor": self._degraded_trade_budget_factor,
            },
        )
        self.state.data_degraded_incident_active = True

    def _handle_data_healthy_incident(self) -> None:
        if not self.state.data_degraded_incident_active:
            return
        self._emit_incident(
            "DATA_HEALTHY",
            {
                "ws_state": self.state.binance_ws_state,
                "feed_quality_state": self.state.binance_feed_quality_state,
                "staleness_s": self.state.binance_staleness_s,
            },
        )
        self.state.data_degraded_incident_active = False

    def _handle_stall_incident(self, now_wall_ts: float) -> None:
        if self.state.stall_incident_active:
            return
        self._emit_incident(
            "SIM_STALL",
            {
                "last_sim_step": self.state.step,
                "last_sim_bar_close_ts": self.state.last_sim_bar_close_ts,
                "last_market_bar_close_ts": self.state.last_market_bar_close_ts,
                "wallclock_ts": datetime.fromtimestamp(now_wall_ts, tz=timezone.utc).isoformat().replace("+00:00", "Z"),
            },
        )
        self.state.stall_incident_active = True
        self._set_execution_frozen("SIM_STALL")

    def _clear_stall_incident(self) -> None:
        if not self.state.stall_incident_active:
            return
        self._emit_incident(
            "SIM_RESUMED",
            {
                "last_sim_step": self.state.step,
                "last_market_bar_close_ts": self.state.last_market_bar_close_ts,
            },
        )
        self.state.stall_incident_active = False
        if self.state.frozen_reason == "SIM_STALL":
            self._set_execution_frozen(None)

    def _has_new_closed_bar(self) -> bool:
        if self._last_market_close_epoch is None:
            return False
        if self._last_sim_stepped_market_close_epoch is None:
            return True
        return self._last_market_close_epoch > self._last_sim_stepped_market_close_epoch

    def _feed_quality_from_state(self, now_wall_ts: float) -> str:
        feed_quality_state = classify_feed_quality(
            self.state.binance_staleness_s,
            self.state.binance_gaps_detected_5m,
            down=self.state.binance_ws_state == FEED_QUALITY_DOWN,
            config=FeedQualityConfig(stale_s=self._ws_stale_s, gap_hard_count_5m=self._gap_hard_count_5m),
        )
        if self.state.binance_ws_state in {FEED_QUALITY_HEALTHY, FEED_QUALITY_DEGRADED, FEED_QUALITY_STALE, FEED_QUALITY_DOWN}:
            feed_quality_state = worse_feed_quality(feed_quality_state, self.state.binance_ws_state)

        close_adv_ok = (
            self.state.last_market_bar_close_ts is not None
            and self._last_market_close_advanced_wall_ts > 0.0
            and (now_wall_ts - self._last_market_close_advanced_wall_ts) <= self._ws_gap_tolerance_s
        )
        if feed_quality_state != FEED_QUALITY_DOWN and not close_adv_ok:
            feed_quality_state = FEED_QUALITY_STALE

        if (
            feed_quality_state in {FEED_QUALITY_HEALTHY, FEED_QUALITY_DEGRADED}
            and self.state.binance_staleness_s is not None
            and self.state.binance_staleness_s <= self._ws_stale_s
            and self.state.binance_last_seen_wall_ts is not None
        ):
            seq_stall_age = max(0.0, now_wall_ts - self.state.binance_last_seen_wall_ts)
            if seq_stall_age >= self._status_seq_hard_stall_s:
                feed_quality_state = FEED_QUALITY_STALE
            elif seq_stall_age >= self._status_seq_stall_s:
                feed_quality_state = FEED_QUALITY_DEGRADED
        return feed_quality_state

    def _poll_market_status(self) -> None:
        if self._market_status_provider is None:
            return
        try:
            payload = self._market_status_provider()
            if isinstance(payload, dict):
                self.update_market_data_status(payload)
            else:
                self.update_market_data_status({"ws_state": "DOWN", "staleness_s": None})
        except Exception:
            self.update_market_data_status({"ws_state": "DOWN", "staleness_s": None})

    def _generate_bar(self) -> MarketBar:
        open_price = self._last_price
        drift = self.rng_sim.uniform(-0.0035, 0.0035)
        close_price = max(1e-6, open_price * (1.0 + drift))
        spread = abs(self.rng_sim.uniform(0.00025, 0.0025))
        high = max(open_price, close_price) * (1.0 + spread)
        low = min(open_price, close_price) * (1.0 - spread)
        self._last_price = close_price
        return MarketBar(ts=self._ts(), open=open_price, high=high, low=low, close=close_price)

    def update_market_data_status(self, status: dict[str, Any]) -> None:
        ws_state = str(status.get("ws_state", "UNKNOWN")).upper()
        self.state.binance_ws_state = ws_state
        self.state.binance_staleness_s = self._float_or_none(status.get("staleness_s"))
        self.state.binance_reconnects_total = int(status.get("reconnects_total", 0) or 0)
        self.state.binance_gaps_detected_total = int(status.get("gaps_detected_total", 0) or 0)
        self.state.binance_gaps_detected_5m = int(status.get("gaps_detected_5m", 0) or 0)

        raw_instance_id = status.get("instance_id")
        instance_id = raw_instance_id.strip() if isinstance(raw_instance_id, str) and raw_instance_id.strip() else None
        raw_started_at_ts = status.get("started_at_ts")
        started_at_ts = raw_started_at_ts.strip() if isinstance(raw_started_at_ts, str) and raw_started_at_ts.strip() else None
        status_seq_raw = status.get("status_seq")
        status_seq = int(status_seq_raw) if isinstance(status_seq_raw, (int, float)) else None
        now_wall_ts = self._clock()

        previous_instance_id = self.state.binance_instance_id_last
        if instance_id and previous_instance_id and instance_id != previous_instance_id:
            self.state.binance_restart_count += 1
            self._emit_incident(
                "SIDECAR_RESTARTED",
                {
                    "previous_instance_id": previous_instance_id,
                    "instance_id": instance_id,
                    "started_at_ts": started_at_ts,
                    "restart_count": self.state.binance_restart_count,
                },
            )

        if instance_id is not None:
            self.state.binance_instance_id_last = instance_id
        if started_at_ts is not None:
            self.state.binance_instance_started_at_last = started_at_ts

        previous_status_seq = self.state.binance_status_seq_last
        if status_seq is not None:
            if previous_status_seq is None or status_seq > previous_status_seq:
                self.state.binance_last_seen_wall_ts = now_wall_ts
            self.state.binance_status_seq_last = status_seq

        last_close = status.get("last_kline_close_ts")
        if isinstance(last_close, str):
            self.state.binance_last_kline_close_ts = last_close
            self.state.last_market_bar_close_ts = last_close
            close_epoch = self._parse_iso_ts(last_close)
            if close_epoch is not None:
                if self._last_market_close_epoch is None or close_epoch > self._last_market_close_epoch:
                    self._last_market_close_epoch = close_epoch
                    self._last_market_close_advanced_wall_ts = self._clock()
        else:
            self.state.binance_last_kline_close_ts = None
            self.state.last_market_bar_close_ts = None

        self.state.binance_feed_quality_state = self._feed_quality_from_state(now_wall_ts)
        self.state.market_data_ready = self.state.binance_feed_quality_state in {FEED_QUALITY_HEALTHY, FEED_QUALITY_DEGRADED}

        if self.state.binance_feed_quality_state in {FEED_QUALITY_STALE, FEED_QUALITY_DOWN}:
            self._handle_data_stale_incident()
            self.state.data_degraded_incident_active = False
            if self._market_data_gate_enabled:
                self._set_execution_frozen("DATA_STALE")
        elif self.state.binance_feed_quality_state == FEED_QUALITY_DEGRADED:
            self._handle_data_recovered_incident()
            self._handle_data_degraded_incident()
            if self._market_data_gate_enabled and self.state.frozen_reason == "DATA_STALE":
                self._set_execution_frozen(None)
        else:
            self._handle_data_recovered_incident()
            self._handle_data_healthy_incident()
            if self._market_data_gate_enabled and self.state.frozen_reason == "DATA_STALE":
                self._set_execution_frozen(None)

    def _emit_fill_event(self, fill, reason: str) -> None:
        self._append_event(
            {
                "type": "FARM_FILL",
                "ts": self._ts(),
                "step": self.state.step,
                "payload": {
                    "symbol": self.state.farms[0].holding.symbol,
                    "side": "BUY" if fill.filled_qty > 0 else "SELL",
                    "qty": abs(fill.filled_qty),
                    "fill_price": round(fill.fill_price, 6),
                    "fee": round(fill.fee_paid, 8),
                    "slippage": round(fill.slippage_paid, 8),
                    "latency_steps": fill.latency_steps,
                    "order_type": fill.order_type,
                    "notional": round(fill.notional, 6),
                    "reason": reason,
                },
            }
        )

        before = fill.position_before
        after = fill.position_after
        before_sign = 0 if abs(before) < 1e-12 else (1 if before > 0 else -1)
        after_sign = 0 if abs(after) < 1e-12 else (1 if after > 0 else -1)

        if before_sign != 0 and (after_sign == 0 or after_sign != before_sign):
            self._append_event(
                {
                    "type": "FARM_TRADE_CLOSE",
                    "ts": self._ts(),
                    "step": self.state.step,
                    "payload": {
                        "symbol": self.state.farms[0].holding.symbol,
                        "position_before": round(before, 8),
                        "position_after": round(after, 8),
                    },
                }
            )
        if after_sign != 0 and (before_sign == 0 or after_sign != before_sign):
            self._append_event(
                {
                    "type": "FARM_TRADE_OPEN",
                    "ts": self._ts(),
                    "step": self.state.step,
                    "payload": {
                        "symbol": self.state.farms[0].holding.symbol,
                        "position_before": round(before, 8),
                        "position_after": round(after, 8),
                    },
                }
            )

        self._append_event(
            {
                "type": "TRADE",
                "ts": self._ts(),
                "step": self.state.step,
                "payload": {
                    "accepted": True,
                    "reason": reason,
                    "farm_id": self.state.farms[0].id,
                    "symbol": self.state.farms[0].holding.symbol,
                    "fill_price": round(fill.fill_price, 6),
                    "filled_qty": fill.filled_qty,
                    "notional": round(fill.notional, 6),
                    "order_type": fill.order_type,
                },
            }
        )
        self._last_fill_step = self.state.step

    def _record_step_advanced(self, now_wall_ts: float) -> None:
        self.state.last_sim_step_advanced_wall_ts = now_wall_ts if self._market_data_gate_enabled else float(self.state.step)
        self.state.last_sim_bar_close_ts = self.state.last_market_bar_close_ts
        if self._last_market_close_epoch is not None:
            self._last_sim_stepped_market_close_epoch = self._last_market_close_epoch
        self._clear_stall_incident()

    def _frozen_payload(self) -> dict[str, Any]:
        return {
            "frozen_reason": self.state.frozen_reason,
            "market_data_ready": self.state.market_data_ready,
            "feed_quality_state": self.state.binance_feed_quality_state,
            "ws_state": self.state.binance_ws_state,
            "staleness_s": self.state.binance_staleness_s,
            "last_market_bar_close_ts": self.state.last_market_bar_close_ts,
            "last_sim_bar_close_ts": self.state.last_sim_bar_close_ts,
            "binance_restart_count": self.state.binance_restart_count,
        }

    def _degraded_trade_qty(self, base_qty: float) -> float:
        if self.state.binance_feed_quality_state != FEED_QUALITY_DEGRADED:
            return base_qty
        factor = min(1.0, max(0.0, self._degraded_trade_budget_factor))
        return max(0.0, base_qty * factor)

    def _cap_qty_for_exposure(self, desired_sign: int, current_qty: float, decision_price: float, desired_qty: float) -> float:
        if self.state.binance_feed_quality_state != FEED_QUALITY_DEGRADED:
            return desired_qty
        if decision_price <= 0:
            return 0.0
        max_abs_qty = max(0.0, (self.state.sim_nav * max(0.0, self._degraded_exposure_cap)) / decision_price)
        target_qty = current_qty + (desired_sign * desired_qty)
        capped_target = max(-max_abs_qty, min(max_abs_qty, target_qty))
        capped_qty = abs(capped_target - current_qty)
        return max(0.0, capped_qty)

    def tick_sim(self) -> dict:
        if self.state.paused:
            return {"type": "ENGINE_PAUSED", "ts": self._ts(), "step": self.state.step, "payload": {"paused": True}}

        if self._market_data_gate_enabled:
            self._poll_market_status()
            now_wall_ts = self._clock()
            self.state.binance_feed_quality_state = self._feed_quality_from_state(now_wall_ts)
            self.state.market_data_ready = self.state.binance_feed_quality_state in {FEED_QUALITY_HEALTHY, FEED_QUALITY_DEGRADED}

            if self.state.binance_feed_quality_state in {FEED_QUALITY_STALE, FEED_QUALITY_DOWN}:
                self._handle_data_stale_incident()
                self._set_execution_frozen("DATA_STALE")
                return {"type": "ENGINE_FROZEN", "ts": self._ts(), "step": self.state.step, "payload": self._frozen_payload()}

            self._handle_data_recovered_incident()
            if self.state.binance_feed_quality_state == FEED_QUALITY_DEGRADED:
                self._handle_data_degraded_incident()
            elif self.state.binance_feed_quality_state == FEED_QUALITY_HEALTHY:
                self._handle_data_healthy_incident()
            if self.state.frozen_reason == "DATA_STALE":
                self._set_execution_frozen(None)

            if not self._has_new_closed_bar():
                stall_elapsed = now_wall_ts - self.state.last_sim_step_advanced_wall_ts
                if stall_elapsed >= self._stall_s:
                    self._handle_stall_incident(now_wall_ts)
                if self.state.execution_frozen:
                    return {"type": "ENGINE_FROZEN", "ts": self._ts(), "step": self.state.step, "payload": self._frozen_payload()}
                return {
                    "type": "ENGINE_WAITING_FOR_BAR",
                    "ts": self._ts(),
                    "step": self.state.step,
                    "payload": self._frozen_payload(),
                }

            if self.state.frozen_reason == "SIM_STALL":
                self._set_execution_frozen(None)

        self.state.execution_enabled = not self.state.execution_frozen
        self.state.step += 1
        bar = self._generate_bar()

        if self.state.execution_enabled:
            for decision in self.router.on_bar(self.state, bar):
                if decision.accepted and decision.fill is not None:
                    self._emit_fill_event(decision.fill, decision.reason)
                elif not decision.accepted:
                    self._append_event(
                        {
                            "type": "FARM_TRADE_CLOSE",
                            "ts": self._ts(),
                            "step": self.state.step,
                            "payload": {"reason": decision.reason, "status": "cancelled"},
                        }
                    )

        nav_mark_delta = (bar.close - bar.open) * self.state.farms[0].holding.qty
        self.state.sim_nav += nav_mark_delta
        self.state.food_reserve += 1.5

        moodix = ((self.seed + self.state.step) % 100) / 100.0
        risk_score = self.state.step / max(1, self.config.council_interval_minutes)
        fee_drag = self.state.total_fees_paid / max(self.state.sim_nav, 1.0)
        slippage_drag = self.state.total_slippage_paid / max(self.state.sim_nav, 1.0)
        turnover_per_day = self.state.turnover_notional_total / max(1, self.state.day + 1)

        event = {
            "type": "tick.close",
            "ts": self._ts(),
            "step": self.state.step,
            "payload": {
                "sim_nav": round(self.state.sim_nav, 2),
                "food_reserve": round(self.state.food_reserve, 2),
                "moodix_score": round(moodix, 6),
                "risk_score": round(risk_score, 6),
                "fee_drag": round(fee_drag, 8),
                "slippage_drag": round(slippage_drag, 8),
                "turnover_per_day": round(turnover_per_day, 6),
                "trades_today": self.state.trades_today,
            },
        }
        self._append_event(event)

        if self.state.execution_enabled and self._last_bar is not None and self.state.step % 2 == 0:
            momentum = (self._last_bar.close - self._last_bar.open) / max(self._last_bar.open, 1e-6)
            if abs(momentum) >= self._strategy_hysteresis:
                desired_sign = 1 if momentum > 0 else -1
                current_qty = self.state.farms[0].holding.qty
                current_sign = 0 if abs(current_qty) < 1e-12 else (1 if current_qty > 0 else -1)

                if (
                    current_sign != 0
                    and desired_sign != current_sign
                    and self._last_fill_step >= 0
                    and (self.state.step - self._last_fill_step) < self._strategy_min_hold_steps
                ):
                    self._append_event(
                        {
                            "type": "FARM_TRADE_OPEN",
                            "ts": self._ts(),
                            "step": self.state.step,
                            "payload": {"status": "rejected", "reason": "min_hold_hysteresis"},
                        }
                    )
                else:
                    base_qty = 0.01
                    trade_budget_qty = self._degraded_trade_qty(base_qty)
                    capped_qty = self._cap_qty_for_exposure(
                        desired_sign=desired_sign,
                        current_qty=current_qty,
                        decision_price=max(self._last_bar.close, 1e-6),
                        desired_qty=trade_budget_qty,
                    )
                    if capped_qty <= 1e-10:
                        self._append_event(
                            {
                                "type": "FARM_TRADE_OPEN",
                                "ts": self._ts(),
                                "step": self.state.step,
                                "payload": {"status": "rejected", "reason": "degraded_exposure_cap"},
                            }
                        )
                    else:
                        intent = OrderIntent(
                            farm_id=self.state.farms[0].id,
                            symbol=self._trading_symbol,
                            side="BUY" if desired_sign > 0 else "SELL",
                            qty=capped_qty,
                            submitted_step=self.state.step,
                            submitted_ts=self._ts(),
                            order_type=self.router.config.exec_mode_default,
                        )
                        intent = make_limit_intent(intent, self._last_bar, self.router.config)
                        decision = self.router.submit(self.state, intent, decision_bar=self._last_bar)
                        self._append_event(
                            {
                                "type": "FARM_TRADE_OPEN",
                                "ts": self._ts(),
                                "step": self.state.step,
                                "payload": {
                                    "status": "accepted" if decision.accepted else "rejected",
                                    "reason": decision.reason,
                                    "symbol": intent.symbol,
                                    "side": intent.side,
                                    "qty": intent.qty,
                                    "order_type": intent.order_type,
                                    "limit_price": round(intent.limit_price, 6) if intent.limit_price is not None else None,
                                },
                            }
                        )

        self._last_bar = bar

        if self.state.step % self.config.generation_interval_minutes == 0:
            self.tick_generation()

        if self.state.step % self.config.council_interval_minutes == 0:
            self.tick_council_daily()

        self._record_step_advanced(self._clock())
        return event

    def tick_generation(self) -> dict:
        self.state.jobs.quant_output = round(self.rng_generation.uniform(0.2, 0.9), 6)
        self.state.jobs.risk_output = round(self.rng_generation.uniform(0.2, 0.9), 6)
        self.state.jobs.ops_output = round(self.rng_generation.uniform(0.2, 0.9), 6)

        event = {
            "type": "GENERATION_TICK",
            "ts": self._ts(),
            "step": self.state.step,
            "payload": {
                "quant_output": self.state.jobs.quant_output,
                "risk_output": self.state.jobs.risk_output,
                "ops_output": self.state.jobs.ops_output,
            },
        }
        self._append_event(event)
        return event

    def tick_council_daily(self) -> list[dict]:
        moodix = ((self.seed + self.state.step) % 100) / 100.0
        digest_summary = ""
        if self.digest_path is not None and self.digest_path.exists():
            try:
                digest_payload = json.loads(self.digest_path.read_text(encoding="utf-8"))
                digest_summary = str(digest_payload.get("summary", ""))[:160]
                self.rag_store.add_document("digest_runtime", json.dumps(digest_payload), {"source": str(self.digest_path)})
            except Exception:
                digest_summary = ""
        events, _minutes, _decision = self.council.daily_meeting(
            step=self.state.step,
            moodix_score=moodix,
            rag_store=self.rag_store,
            digest_summary=digest_summary,
        )
        for event in events:
            event["ts"] = self._ts()
            event["step"] = self.state.step
            self._append_event(event)
        self.state.day += 1
        self.state.orders_today = 0
        self.state.trades_today = 0
        self.state.baseline_nav_today = self.state.sim_nav
        return events

    def run_steps(self, steps: int) -> None:
        for _ in range(steps):
            self.tick_sim()

    def serialize_snapshot(self) -> dict:
        payload = self.state.to_dict()
        payload["snapshot_hash"] = self.snapshot_hash()
        return payload

    def serialize_snapshot_json(self) -> str:
        return json.dumps(self.serialize_snapshot(), sort_keys=True, separators=(",", ":"))

    def timestamp_for_step(self, step: int) -> str:
        ts = self._t0 + timedelta(minutes=step * self.config.sim_tick_minutes)
        return ts.isoformat().replace("+00:00", "Z")

    def snapshot_hash(self) -> str:
        return self.state.snapshot_hash()
