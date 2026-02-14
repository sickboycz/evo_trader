from __future__ import annotations

import hashlib
import json
import random
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from engine_py.core.state import EngineState, Family, Farm, Holding, JobsOutput, Settlement, StateNode
from engine_py.council.council import CouncilEngine
from engine_py.council.rag_store import RAGStore
from engine_py.execution.fill_models import OrderIntent
from engine_py.execution.router import ExecutionRouter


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
    ) -> None:
        self.seed = seed
        self.config = config or EngineConfig()
        run_id = f"run_seed_{seed}"
        self.idgen = DeterministicIdGen(seed=seed)
        self.rng_streams = RNGStreams(seed=seed)
        self.rng_sim = self.rng_streams.stream("sim")
        self.rng_generation = self.rng_streams.stream("generation")
        self.router = ExecutionRouter()
        self.council = CouncilEngine()
        self.rag_store = RAGStore(root=rag_root or self._default_rag_root(run_id=run_id))
        self.digest_path = digest_path

        family = Family(id=self.idgen.next("family"), name="Core Family")
        state_node = StateNode(id=self.idgen.next("state"), name="Core State", family_id=family.id)
        farm = Farm(
            id=self.idgen.next("farm"),
            name="BTC Farm",
            state_id=state_node.id,
            farm_type="core",
            eth_unlocked=True,
            holding=Holding(symbol="BTCUSDT", qty=0.0, avg_price=0.0),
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
        )
        self._t0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
        self._last_event_hash: str | None = None
        self._data_stale_incident_open = False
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
                "payload": {"farm_only_trading": True, "eth_unlock": True},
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

    def update_market_data_status(self, status: dict[str, Any]) -> None:
        ws_state = str(status.get("ws_state", "UNKNOWN")).upper()
        self.state.binance_ws_state = ws_state
        staleness = status.get("staleness_s")
        self.state.binance_staleness_s = float(staleness) if isinstance(staleness, (int, float)) else None
        self.state.binance_reconnects_total = int(status.get("reconnects_total", 0) or 0)
        self.state.binance_gaps_detected_total = int(status.get("gaps_detected_total", 0) or 0)
        last_close = status.get("last_kline_close_ts")
        self.state.binance_last_kline_close_ts = str(last_close) if isinstance(last_close, str) else None

        stale_incident = self.state.mode in {"paper", "live"} and ws_state in {"STALE", "DOWN"}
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

    def tick_sim(self) -> dict:
        if self.state.paused:
            return {"type": "ENGINE_PAUSED", "ts": self._ts(), "step": self.state.step, "payload": {"paused": True}}

        self.state.step += 1
        delta = self.rng_sim.choice([-1.0, -0.5, 0.5, 1.0]) * 9.75
        self.state.sim_nav += delta
        self.state.food_reserve += 1.5

        moodix = ((self.seed + self.state.step) % 100) / 100.0
        risk_score = self.state.step / max(1, self.config.council_interval_minutes)

        event = {
            "type": "tick.close",
            "ts": self._ts(),
            "step": self.state.step,
            "payload": {
                "sim_nav": round(self.state.sim_nav, 2),
                "food_reserve": round(self.state.food_reserve, 2),
                "moodix_score": round(moodix, 6),
                "risk_score": round(risk_score, 6),
            },
        }
        self._append_event(event)

        if self.state.step % 2 == 0 and self.state.execution_enabled:
            intent = OrderIntent(
                farm_id=self.state.farms[0].id,
                symbol="BTCUSDT",
                side="BUY" if (self.state.step // 2) % 2 else "SELL",
                qty=0.01,
                submitted_step=self.state.step,
                submitted_ts=self._ts(),
            )
            decision = self.router.route(self.state, intent, next_bar_open=40_000.0 + self.state.step)
            trade_event = {
                "type": "TRADE",
                "ts": self._ts(),
                "step": self.state.step,
                "payload": {
                    "accepted": decision.accepted,
                    "reason": decision.reason,
                    "farm_id": intent.farm_id,
                    "symbol": intent.symbol,
                },
            }
            if decision.fill is not None:
                trade_event["payload"].update(
                    {
                        "fill_price": round(decision.fill.fill_price, 6),
                        "filled_qty": decision.fill.filled_qty,
                        "notional": round(decision.fill.notional, 6),
                    }
                )
            self._append_event(trade_event)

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
