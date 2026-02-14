from __future__ import annotations

import hashlib
import json
import os
import random
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from engine_py.core.state import EngineState, Family, Farm, Holding, JobsOutput, Settlement, StateNode
from engine_py.council.council import CouncilEngine
from engine_py.council.rag_store import RAGStore
from engine_py.execution.fill_models import ExecutionConfig, MarketBar, OrderIntent
from engine_py.execution.router import ExecutionRouter, make_limit_intent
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
        self._data_stale_incident_open = False
        self._last_bar: MarketBar | None = None
        self._last_price = 40_000.0
        self._last_fill_step = -1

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
        staleness = status.get("staleness_s")
        self.state.binance_staleness_s = float(staleness) if isinstance(staleness, (int, float)) else None
        self.state.binance_reconnects_total = int(status.get("reconnects_total", 0) or 0)
        self.state.binance_gaps_detected_total = int(status.get("gaps_detected_total", 0) or 0)
        last_close = status.get("last_kline_close_ts")
        self.state.binance_last_kline_close_ts = str(last_close) if isinstance(last_close, str) else None

        stale_incident = self.state.execution_mode == "local_paper" and ws_state in {"STALE", "DOWN"}
        self.state.execution_enabled = not stale_incident

        if stale_incident and not self._data_stale_incident_open:
            self._append_event(
                {
                    "type": "DATA_STALE",
                    "ts": self._ts(),
                    "step": self.state.step,
                    "payload": {
                        "ws_state": ws_state,
                        "staleness_s": self.state.binance_staleness_s,
                        "reconnects_total": self.state.binance_reconnects_total,
                        "gaps_detected_total": self.state.binance_gaps_detected_total,
                    },
                }
            )
            self._data_stale_incident_open = True
        elif (not stale_incident) and self._data_stale_incident_open:
            self._append_event(
                {
                    "type": "DATA_RECOVERED",
                    "ts": self._ts(),
                    "step": self.state.step,
                    "payload": {
                        "ws_state": ws_state,
                        "last_kline_close_ts": self.state.binance_last_kline_close_ts,
                    },
                }
            )
            self._data_stale_incident_open = False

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

    def tick_sim(self) -> dict:
        if self.state.paused:
            return {"type": "ENGINE_PAUSED", "ts": self._ts(), "step": self.state.step, "payload": {"paused": True}}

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
                    intent = OrderIntent(
                        farm_id=self.state.farms[0].id,
                        symbol=self._trading_symbol,
                        side="BUY" if desired_sign > 0 else "SELL",
                        qty=0.01,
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
