from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class RiskRails:
    max_exposure: float = 0.35
    max_daily_loss_pct: float = 0.02
    max_orders_per_day: int = 32


@dataclass
class Holding:
    symbol: str
    qty: float = 0.0
    avg_price: float = 0.0


@dataclass
class Family:
    id: str
    name: str
    culture: str = "default"


@dataclass
class StateNode:
    id: str
    name: str
    family_id: str


@dataclass
class Settlement:
    village_id: str
    town_id: str
    city_id: str
    state_id: str


@dataclass
class Village:
    id: str
    state_id: str
    family_ids: list[str] = field(default_factory=list)


@dataclass
class Town:
    id: str
    state_id: str
    village_ids: list[str] = field(default_factory=list)
    quant_desks: int = 0
    risk_desks: int = 0
    ops_desks: int = 0


@dataclass
class City:
    id: str
    state_id: str
    town_ids: list[str] = field(default_factory=list)
    admin_capacity: float = 1.0


@dataclass
class Farm:
    id: str
    name: str
    state_id: str
    farm_type: str
    eth_unlocked: bool = False
    holding: Holding = field(default_factory=lambda: Holding(symbol="USDT"))
    nav: float = 0.0
    exposure: float = 0.0
    last_fill_ts: str | None = None
    next_allowed_trade_ts: str | None = None
    trades_today: int = 0
    daily_trade_budget: int = 0
    budget_remaining: int = 0
    min_hold_min: int = 0
    cooldown_min: int = 0
    pending_target_exposure: float | None = None
    confirm_counter: int = 0
    last_gate_reason: str = "INIT"
    turnover_notional_total: float = 0.0
    fee_paid_total: float = 0.0
    slippage_paid_total: float = 0.0
    budget_exhausted_event_day: str | None = None
    weight_target: float = 0.0
    weight_current: float = 0.0
    quarantined: bool = False
    symbol_allocations: dict[str, float] = field(default_factory=dict)


@dataclass
class JobsOutput:
    quant_output: float = 0.0
    risk_output: float = 0.0
    ops_output: float = 0.0


@dataclass
class EngineState:
    run_id: str
    mode: str
    seed: int
    step: int = 0
    day: int = 0
    sim_nav: float = 100_000.0
    food_reserve: float = 5_000.0
    nav_total: float = 100_000.0
    food_total: float = 5_000.0
    nav_core: float = 0.0
    nav_adaptive: float = 0.0
    nav_venture: float = 0.0
    food_security_index: float = 0.0
    go_score_current: float = 0.0
    go_score_rolling_7d: float = 0.0
    go_score_components: dict[str, float] = field(default_factory=dict)
    policy_current: dict[str, Any] = field(default_factory=dict)
    policy_reasons: list[str] = field(default_factory=list)
    policy_generation_index: int = 0
    policy_derived_limits: dict[str, Any] = field(default_factory=dict)
    universe_mode: str = "btc_only"
    active_symbols: list[str] = field(default_factory=list)
    symbols_available: list[str] = field(default_factory=list)
    drift_score: float = 0.0
    drift_state: str = "GREEN"
    drift_reason: str = ""
    drift_symbol_states: dict[str, str] = field(default_factory=dict)
    drift_top_contributors: list[str] = field(default_factory=list)
    drift_reference_profile_id: str | None = None
    drift_reference_profile_hash: str | None = None
    drift_reference_mode_id: str | None = None
    drift_reference_dataset_hash: str | None = None
    market_cache_hash: str | None = None
    replay_segment_hash: str | None = None
    symbol_signature: str | None = None
    bar_alignment_policy: str | None = None
    gap_policy: str | None = None
    core_allocation_split: dict[str, float] = field(default_factory=dict)
    symbol_feed_quality: dict[str, str] = field(default_factory=dict)
    disabled_symbols: list[str] = field(default_factory=list)
    active_symbol_scores: dict[str, float] = field(default_factory=dict)
    era_index: int = 0
    era_name: str = "EXPLORATION"
    policy_preset_name: str = "BALANCED"
    council_last_summary: str = ""
    council_last_day: str | None = None
    orders_today: int = 0
    baseline_nav_today: float = 100_000.0
    paused: bool = False
    execution_enabled: bool = True
    execution_frozen: bool = False
    frozen_reason: str | None = None
    market_data_ready: bool = False
    last_sim_step_advanced_wall_ts: float = 0.0
    last_market_bar_close_ts: str | None = None
    last_sim_bar_close_ts: str | None = None
    stall_incident_active: bool = False
    data_stale_incident_active: bool = False
    data_degraded_incident_active: bool = False
    binance_feed_quality_state: str = "UNKNOWN"
    binance_gaps_detected_5m: int = 0
    binance_instance_id_last: str | None = None
    binance_instance_started_at_last: str | None = None
    binance_status_seq_last: int | None = None
    binance_last_seen_wall_ts: float | None = None
    binance_restart_count: int = 0
    last_budget_reset_day: str | None = None
    venture_quarantine_generations_remaining: int = 0
    venture_quarantine_active: bool = False
    venue_mode: str = "market_data_only"
    execution_mode: str = "local_paper"
    live_trading_enabled: bool = False
    binance_marketdata_only: bool = True
    trading_symbol: str = "BTCUSDT"
    stablecoin_quotes: list[str] = field(default_factory=lambda: ["USDT", "USDC", "FDUSD", "TUSD", "BUSD", "DAI"])
    population_total: int = 120
    villages_count: int = 0
    towns_count: int = 0
    cities_count: int = 0
    admin_capacity_total: float = 1.0
    admin_load: float = 0.0
    maintenance_multiplier: float = 1.0
    binance_ws_state: str = "UNKNOWN"
    binance_staleness_s: float | None = None
    binance_reconnects_total: int = 0
    binance_gaps_detected_total: int = 0
    binance_last_kline_close_ts: str | None = None
    trades_today: int = 0
    trades_total: int = 0
    total_fees_paid: float = 0.0
    total_slippage_paid: float = 0.0
    turnover_notional_total: float = 0.0
    rails: RiskRails = field(default_factory=RiskRails)
    jobs: JobsOutput = field(default_factory=JobsOutput)
    families: list[Family] = field(default_factory=list)
    states: list[StateNode] = field(default_factory=list)
    farms: list[Farm] = field(default_factory=list)
    villages: list[Village] = field(default_factory=list)
    towns: list[Town] = field(default_factory=list)
    cities: list[City] = field(default_factory=list)
    settlement: Settlement | None = None
    events: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["events"] = list(self.events)
        return payload

    def snapshot_hash(self) -> str:
        payload = self.to_dict()
        encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()

    def append_event(self, event: dict[str, Any]) -> None:
        self.events.append(event)

    def get_farm(self, farm_id: str) -> Farm:
        for farm in self.farms:
            if farm.id == farm_id:
                return farm
        raise KeyError(f"unknown farm_id={farm_id}")

    def to_frame_row(
        self,
        ts: str,
        strategy_id: str,
        project_id: str,
        moodix_score: float,
        risk_score: float,
    ) -> dict[str, Any]:
        farm = self.farms[0]
        state = self.states[0]
        family = self.families[0]
        settlement = self.settlement
        if settlement is None:
            settlement = Settlement(
                village_id="village_unknown",
                town_id="town_unknown",
                city_id="city_unknown",
                state_id=state.id,
            )

        return {
            "ts": ts,
            "step": self.step,
            "family_id": family.id,
            "state_id": state.id,
            "farm_id": farm.id,
            "strategy_id": strategy_id,
            "project_id": project_id,
            "sim_nav": round(self.nav_total, 2),
            "food_reserve": round(self.food_total, 2),
            "risk_score": round(risk_score, 6),
            "moodix_score": round(moodix_score, 6),
            "village_id": settlement.village_id,
            "town_id": settlement.town_id,
            "city_id": settlement.city_id,
            "state_role": farm.farm_type,
            "job_quant": round(self.jobs.quant_output, 6),
            "job_risk": round(self.jobs.risk_output, 6),
            "job_ops": round(self.jobs.ops_output, 6),
        }
