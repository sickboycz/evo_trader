from __future__ import annotations

import hashlib
import json
import logging
import os
import random
import time
from csv import DictWriter
from dataclasses import dataclass
from decimal import Decimal
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

from engine_py.core.state import City, EngineState, Family, Farm, Holding, JobsOutput, Settlement, StateNode, Town, Village
from engine_py.council.council_policy_suggest import suggest_policy_adjustment
from engine_py.council.council import CouncilEngine
from engine_py.council.rag_store import RAGStore
from engine_py.execution.fill_models import ExecutionConfig, MarketBar, OrderIntent
from engine_py.execution.router import ExecutionRouter, make_limit_intent
from engine_py.farms.gates import (
    REASON_BUDGET_EXHAUSTED,
    REASON_COOLDOWN_ACTIVE,
    REASON_DATA_DEGRADED_CLAMP,
    REASON_EXEC_FROZEN,
    REASON_MIN_HOLD_ACTIVE,
    REASON_OK,
    FarmGateConfig,
    apply_trade_gates,
)
from engine_py.feed_quality import (
    FEED_QUALITY_DEGRADED,
    FEED_QUALITY_DOWN,
    FEED_QUALITY_HEALTHY,
    FEED_QUALITY_STALE,
    FeedQualityConfig,
    classify_feed_quality,
    worse_feed_quality,
)
from engine_py.drift.metrics import compute_drift_report, compute_drift_report_against_profile, export_drift_reports
from engine_py.drift.reference_profiles import (
    load_profile_from_entry,
    load_reference_catalog,
    select_reference_profile_entry,
)
from engine_py.policy.policy_engine import (
    PolicyConfig,
    PolicyVector,
    apply_delta_constraints,
    choose_policy,
    coerce_policy_vector_to_bounds,
    derived_farm_limits_for_risk,
    normalize_reason_codes,
    policy_reasons_to_english,
    suggested_trade_budgets_from_core,
)
from engine_py.policy.preset_library import get_policy_preset
from engine_py.policy.symbols import (
    CURATED_POLICY_STRICT,
    DEFAULT_CURATED_BASE_ALLOWLIST,
    parse_allowlist,
    parse_stable_quotes,
    parse_symbol_list,
    split_symbol,
    validate_btc_stable_symbol,
    validate_symbol_for_curated_policy,
    validate_stable_symbol_with_allowlist,
)
from engine_py.risk.metrics import calmar, max_drawdown, sharpe, sortino, volatility
from engine_py.scoring.state_score import GoScoreInputs, compute_go_score
from jsonschema import Draft202012Validator, FormatChecker

logger = logging.getLogger(__name__)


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
        farm_flip_policy: bool = False,
        farm_hysteresis_delta: float | None = None,
        farm_confirm_steps: int | None = None,
        cooldown_min: int | None = None,
        venture_vol_cap: float | None = None,
        artifact_dir: Path | None = None,
        council_autopilot: bool | None = None,
        universe_mode: str | None = None,
        curated_symbols: tuple[str, ...] | None = None,
        max_symbols: int | None = None,
        eth_unlock_population: int | None = None,
        base_allowlist: tuple[str, ...] | None = None,
        quote_allowlist: tuple[str, ...] | None = None,
        curated_policy: str | None = None,
        family_count: int | None = None,
        initial_population: int | None = None,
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
        self._farm_flip_policy = bool(farm_flip_policy)
        self._farm_hysteresis_delta = (
            float(os.environ.get("HYSTERESIS_DELTA", "0.25"))
            if farm_hysteresis_delta is None
            else float(farm_hysteresis_delta)
        )
        self._farm_hysteresis_explicit = farm_hysteresis_delta is not None
        self._farm_confirm_steps = int(os.environ.get("CONFIRM_STEPS", "5")) if farm_confirm_steps is None else int(farm_confirm_steps)
        self._cooldown_min = int(os.environ.get("COOLDOWN_MIN", "10")) if cooldown_min is None else int(cooldown_min)
        self._venture_cap = float(os.environ.get("VENTURE_CAP", "0.08"))
        self._venture_max_dd = float(os.environ.get("VENTURE_MAX_DD", "0.10"))
        self._venture_vol_cap = (
            float(os.environ.get("VENTURE_VOL_CAP", "0.03")) if venture_vol_cap is None else float(venture_vol_cap)
        )
        self._venture_quarantine_gens = int(os.environ.get("VENTURE_QUARANTINE_GENS", "24"))
        self._venture_quarantine_weight = float(os.environ.get("VENTURE_QUARANTINE_WEIGHT", "0.02"))
        self._food_maintenance_per_capita = float(os.environ.get("FOOD_MAINTENANCE_PER_CAPITA", "100.0"))
        self._council_autopilot = (
            os.environ.get("COUNCIL_AUTOPILOT", "0").strip().lower() in {"1", "true", "yes", "on"}
            if council_autopilot is None
            else bool(council_autopilot)
        )
        self._ops_event_log_path = ops_event_log_path or Path(
            os.environ.get("OPS_EVENT_LOG_PATH", "outputs/ops/control_plane_events.ndjson")
        )
        self._artifact_dir = artifact_dir
        self._metrics_step_path: Path | None = None
        self._metrics_day_path: Path | None = None
        self._council_dir: Path | None = None
        self._policy_decisions_dir: Path | None = None
        self._daily_nav_closes: list[tuple[str, float]] = []
        self._daily_go_scores: list[tuple[str, float]] = []
        self._go_score_safe_ranges = self._load_go_score_safe_ranges()
        self._policy_schema: dict[str, Any] | None = self._load_policy_schema()
        self._policy_config = PolicyConfig()
        self._policy_generation_index = 0
        self._policy_current = self._policy_config.default_policy()
        self._policy_reason_codes: list[str] = ["BOOTSTRAP"]
        preset_id = os.environ.get("POLICY_PRESET_ID", "").strip().upper() or os.environ.get("DEFAULT_PRESET", "BALANCED").strip().upper()
        self._default_preset_name = preset_id or "BALANCED"
        if preset_id:
            preset = get_policy_preset(preset_id, policy_config=self._policy_config)
            self._policy_current = coerce_policy_vector_to_bounds(preset.policy, config=self._policy_config)
            self._policy_reason_codes = ["DEFAULT_POLICY"]
        self._farm_exposure_caps = {"CORE_BTC": 1.0, "ADAPTIVE": 1.0, "VENTURE": 1.0}
        self._roi_means = {"mu_R": 0.15, "mu_S": 0.12, "mu_E": 0.10, "mu_A": 0.08}
        self._roi_sigmas = {"sigma_R": 0.10, "sigma_S": 0.10, "sigma_E": 0.10, "sigma_A": 0.10}
        self._roi_kappa_u = 0.35
        self._last_market_close_epoch: float | None = None
        self._last_market_close_advanced_wall_ts = 0.0
        self._last_sim_stepped_market_close_epoch: float | None = None
        self._symbol_market_close_epoch: dict[str, float] = {}
        self._symbol_last_price: dict[str, float] = {}
        self._last_bars: dict[str, MarketBar] = {}
        self._symbol_data_missing_active: dict[str, bool] = {}
        self._symbol_disabled_reasons: dict[str, str] = {}
        self._symbol_stale_incident_active: dict[str, bool] = {}
        self._symbol_bar_history: dict[str, list[MarketBar]] = {}
        self._drift_reference_returns: dict[str, list[float]] = {}
        self._drift_current_returns: dict[str, list[float]] = {}
        self._drift_series: dict[str, list[float]] = {}
        self._latest_drift_report: dict[str, Any] = {}
        self._last_drift_state_emitted: str = "GREEN"
        self._drift_reference_profile: dict[str, Any] | None = None
        self._drift_reference_profile_id: str | None = None
        self._drift_reference_profile_hash: str | None = None
        self._drift_reference_mode_id: str | None = None
        self._drift_reference_dataset_hash: str | None = None
        self._reference_days_fallback = max(1, int(os.environ.get("DRIFT_REFERENCE_DAYS_FALLBACK", "7")))
        default_ref_window = max(30, int((24 * 60 * self._reference_days_fallback) / max(1, self.config.sim_tick_minutes)))
        self._drift_reference_window = int(os.environ.get("DRIFT_REFERENCE_WINDOW", str(default_ref_window)))
        self._drift_current_window = 90
        default_green, default_red = self._load_drift_threshold_defaults()
        self._drift_green_threshold = float(os.environ.get("DRIFT_GREEN_THRESHOLD", str(default_green)))
        self._drift_red_threshold = float(os.environ.get("DRIFT_RED_THRESHOLD", str(default_red)))
        self._drift_weights = {
            "jsd": float(os.environ.get("DRIFT_W_JSD", "0.35")),
            "psi": float(os.environ.get("DRIFT_W_PSI", "0.30")),
            "corr": float(os.environ.get("DRIFT_W_CORR", "0.25")),
            "vol_ratio": float(os.environ.get("DRIFT_W_VOLR", "0.10")),
        }
        self._orchestrator_metadata = self._load_orchestrator_metadata()
        self._drift_dir: Path | None = None
        self._run_meta_path: Path | None = None
        self._era_required_days = max(1, int(os.environ.get("ERA_OPTIMIZE_DAYS", "2")))
        self._symbol_seen_day_counts: dict[str, int] = {}
        self._drift_non_red_consecutive_days = 0
        stable_quotes = parse_stable_quotes(os.environ.get("STABLECOIN_QUOTES", ""))
        self._quote_allowlist = (
            quote_allowlist
            if quote_allowlist is not None
            else parse_stable_quotes(os.environ.get("QUOTE_ALLOWLIST", ",".join(stable_quotes)))
        )
        self._base_allowlist = (
            base_allowlist
            if base_allowlist is not None
            else (
                parse_allowlist("", fallback=DEFAULT_CURATED_BASE_ALLOWLIST)
                if curated_symbols is not None
                else parse_allowlist(os.environ.get("BASE_ALLOWLIST", ""), fallback=DEFAULT_CURATED_BASE_ALLOWLIST)
            )
        )
        self._curated_policy = (curated_policy or os.environ.get("CURATED_POLICY", CURATED_POLICY_STRICT)).strip().lower()
        trading_symbol = os.environ.get("TRADING_SYMBOL", "BTCUSDT").strip().upper()
        self._universe_mode = (universe_mode or os.environ.get("UNIVERSE_MODE", "btc_only")).strip().lower()
        if self._universe_mode not in {"btc_only", "btc_eth", "curated_list"}:
            raise ValueError("UNIVERSE_MODE must be btc_only|btc_eth|curated_list")
        if self._universe_mode == "btc_only":
            validate_btc_stable_symbol(trading_symbol, self._quote_allowlist)
        else:
            validate_symbol_for_curated_policy(
                trading_symbol,
                stable_quotes=self._quote_allowlist,
                base_allowlist=self._base_allowlist,
                curated_policy=self._curated_policy,
            )
            if self._universe_mode == "btc_eth":
                validate_stable_symbol_with_allowlist(
                    trading_symbol,
                    stable_quotes=self._quote_allowlist,
                    base_allowlist=("BTC", "ETH"),
                )
        self._trading_symbol = trading_symbol
        self._stable_quotes = stable_quotes
        self._max_symbols = int(os.environ.get("MAX_SYMBOLS", "2")) if max_symbols is None else int(max_symbols)
        self._eth_unlock_population = (
            int(os.environ.get("ETH_UNLOCK_POPULATION", "150")) if eth_unlock_population is None else int(eth_unlock_population)
        )
        curated_env = os.environ.get("CURATED_SYMBOLS", "")
        curated_raw = ",".join(curated_symbols) if curated_symbols else curated_env
        curated: tuple[str, ...] = ()
        if self._universe_mode == "curated_list":
            curated = parse_symbol_list(
                curated_raw,
                stable_quotes=self._quote_allowlist,
                base_allowlist=self._base_allowlist,
                curated_policy=self._curated_policy,
            )
        quote = split_symbol(self._trading_symbol, stable_quotes=self._quote_allowlist)[1]
        if self._universe_mode == "btc_only":
            self._configured_symbols = (f"BTC{quote}",)
        elif self._universe_mode == "btc_eth":
            self._configured_symbols = (f"BTC{quote}", f"ETH{quote}")
        else:
            self._configured_symbols = curated if curated else (f"BTC{quote}", f"ETH{quote}")
        self._configured_symbols = tuple(list(dict.fromkeys(self._configured_symbols)))
        self._symbol_signature = ",".join(sorted(self._configured_symbols))
        self._load_reference_profile()

        core_weight = float(os.environ.get("CORE_BTC_WEIGHT", "0.80"))
        adaptive_weight = float(os.environ.get("ADAPTIVE_WEIGHT", "0.15"))
        venture_weight = float(os.environ.get("VENTURE_WEIGHT", "0.05"))
        self._base_farm_weights = self._normalize_farm_weights(core_weight, adaptive_weight, venture_weight)
        self._farm_weights = dict(self._base_farm_weights)

        self._farm_daily_budgets = {
            "CORE_BTC": int(os.environ.get("CORE_TRADES_PER_DAY", "4")),
            "CORE_ETH": 0,
            "ADAPTIVE": int(os.environ.get("ADAPTIVE_TRADES_PER_DAY", "6")),
            "VENTURE": int(os.environ.get("VENTURE_TRADES_PER_DAY", "10")),
        }
        self._core_trades_budget_explicit = "CORE_TRADES_PER_DAY" in os.environ
        self._adaptive_trades_budget_explicit = "ADAPTIVE_TRADES_PER_DAY" in os.environ
        self._venture_trades_budget_explicit = "VENTURE_TRADES_PER_DAY" in os.environ
        self._farm_min_hold_min = {
            "CORE_BTC": int(os.environ.get("CORE_MIN_HOLD_MIN", "60")),
            "CORE_ETH": int(os.environ.get("CORE_MIN_HOLD_MIN", "60")),
            "ADAPTIVE": int(os.environ.get("ADAPTIVE_MIN_HOLD_MIN", "30")),
            "VENTURE": int(os.environ.get("VENTURE_MIN_HOLD_MIN", "15")),
        }

        configured_family_count = int(os.environ.get("FAMILY_COUNT", "24")) if family_count is None else int(family_count)
        configured_family_count = max(1, configured_family_count)
        families = [
            Family(
                id=self.idgen.next("family"),
                name=f"Family {index + 1}",
                culture=f"culture_{index % 4}",
            )
            for index in range(configured_family_count)
        ]
        state_node = StateNode(id=self.idgen.next("state"), name="Core State", family_id=families[0].id)
        quote = split_symbol(self._trading_symbol, stable_quotes=self._stable_quotes)[1]
        self._btc_symbol = f"BTC{quote}"
        self._eth_symbol = f"ETH{quote}"
        farms = [
            self._new_farm(state_node.id, "CORE_BTC", "Core BTC Farm", self._farm_weights["CORE_BTC"], symbol=self._btc_symbol),
            self._new_farm(state_node.id, "ADAPTIVE", "Adaptive Farm", self._farm_weights["ADAPTIVE"], symbol=self._btc_symbol),
            self._new_farm(state_node.id, "VENTURE", "Venture Farm", self._farm_weights["VENTURE"], symbol=self._btc_symbol),
        ]
        if self._eth_symbol in self._configured_symbols and self._universe_mode in {"btc_eth", "curated_list"}:
            farms.append(self._new_farm(state_node.id, "CORE_ETH", "Core ETH Farm", 0.0, symbol=self._eth_symbol))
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
            families=families,
            states=[state_node],
            farms=farms,
            settlement=settlement,
            jobs=JobsOutput(quant_output=0.5, risk_output=0.5, ops_output=0.5),
            venue_mode=os.environ.get("VENUE_MODE", "market_data_only").strip(),
            execution_mode=os.environ.get("EXECUTION_MODE", "local_paper").strip(),
            live_trading_enabled=os.environ.get("LIVE_TRADING_ENABLED", "0").strip() in {"1", "true", "yes", "on"},
            binance_marketdata_only=os.environ.get("BINANCE_MARKETDATA_ONLY", "1").strip().lower() in {"1", "true", "yes", "on"},
            trading_symbol=self._trading_symbol,
            stablecoin_quotes=list(self._quote_allowlist),
            universe_mode=self._universe_mode,
            policy_preset_name=self._default_preset_name,
            era_index=0,
            era_name="EXPLORATION",
            population_total=(
                int(os.environ.get("INITIAL_POPULATION", "120"))
                if initial_population is None
                else int(initial_population)
            ),
        )
        self.state.symbol_signature = self._symbol_signature
        self.state.market_cache_hash = str(self._orchestrator_metadata.get("market_cache_hash", "") or "") or None
        self.state.replay_segment_hash = str(self._orchestrator_metadata.get("replay_segment_hash", "") or "") or None
        self.state.bar_alignment_policy = str(self._orchestrator_metadata.get("bar_alignment_policy", "") or "") or None
        self.state.gap_policy = str(self._orchestrator_metadata.get("gap_policy", "") or "") or None
        if self.state.farms:
            self.state.nav_core = sum(farm.nav for farm in self.state.farms if farm.farm_type in {"CORE_BTC", "CORE_ETH"})
            self.state.nav_adaptive = next((farm.nav for farm in self.state.farms if farm.farm_type == "ADAPTIVE"), 0.0)
            self.state.nav_venture = next((farm.nav for farm in self.state.farms if farm.farm_type == "VENTURE"), 0.0)
            self.state.nav_total = sum(max(0.0, farm.nav) for farm in self.state.farms)
            self.state.sim_nav = self.state.nav_total
            self.state.core_allocation_split = {
                farm.holding.symbol: round(farm.weight_target, 6)
                for farm in self.state.farms
                if farm.farm_type in {"CORE_BTC", "CORE_ETH"}
            }
        self.state.food_total = self.state.food_reserve
        self.state.food_security_index = self.state.food_total / max(1e-9, self._food_maintenance_per_capita)
        self.state.go_score_current = 50.0
        self.state.go_score_rolling_7d = 50.0
        self.state.go_score_components = {
            "calmar": 0.5,
            "sharpe": 0.5,
            "stability_low_vol": 0.5,
            "low_mdd": 0.5,
            "low_turnover": 0.5,
            "robustness": 0.5,
        }
        self.state.drift_reference_profile_id = self._drift_reference_profile_id
        self.state.drift_reference_profile_hash = self._drift_reference_profile_hash
        self.state.drift_reference_mode_id = self._drift_reference_mode_id or self._drift_mode_id()
        self.state.drift_reference_dataset_hash = self._drift_reference_dataset_hash or self._drift_dataset_hash()
        init_derived = self._apply_policy_runtime(self._policy_current)
        self.state.policy_current = self._policy_current.to_dict()
        self.state.policy_reasons = list(self._policy_reason_codes)
        self.state.policy_generation_index = 0
        self.state.policy_derived_limits = dict(init_derived)
        if self.state.venue_mode == "market_data_only" and self.state.execution_mode != "local_paper":
            raise ValueError("EXECUTION_MODE must be local_paper when VENUE_MODE=market_data_only")
        if self.state.live_trading_enabled:
            raise ValueError("LIVE_TRADING_ENABLED must be disabled")
        self._t0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
        self._last_event_hash: str | None = None
        self._last_bar: MarketBar | None = None
        self._last_fill_step = -1
        self.state.symbols_available = list(self._configured_symbols)
        self.state.active_symbols = [self._btc_symbol]
        self._symbol_last_price = {
            self._btc_symbol: 40_000.0,
            self._eth_symbol: 2_500.0,
        }
        for symbol in self._configured_symbols:
            self._symbol_last_price.setdefault(symbol, 1_000.0)
            self._symbol_data_missing_active[symbol] = False
            self._symbol_stale_incident_active[symbol] = False
            self._symbol_bar_history[symbol] = []
        self.state.symbol_feed_quality = {symbol: FEED_QUALITY_HEALTHY for symbol in self._configured_symbols}
        self.state.disabled_symbols = []
        self._rebuild_settlement_ladder()
        self.state.last_sim_step_advanced_wall_ts = self._clock() if self._market_data_gate_enabled else 0.0
        if self._market_data_gate_enabled:
            self.state.execution_frozen = True
            self.state.frozen_reason = "DATA_STALE"
            self.state.execution_enabled = False
            self.state.binance_feed_quality_state = FEED_QUALITY_STALE
        if not self._market_data_gate_enabled:
            self.state.binance_feed_quality_state = FEED_QUALITY_HEALTHY
        self.state.last_budget_reset_day = self._current_sim_day()
        self._last_council_closed_day: str | None = None
        self._farm_fill_events_total = 0
        venture = next((farm for farm in self.state.farms if farm.farm_type == "VENTURE"), None)
        self._venture_nav_peak = float(venture.nav) if venture is not None else 0.0
        self._venture_last_nav = float(venture.nav) if venture is not None else 0.0
        self._venture_returns: list[float] = []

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
                    "universe_mode": self._universe_mode,
                    "configured_symbols": list(self._configured_symbols),
                    "active_symbols": list(self.state.active_symbols),
                    "stablecoin_quotes": list(self._quote_allowlist),
                    "base_allowlist": list(self._base_allowlist),
                    "curated_policy": self._curated_policy,
                    "max_symbols": self._max_symbols,
                    "default_preset": self.state.policy_preset_name,
                    "farm_weights": dict(self._farm_weights),
                    "farm_daily_budgets": dict(self._farm_daily_budgets),
                    "farm_confirm_steps": self._farm_confirm_steps,
                    "farm_hysteresis_delta": self._farm_hysteresis_delta,
                    "policy_vector": self._policy_current.to_dict(),
                    "policy_derived_limits": dict(self.state.policy_derived_limits),
                },
            }
        )
        self._init_artifact_outputs()

    def _default_rag_root(self, run_id: str) -> Path:
        return Path("outputs") / "rag" / run_id

    def _load_go_score_safe_ranges(self) -> dict[str, list[float]]:
        path = Path(os.environ.get("GO_SCORE_SAFE_RANGES_PATH", "outputs/calibration/exec_calibration_summary.json"))
        if not path.exists():
            return {}
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return {}
        safe_ranges = payload.get("safe_ranges")
        if not isinstance(safe_ranges, dict):
            return {}

        out: dict[str, list[float]] = {}
        mapping = {
            "calmar": "calmar",
            "sharpe": "sharpe",
            "turnover": "turnover",
            "max_dd": "max_drawdown",
        }
        for src, dst in mapping.items():
            raw = safe_ranges.get(src)
            if isinstance(raw, list) and len(raw) == 2:
                try:
                    out[dst] = [float(raw[0]), float(raw[1])]
                except (TypeError, ValueError):
                    continue
        return out

    @staticmethod
    def _load_drift_threshold_defaults() -> tuple[float, float]:
        path = Path(os.environ.get("DRIFT_THRESHOLDS_PATH", "outputs/calibration/recommended_defaults_multi.json"))
        if not path.exists():
            return (0.35, 0.70)
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return (0.35, 0.70)
        thresholds = payload.get("recommended_drift_thresholds")
        if not isinstance(thresholds, dict):
            return (0.35, 0.70)
        try:
            green = float(thresholds.get("green_threshold", 0.35))
            red = float(thresholds.get("red_threshold", 0.70))
        except (TypeError, ValueError):
            return (0.35, 0.70)
        if red <= green:
            return (0.35, 0.70)
        return (green, red)

    @staticmethod
    def _load_orchestrator_metadata() -> dict[str, Any]:
        path = Path(os.environ.get("ORCHESTRATOR_METADATA_PATH", "outputs/ops/orchestrator_metadata.json"))
        if not path.exists():
            return {}
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return {}
        return payload if isinstance(payload, dict) else {}

    def _drift_mode_id(self) -> str:
        if self._universe_mode == "btc_only":
            return "btc_only"
        if self._universe_mode == "btc_eth":
            return "btc_eth"
        if len(self._configured_symbols) <= 3:
            return "curated_small"
        return "curated_medium"

    def _drift_dataset_hash(self) -> str:
        configured = ",".join(sorted(self._configured_symbols))
        explicit = os.environ.get("DRIFT_DATASET_HASH", "").strip()
        if explicit:
            return explicit
        metadata_signature = str(self._orchestrator_metadata.get("symbol_signature", "") or "")
        signature_matches = (not metadata_signature) or (metadata_signature == configured)
        if signature_matches:
            for key in ["market_cache_hash", "replay_segment_hash", "dataset_hash"]:
                candidate = str(self._orchestrator_metadata.get(key, "") or "").strip()
                if candidate:
                    return candidate
        digest = hashlib.sha256(f"{self._drift_mode_id()}|{configured}|{self.seed}".encode("utf-8")).hexdigest()
        return digest[:16]

    def _load_reference_profile(self) -> None:
        root = Path(os.environ.get("DRIFT_REFERENCE_PROFILE_ROOT", "outputs/calibration/drift/reference_profiles"))
        index_path = root / "index.json"
        catalog = load_reference_catalog(index_path)
        entries = catalog.get("profiles", []) if isinstance(catalog, dict) else []
        if not isinstance(entries, list) or not entries:
            return
        mode_id = self._drift_mode_id()
        dataset_hash = self._drift_dataset_hash()
        selected = select_reference_profile_entry(
            [entry for entry in entries if isinstance(entry, dict)],
            mode_id=mode_id,
            symbols=list(self._configured_symbols),
            dataset_hash=dataset_hash,
        )
        if selected is None:
            return
        profile = load_profile_from_entry(root, selected)
        if not isinstance(profile, dict):
            return
        self._drift_reference_profile = profile
        self._drift_reference_profile_id = str(profile.get("profile_id", "")) or None
        self._drift_reference_profile_hash = str(profile.get("profile_hash", "")) or None
        self._drift_reference_mode_id = str(profile.get("mode_id", mode_id))
        self._drift_reference_dataset_hash = str(profile.get("dataset_hash", dataset_hash))

    @staticmethod
    def _load_policy_schema() -> dict[str, Any] | None:
        schema_path = Path("protocol/schemas/policy_decision.schema.json")
        if not schema_path.exists():
            return None
        try:
            return json.loads(schema_path.read_text(encoding="utf-8"), parse_float=Decimal)
        except Exception:
            return None

    def _init_artifact_outputs(self) -> None:
        if self._artifact_dir is None:
            return
        self._artifact_dir.mkdir(parents=True, exist_ok=True)
        self._run_meta_path = self._artifact_dir / "run_meta.json"
        self._council_dir = self._artifact_dir / "council"
        self._council_dir.mkdir(parents=True, exist_ok=True)
        self._drift_dir = self._artifact_dir / "drift"
        self._drift_dir.mkdir(parents=True, exist_ok=True)
        self._policy_decisions_dir = self._artifact_dir / "policy_decisions"
        self._policy_decisions_dir.mkdir(parents=True, exist_ok=True)
        self._metrics_step_path = self._artifact_dir / "metrics_step.csv"
        self._metrics_day_path = self._artifact_dir / "metrics_day.csv"
        self._write_csv_header(
            self._metrics_step_path,
            [
                "ts",
                "step",
                "day",
                "nav_total",
                "food_total",
                "nav_core",
                "nav_adaptive",
                "nav_venture",
                "food_security_index",
                "go_score_current",
                "go_score_rolling_7d",
                "fee_drag",
                "slippage_drag",
                "turnover_per_day",
                "trades_today",
                "feed_quality_state",
                "drift_state",
                "active_symbols",
                "disabled_symbols",
                "era_name",
                "policy_preset_name",
                "villages_count",
                "towns_count",
                "cities_count",
            ],
        )
        self._write_csv_header(
            self._metrics_day_path,
            [
                "day",
                "go_score_current",
                "go_score_rolling_7d",
                "sharpe",
                "sortino",
                "calmar",
                "volatility",
                "volatility_ewma",
                "max_drawdown",
                "turnover_trades_per_day",
                "fee_drag",
                "slippage_drag",
                "nav_close",
                "food_close",
                "food_security_index",
                "data_degraded_count",
                "data_stale_count",
                "venture_quarantined_count",
                "drift_state",
                "drift_score",
                "era_name",
                "policy_preset_name",
            ],
        )
        self._write_run_meta_snapshot()

    @staticmethod
    def _write_csv_header(path: Path, fieldnames: list[str]) -> None:
        with path.open("w", encoding="utf-8", newline="") as fh:
            writer = DictWriter(fh, fieldnames=fieldnames)
            writer.writeheader()

    @staticmethod
    def _append_csv_row(path: Path | None, fieldnames: list[str], row: dict[str, Any]) -> None:
        if path is None:
            return
        with path.open("a", encoding="utf-8", newline="") as fh:
            writer = DictWriter(fh, fieldnames=fieldnames)
            writer.writerow(row)

    def _write_run_meta_snapshot(self) -> None:
        if self._run_meta_path is None:
            return
        payload = {
            "run_id": self.state.run_id,
            "mode": self.state.mode,
            "seed": int(self.state.seed),
            "ticks": max(1, int(self.state.step)),
            "started_at": self._t0.isoformat().replace("+00:00", "Z"),
            "ended_at": self.timestamp_for_step(max(0, int(self.state.step))),
            "engine_version": "0.3.0",
            "protocol_version": "1.1.0",
            "calibration_id": str(self._orchestrator_metadata.get("calibration_id", "calib-smoke-v2")),
            "market_cache_hash": self.state.market_cache_hash,
            "replay_segment_hash": self.state.replay_segment_hash,
            "dataset_hash": self._drift_dataset_hash(),
            "drift_reference_dataset_hash": self.state.drift_reference_dataset_hash,
            "symbol_signature": self._symbol_signature,
            "bar_alignment_policy": self.state.bar_alignment_policy or str(self._orchestrator_metadata.get("bar_alignment_policy", "")),
            "gap_policy": self.state.gap_policy or str(self._orchestrator_metadata.get("gap_policy", "")),
            "orchestrator_metadata_path": str(
                Path(os.environ.get("ORCHESTRATOR_METADATA_PATH", "outputs/ops/orchestrator_metadata.json"))
            ),
        }
        self._run_meta_path.parent.mkdir(parents=True, exist_ok=True)
        self._run_meta_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    def _normalize_farm_weights(self, core_weight: float, adaptive_weight: float, venture_weight: float) -> dict[str, float]:
        core = max(0.0, core_weight)
        adaptive = max(0.0, adaptive_weight)
        venture = max(0.0, venture_weight)
        total = core + adaptive + venture
        if total <= 0:
            core, adaptive, venture = 0.80, 0.15, 0.05
            total = 1.0
        core /= total
        adaptive /= total
        venture /= total
        if venture > self._venture_cap:
            venture = self._venture_cap
            remainder = max(0.0, 1.0 - venture)
            ca = core + adaptive
            if ca <= 0:
                core, adaptive = remainder, 0.0
            else:
                core = remainder * (core / ca)
                adaptive = remainder * (adaptive / ca)
        total2 = core + adaptive + venture
        if total2 <= 0:
            return {"CORE_BTC": 1.0, "ADAPTIVE": 0.0, "VENTURE": 0.0}
        return {
            "CORE_BTC": core / total2,
            "ADAPTIVE": adaptive / total2,
            "VENTURE": venture / total2,
        }

    @staticmethod
    def _chunk(items: list[str], size: int) -> list[list[str]]:
        if size <= 0:
            size = 1
        return [items[i : i + size] for i in range(0, len(items), size)]

    def _rebuild_settlement_ladder(self) -> None:
        state_id = self.state.states[0].id if self.state.states else "state_unknown"
        # Deterministic grouping by culture bucket then id keeps settlement topology stable across runs.
        ordered_families = sorted(self.state.families, key=lambda family: (family.culture, family.id))
        family_ids = [family.id for family in ordered_families]

        village_size = max(10, min(30, len(family_ids) // 2 if len(family_ids) >= 20 else len(family_ids)))
        village_groups = self._chunk(family_ids, max(1, village_size))
        villages: list[Village] = []
        for idx, group in enumerate(village_groups):
            villages.append(Village(id=f"village_{idx+1:03d}", state_id=state_id, family_ids=list(group)))

        town_group_size = max(1, min(6, 3 if len(villages) >= 3 else len(villages)))
        town_groups = self._chunk([village.id for village in villages], town_group_size)
        towns: list[Town] = []
        for idx, group in enumerate(town_groups):
            base_slots = max(1, len(group))
            towns.append(
                Town(
                    id=f"town_{idx+1:03d}",
                    state_id=state_id,
                    village_ids=list(group),
                    quant_desks=base_slots,
                    risk_desks=base_slots,
                    ops_desks=base_slots,
                )
            )

        city_group_size = max(1, min(6, 3 if len(towns) >= 3 else len(towns)))
        city_groups = self._chunk([town.id for town in towns], city_group_size)
        cities: list[City] = []
        for idx, group in enumerate(city_groups):
            admin_capacity = 120.0 + 40.0 * len(group)
            cities.append(City(id=f"city_{idx+1:03d}", state_id=state_id, town_ids=list(group), admin_capacity=admin_capacity))

        self.state.villages = villages
        self.state.towns = towns
        self.state.cities = cities
        self.state.villages_count = len(villages)
        self.state.towns_count = len(towns)
        self.state.cities_count = len(cities)
        self.state.admin_capacity_total = max(1.0, sum(city.admin_capacity for city in cities))
        if self.state.settlement is None and villages and towns and cities:
            self.state.settlement = Settlement(village_id=villages[0].id, town_id=towns[0].id, city_id=cities[0].id, state_id=state_id)

        for village in villages:
            self._append_event(
                {
                    "type": "VILLAGE_FORMED",
                    "ts": self._ts(),
                    "step": self.state.step,
                    "payload": {"village_id": village.id, "state_id": state_id, "families": len(village.family_ids)},
                }
            )
        for town in towns:
            self._append_event(
                {
                    "type": "TOWN_FORMED",
                    "ts": self._ts(),
                    "step": self.state.step,
                    "payload": {"town_id": town.id, "state_id": state_id, "villages": len(town.village_ids)},
                }
            )
        for city in cities:
            self._append_event(
                {
                    "type": "CITY_FORMED",
                    "ts": self._ts(),
                    "step": self.state.step,
                    "payload": {"city_id": city.id, "state_id": state_id, "towns": len(city.town_ids)},
                }
            )

    def _update_admin_capacity(self) -> None:
        total_capacity = max(1.0, sum(city.admin_capacity for city in self.state.cities))
        self.state.admin_capacity_total = total_capacity
        load = self.state.population_total / total_capacity
        gamma = float(os.environ.get("ADMIN_LOAD_GAMMA", "1.2"))
        self.state.admin_load = round(load, 6)
        self.state.maintenance_multiplier = round(max(1.0, load**gamma), 6)
        quant_slots = sum(town.quant_desks for town in self.state.towns)
        risk_slots = sum(town.risk_desks for town in self.state.towns)
        ops_slots = sum(town.ops_desks for town in self.state.towns)
        self.state.jobs.quant_output = round(min(1.0, 0.05 * quant_slots), 6)
        self.state.jobs.risk_output = round(min(1.0, 0.05 * risk_slots), 6)
        self.state.jobs.ops_output = round(min(1.0, 0.05 * ops_slots), 6)

    def _record_day_symbol_coverage(self, day: str) -> None:
        day_ticks = [
            evt
            for evt in self.state.events
            if evt.get("type") == "tick.close" and str(evt.get("ts", "")).startswith(day)
        ]
        seen_today: set[str] = set()
        drift_red_today = False
        for event in day_ticks:
            payload = event.get("payload", {})
            if not isinstance(payload, dict):
                continue
            symbols = payload.get("active_symbols", [])
            if isinstance(symbols, list):
                for symbol in symbols:
                    if isinstance(symbol, str) and symbol:
                        seen_today.add(symbol)
            if str(payload.get("drift_state", "GREEN")).upper() == "RED":
                drift_red_today = True
        for symbol in seen_today:
            self._symbol_seen_day_counts[symbol] = self._symbol_seen_day_counts.get(symbol, 0) + 1
        if drift_red_today:
            self._drift_non_red_consecutive_days = 0
        else:
            self._drift_non_red_consecutive_days += 1

    def _maybe_shift_era(self) -> None:
        allowed_slots = max(1, min(self._max_symbols, len(self._configured_symbols)))
        target_era = 0 if self._max_symbols < len(self._configured_symbols) else 1
        if self.state.era_index < 1 and target_era >= 1:
            all_seen = all(
                self._symbol_seen_day_counts.get(symbol, 0) >= self._era_required_days for symbol in self._configured_symbols
            )
            if all_seen and self._drift_non_red_consecutive_days >= self._era_required_days:
                self.state.era_index = 1
                self.state.era_name = "OPTIMIZATION"
                self._append_event(
                    {
                        "type": "ERA_SHIFT",
                        "ts": self._ts(),
                        "step": self.state.step,
                        "payload": {
                            "era_index": self.state.era_index,
                            "era_name": self.state.era_name,
                            "required_days": self._era_required_days,
                            "active_slots": allowed_slots,
                        },
                    }
                )
                return
        if self.state.era_index == 0:
            self.state.era_name = "EXPLORATION"

    def _eth_unlocked(self) -> bool:
        if self._eth_symbol not in self._configured_symbols:
            return False
        if self.state.population_total < self._eth_unlock_population:
            return False
        return self._eth_symbol in self.state.symbols_available

    def _symbol_selection_scores(self, candidates: list[str]) -> dict[str, float]:
        if not candidates:
            return {}
        rv_map: dict[str, float] = {}
        friction_map: dict[str, float] = {}
        tail_map: dict[str, float] = {}
        for symbol in candidates:
            history = self._symbol_bar_history.get(symbol, [])
            if len(history) < 5:
                rv_map[symbol] = 0.0
                friction_map[symbol] = 0.0
                tail_map[symbol] = 0.0
                continue
            recent = history[-120:]
            returns = [(bar.close - bar.open) / max(bar.open, 1e-9) for bar in recent]
            ranges = [(bar.high - bar.low) / max(bar.open, 1e-9) for bar in recent]
            rv = volatility(returns)
            friction = sorted(ranges)[len(ranges) // 2] if ranges else 0.0
            ret_std = volatility(returns)
            if ret_std <= 1e-12:
                tail = 0.0
            else:
                tail = sum(1 for value in returns if abs(value) > (2.0 * ret_std)) / max(1, len(returns))
            rv_map[symbol] = float(rv)
            friction_map[symbol] = float(friction)
            tail_map[symbol] = float(tail)

        def _percentiles(values: dict[str, float]) -> dict[str, float]:
            ordered = sorted(values.items(), key=lambda item: (item[1], item[0]))
            if len(ordered) <= 1:
                return {symbol: 0.5 for symbol in values}
            denom = float(len(ordered) - 1)
            return {symbol: idx / denom for idx, (symbol, _value) in enumerate(ordered)}

        rv_pct = _percentiles(rv_map)
        friction_pct = _percentiles(friction_map)
        tail_pct = _percentiles(tail_map)
        out: dict[str, float] = {}
        for symbol in candidates:
            score = (0.50 * rv_pct[symbol]) + (0.30 * (1.0 - friction_pct[symbol])) + (0.20 * (1.0 - tail_pct[symbol]))
            out[symbol] = round(score, 6)
        return out

    def _active_symbols_for_tick(self) -> list[str]:
        slots = max(1, self._max_symbols)
        candidates: list[str] = []
        for symbol in self._configured_symbols:
            if symbol not in self.state.symbols_available:
                continue
            if symbol == self._eth_symbol and not self._eth_unlocked():
                continue
            candidates.append(symbol)
        if not candidates:
            fallback = self._btc_symbol if self._btc_symbol in self._configured_symbols else self._configured_symbols[0]
            self.state.active_symbol_scores = {fallback: 0.0}
            return [fallback]

        selected: list[str] = []
        core_priority = [self._btc_symbol]
        if self._universe_mode in {"btc_eth", "curated_list"} and self._eth_unlocked():
            core_priority.append(self._eth_symbol)
        for symbol in core_priority:
            if symbol in candidates and symbol not in selected and len(selected) < slots:
                selected.append(symbol)

        remaining = [symbol for symbol in candidates if symbol not in selected]
        scores = self._symbol_selection_scores(remaining if self._universe_mode == "curated_list" else candidates)
        self.state.active_symbol_scores = dict(scores)
        if remaining and len(selected) < slots:
            ranked = sorted(remaining, key=lambda symbol: (-float(scores.get(symbol, 0.0)), symbol))
            selected.extend(ranked[: max(0, slots - len(selected))])
        if not selected:
            selected = [candidates[0]]
        return selected[:slots]

    def _update_drift_state(self) -> None:
        if self._drift_reference_profile is not None:
            report = compute_drift_report_against_profile(
                self._drift_reference_profile,
                self._drift_current_returns,
                green_threshold=self._drift_green_threshold,
                red_threshold=self._drift_red_threshold,
                w_jsd=self._drift_weights["jsd"],
                w_psi=self._drift_weights["psi"],
                w_corr=self._drift_weights["corr"],
                w_vol_ratio=self._drift_weights["vol_ratio"],
            )
        else:
            report = compute_drift_report(
                self._drift_reference_returns,
                self._drift_current_returns,
                green_threshold=self._drift_green_threshold,
                red_threshold=self._drift_red_threshold,
                w_jsd=self._drift_weights["jsd"],
                w_psi=self._drift_weights["psi"],
                w_corr=self._drift_weights["corr"],
                w_vol_ratio=self._drift_weights["vol_ratio"],
            )
        self._latest_drift_report = dict(report)
        self.state.drift_score = float(report.get("drift_score", 0.0))
        self.state.drift_state = str(report.get("drift_state", "GREEN")).upper()
        self.state.drift_reason = str(report.get("reason", ""))
        self.state.drift_reference_profile_id = str(report.get("reference_profile_id") or self._drift_reference_profile_id or "")
        self.state.drift_reference_profile_hash = str(report.get("reference_profile_hash") or self._drift_reference_profile_hash or "")
        self.state.drift_reference_mode_id = str(report.get("reference_mode_id") or self._drift_reference_mode_id or self._drift_mode_id())
        self.state.drift_reference_dataset_hash = str(
            report.get("reference_dataset_hash") or self._drift_reference_dataset_hash or self._drift_dataset_hash()
        )
        symbol_states_raw = report.get("symbol_metrics", {})
        if isinstance(symbol_states_raw, dict):
            self.state.drift_symbol_states = {
                str(symbol): str(metrics.get("drift_state", "GREEN")).upper()
                for symbol, metrics in symbol_states_raw.items()
                if isinstance(symbol, str) and isinstance(metrics, dict)
            }
        else:
            self.state.drift_symbol_states = {}
        contributors = report.get("top_contributors", [])
        self.state.drift_top_contributors = [str(item) for item in contributors] if isinstance(contributors, list) else []

    def _ingest_symbol_returns(self, bars_by_symbol: dict[str, MarketBar]) -> None:
        window = max(20, int(self._drift_current_window))
        for symbol, bar in bars_by_symbol.items():
            ret = (bar.close - bar.open) / max(bar.open, 1e-9)
            series = self._drift_series.setdefault(symbol, [])
            series.append(ret)
            max_series = max(window * 2, int(self._drift_reference_window + self._drift_current_window))
            if len(series) > max_series:
                del series[0 : len(series) - max_series]
            if len(series) >= window * 2:
                self._drift_reference_returns[symbol] = list(series[-(2 * window) : -window])
                self._drift_current_returns[symbol] = list(series[-window:])
            else:
                half = len(series) // 2
                self._drift_reference_returns[symbol] = list(series[:half])
                self._drift_current_returns[symbol] = list(series[half:])
        self._update_drift_state()

    def _write_daily_drift_artifacts(self, day: str) -> None:
        if self._drift_dir is None:
            return
        payload = {
            "day": day,
            "drift_state": self.state.drift_state,
            "drift_score": self.state.drift_score,
            "reason": self.state.drift_reason,
            "symbols": list(self.state.active_symbols),
            "reference_profile_id": self.state.drift_reference_profile_id,
            "reference_profile_hash": self.state.drift_reference_profile_hash,
            "reference_mode_id": self.state.drift_reference_mode_id,
            "reference_dataset_hash": self.state.drift_reference_dataset_hash,
            "metrics": dict(self._latest_drift_report.get("metrics", {})),
            "symbol_metrics": dict(self._latest_drift_report.get("symbol_metrics", {})),
            "top_contributors": list(self.state.drift_top_contributors),
        }
        export_drift_reports(
            self._drift_dir / f"drift_report_{day}.json",
            self._drift_dir / f"drift_report_{day}.md",
            payload,
        )

    def _apply_drift_gate_overrides(self) -> None:
        drift_state = self.state.drift_state.upper()
        symbol_states = dict(self.state.drift_symbol_states)
        core_symbols = {self._btc_symbol}
        if self._eth_symbol in self._configured_symbols:
            core_symbols.add(self._eth_symbol)
        core_red = any(symbol_states.get(symbol, "GREEN") == "RED" for symbol in core_symbols if symbol in symbol_states)
        red_non_core = sorted(
            [
                symbol
                for symbol, state in symbol_states.items()
                if state == "RED" and symbol not in core_symbols and symbol in self._configured_symbols
            ]
        )
        for symbol in red_non_core:
            if self._symbol_disabled_reasons.get(symbol) != "DRIFT_RED":
                self._symbol_disabled_reasons[symbol] = "DRIFT_RED"
                self._emit_incident(
                    "DRIFT_RED_SYMBOL",
                    {"symbol": symbol, "drift_score": self.state.drift_score, "reason": self.state.drift_reason},
                )
        for symbol, reason in list(self._symbol_disabled_reasons.items()):
            if reason == "DRIFT_RED" and symbol not in red_non_core:
                self._symbol_disabled_reasons.pop(symbol, None)
                self._emit_incident("DRIFT_RECOVERED", {"symbol": symbol, "scope": "symbol"})
                if symbol in self._configured_symbols and symbol not in self.state.symbols_available:
                    self.state.symbols_available.append(symbol)

        if core_red:
            self._policy_current = PolicyVector(
                tax_rate=self._policy_current.tax_rate,
                budget_research=self._policy_current.budget_research,
                budget_scouting=self._policy_current.budget_scouting,
                budget_enforcement=self._policy_current.budget_enforcement,
                budget_automation=self._policy_current.budget_automation,
                risk_aversion=min(4, self._policy_current.risk_aversion + 1),
                venture_cap=0.02,
                admission_strictness=self._policy_current.admission_strictness,
                split_tolerance=self._policy_current.split_tolerance,
            )
            for farm_type in list(self._farm_exposure_caps.keys()):
                self._farm_exposure_caps[farm_type] = round(max(0.0, self._farm_exposure_caps[farm_type] * 0.70), 6)
            venture = next((farm for farm in self.state.farms if farm.farm_type == "VENTURE"), None)
            if venture is not None:
                venture.daily_trade_budget = 0
                venture.budget_remaining = 0
                venture.weight_target = 0.0
            if self._last_drift_state_emitted != "RED_CORE":
                self._emit_incident(
                    "DRIFT_RED_CORE",
                    {"drift_score": self.state.drift_score, "reason": self.state.drift_reason, "venture_cap": 0.02},
                )
                self._last_drift_state_emitted = "RED_CORE"
            self.state.disabled_symbols = sorted(self._symbol_disabled_reasons.keys())
            self.state.symbols_available = [s for s in self.state.symbols_available if s not in self._symbol_disabled_reasons]
            return

        if drift_state == "YELLOW":
            for farm_type in list(self._farm_exposure_caps.keys()):
                self._farm_exposure_caps[farm_type] = round(max(0.0, self._farm_exposure_caps[farm_type] * 0.85), 6)
            for farm in self.state.farms:
                farm.daily_trade_budget = max(0, int(farm.daily_trade_budget * 0.75))
                farm.budget_remaining = min(int(farm.budget_remaining), int(farm.daily_trade_budget))
            if self._last_drift_state_emitted != "YELLOW":
                self._emit_incident(
                    "DRIFT_GATE_YELLOW",
                    {"drift_score": self.state.drift_score, "reason": self.state.drift_reason},
                )
                self._last_drift_state_emitted = "YELLOW"
        else:
            if self._last_drift_state_emitted in {"YELLOW", "RED_CORE"}:
                self._emit_incident("DRIFT_RECOVERED", {"scope": "aggregate", "drift_state": drift_state})
            self._last_drift_state_emitted = "GREEN"
        self.state.disabled_symbols = sorted(self._symbol_disabled_reasons.keys())
        self.state.symbols_available = [s for s in self.state.symbols_available if s not in self._symbol_disabled_reasons]

    def _new_farm(self, state_id: str, farm_type: str, name: str, weight: float, symbol: str) -> Farm:
        budget = max(0, self._farm_daily_budgets.get(farm_type, 0))
        min_hold = max(0, self._farm_min_hold_min.get(farm_type, 0))
        farm_id = self.idgen.next(f"farm_{farm_type.lower()}")
        return Farm(
            id=farm_id,
            name=name,
            state_id=state_id,
            farm_type=farm_type,
            eth_unlocked=True,
            holding=Holding(symbol=symbol, qty=0.0, avg_price=0.0),
            nav=100_000.0 * max(0.0, weight),
            exposure=0.0,
            trades_today=0,
            daily_trade_budget=budget,
            budget_remaining=budget,
            min_hold_min=min_hold,
            cooldown_min=max(self._cooldown_min, min_hold),
            weight_target=max(0.0, weight),
            weight_current=max(0.0, weight),
        )

    def _apply_runtime_farm_weights(self, weights: dict[str, float], *, venture_quarantined: bool) -> None:
        self._farm_weights = dict(weights)
        for farm in self.state.farms:
            weight = max(0.0, float(weights.get(farm.farm_type, 0.0)))
            farm.weight_target = weight
            farm.quarantined = bool(venture_quarantined and farm.farm_type == "VENTURE")

    def _current_sim_day(self) -> str:
        return self._ts()[:10]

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
        if self.state.symbol_feed_quality:
            core_symbols = {self._btc_symbol}
            if self._eth_symbol in self._configured_symbols:
                core_symbols.add(self._eth_symbol)
            core_worst = FEED_QUALITY_HEALTHY
            noncore_worst = FEED_QUALITY_HEALTHY
            for symbol, sym_quality in self.state.symbol_feed_quality.items():
                quality = str(sym_quality).upper()
                if symbol in core_symbols:
                    core_worst = worse_feed_quality(core_worst, quality)
                else:
                    noncore_worst = worse_feed_quality(noncore_worst, quality)
            if core_worst in {FEED_QUALITY_STALE, FEED_QUALITY_DOWN}:
                return FEED_QUALITY_STALE
            feed_quality_state = worse_feed_quality(feed_quality_state, core_worst)
            if core_worst == FEED_QUALITY_HEALTHY and noncore_worst in {
                FEED_QUALITY_DEGRADED,
                FEED_QUALITY_STALE,
                FEED_QUALITY_DOWN,
            }:
                feed_quality_state = FEED_QUALITY_DEGRADED if feed_quality_state != FEED_QUALITY_DOWN else FEED_QUALITY_DOWN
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

    def _generate_bar_for_symbol(self, symbol: str) -> MarketBar:
        open_price = self._symbol_last_price.get(symbol, 1_000.0)
        drift_scale = 0.0035 if symbol.startswith("BTC") else 0.0045
        drift = self.rng_sim.uniform(-drift_scale, drift_scale)
        close_price = max(1e-6, open_price * (1.0 + drift))
        spread = abs(self.rng_sim.uniform(0.00025, 0.0025))
        high = max(open_price, close_price) * (1.0 + spread)
        low = min(open_price, close_price) * (1.0 - spread)
        self._symbol_last_price[symbol] = close_price
        return MarketBar(ts=self._ts(), open=open_price, high=high, low=low, close=close_price, symbol=symbol)

    def _generate_bars(self, symbols: list[str]) -> dict[str, MarketBar]:
        out: dict[str, MarketBar] = {}
        for symbol in symbols:
            bar = self._generate_bar_for_symbol(symbol)
            out[symbol] = bar
            history = self._symbol_bar_history.setdefault(symbol, [])
            history.append(bar)
            if len(history) > 720:
                del history[0 : len(history) - 720]
        return out

    def update_market_data_status(self, status: dict[str, Any]) -> None:
        ws_state = str(status.get("ws_state", "UNKNOWN")).upper()
        self.state.binance_ws_state = ws_state
        self.state.binance_staleness_s = self._float_or_none(status.get("staleness_s"))
        self.state.binance_reconnects_total = int(status.get("reconnects_total", 0) or 0)
        self.state.binance_gaps_detected_total = int(status.get("gaps_detected_total", 0) or 0)
        self.state.binance_gaps_detected_5m = int(status.get("gaps_detected_5m", 0) or 0)
        symbols_available = status.get("symbols_available")
        if isinstance(symbols_available, list):
            parsed_symbols = [str(symbol).strip().upper() for symbol in symbols_available if isinstance(symbol, str) and symbol.strip()]
            self.state.symbols_available = [symbol for symbol in parsed_symbols if symbol in self._configured_symbols]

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

        symbol_map = status.get("symbol_status")
        if not isinstance(symbol_map, dict):
            symbol_map = status.get("per_symbol")
        parsed_symbol_quality: dict[str, str] = {}
        worst_quality = FEED_QUALITY_HEALTHY
        worst_core_quality = FEED_QUALITY_HEALTHY
        worst_noncore_quality = FEED_QUALITY_HEALTHY
        core_stale = False
        symbol_staleness_values: list[float] = []
        symbol_gap_values: list[int] = []
        for symbol in self._configured_symbols:
            details = symbol_map.get(symbol) if isinstance(symbol_map, dict) else None
            if not isinstance(details, dict):
                continue
            sym_ws_state = str(details.get("ws_state", details.get("feed_quality_state", "UNKNOWN"))).upper()
            sym_staleness = self._float_or_none(details.get("staleness_s"))
            sym_gaps = int(details.get("gaps_detected_5m", 0) or 0)
            if sym_staleness is not None:
                symbol_staleness_values.append(sym_staleness)
            symbol_gap_values.append(sym_gaps)
            sym_quality = classify_feed_quality(
                sym_staleness,
                sym_gaps,
                down=sym_ws_state == FEED_QUALITY_DOWN,
                config=FeedQualityConfig(stale_s=self._ws_stale_s, gap_hard_count_5m=self._gap_hard_count_5m),
            )
            sym_quality = worse_feed_quality(sym_quality, sym_ws_state)
            parsed_symbol_quality[symbol] = sym_quality
            worst_quality = worse_feed_quality(worst_quality, sym_quality)
            is_core = symbol == self._btc_symbol or symbol == self._eth_symbol
            if is_core:
                worst_core_quality = worse_feed_quality(worst_core_quality, sym_quality)
            else:
                worst_noncore_quality = worse_feed_quality(worst_noncore_quality, sym_quality)
            if is_core and sym_quality in {FEED_QUALITY_STALE, FEED_QUALITY_DOWN}:
                core_stale = True
            if (not is_core) and sym_quality in {FEED_QUALITY_STALE, FEED_QUALITY_DOWN}:
                self._symbol_disabled_reasons[symbol] = "STALE"
                if not self._symbol_stale_incident_active.get(symbol, False):
                    self._emit_incident(
                        "SYMBOL_DISABLED_STALE",
                        {"symbol": symbol, "feed_quality": sym_quality},
                    )
                    self._symbol_stale_incident_active[symbol] = True
            elif symbol in self._symbol_disabled_reasons and self._symbol_disabled_reasons[symbol] == "STALE":
                self._symbol_disabled_reasons.pop(symbol, None)
                if self._symbol_stale_incident_active.get(symbol, False):
                    self._emit_incident(
                        "SYMBOL_REENABLED",
                        {"symbol": symbol, "feed_quality": sym_quality},
                    )
                self._symbol_stale_incident_active[symbol] = False

            last_close_symbol = details.get("last_kline_close_ts")
            if isinstance(last_close_symbol, str):
                close_epoch = self._parse_iso_ts(last_close_symbol)
                if close_epoch is not None:
                    previous_epoch = self._symbol_market_close_epoch.get(symbol)
                    if previous_epoch is None or close_epoch > previous_epoch:
                        self._symbol_market_close_epoch[symbol] = close_epoch
                    if self._last_market_close_epoch is None or close_epoch > self._last_market_close_epoch:
                        self._last_market_close_epoch = close_epoch
                        self._last_market_close_advanced_wall_ts = self._clock()
                        self.state.last_market_bar_close_ts = last_close_symbol

        if parsed_symbol_quality:
            self.state.symbol_feed_quality = dict(parsed_symbol_quality)
            self.state.binance_staleness_s = max(symbol_staleness_values) if symbol_staleness_values else self.state.binance_staleness_s
            self.state.binance_gaps_detected_5m = max(symbol_gap_values) if symbol_gap_values else self.state.binance_gaps_detected_5m
            effective_quality = worst_core_quality
            if effective_quality == FEED_QUALITY_HEALTHY and worst_noncore_quality in {
                FEED_QUALITY_DEGRADED,
                FEED_QUALITY_STALE,
                FEED_QUALITY_DOWN,
            }:
                effective_quality = FEED_QUALITY_DEGRADED
            if core_stale:
                effective_quality = FEED_QUALITY_STALE
            self.state.binance_feed_quality_state = effective_quality
            enabled_symbols = [symbol for symbol in self.state.symbols_available if symbol not in self._symbol_disabled_reasons]
            if enabled_symbols:
                self.state.symbols_available = enabled_symbols
            self.state.disabled_symbols = sorted(self._symbol_disabled_reasons.keys())
            if self._btc_symbol in self.state.symbol_feed_quality:
                btc_close = symbol_map.get(self._btc_symbol, {}).get("last_kline_close_ts") if isinstance(symbol_map, dict) else None
                if isinstance(btc_close, str):
                    self.state.binance_last_kline_close_ts = btc_close
        else:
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

    def _emit_fill_event(self, farm: Farm, fill, reason: str) -> None:
        farm.last_fill_ts = self._ts()
        farm.next_allowed_trade_ts = (
            datetime.fromisoformat(self._ts().replace("Z", "+00:00")) + timedelta(minutes=max(farm.min_hold_min, farm.cooldown_min))
        ).isoformat().replace("+00:00", "Z")
        farm.exposure = (farm.holding.qty * fill.fill_price) / max(self.state.sim_nav, 1.0)
        farm.nav = max(0.0, farm.nav - fill.fee_paid - fill.slippage_paid)
        self._farm_fill_events_total += 1

        self._append_event(
            {
                "type": "FARM_FILL",
                "ts": self._ts(),
                "step": self.state.step,
                "payload": {
                    "farm_id": farm.id,
                    "farm_type": farm.farm_type,
                    "symbol": farm.holding.symbol,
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
                        "farm_id": farm.id,
                        "farm_type": farm.farm_type,
                        "symbol": farm.holding.symbol,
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
                        "farm_id": farm.id,
                        "farm_type": farm.farm_type,
                        "symbol": farm.holding.symbol,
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
                    "farm_id": farm.id,
                    "symbol": farm.holding.symbol,
                    "fill_price": round(fill.fill_price, 6),
                    "filled_qty": fill.filled_qty,
                    "notional": round(fill.notional, 6),
                    "order_type": fill.order_type,
                },
            }
        )
        self._append_event(
            {
                "type": "FARM_POSITION_UPDATE",
                "ts": self._ts(),
                "step": self.state.step,
                "payload": {
                    "farm_id": farm.id,
                    "farm_type": farm.farm_type,
                    "qty": round(farm.holding.qty, 8),
                    "avg_price": round(farm.holding.avg_price, 6),
                    "exposure": round(farm.exposure, 8),
                    "trades_today": farm.trades_today,
                    "budget_remaining": farm.budget_remaining,
                },
            }
        )
        day_key = self._current_sim_day()
        if farm.budget_remaining == 0 and farm.budget_exhausted_event_day != day_key:
            self._append_event(
                {
                    "type": "FARM_BUDGET_EXHAUSTED",
                    "ts": self._ts(),
                    "step": self.state.step,
                    "payload": {"farm_id": farm.id, "farm_type": farm.farm_type, "day": day_key},
                }
            )
            farm.budget_exhausted_event_day = day_key
        self._last_fill_step = self.state.step

    def _farm_by_type(self, farm_type: str) -> Farm:
        for farm in self.state.farms:
            if farm.farm_type == farm_type:
                return farm
        raise KeyError(f"unknown farm_type={farm_type}")

    def _sync_trade_counters(self) -> None:
        self.state.trades_today = sum(int(farm.trades_today) for farm in self.state.farms)

    def _reset_daily_trade_budgets_if_needed(self) -> None:
        day_key = self._current_sim_day()
        if self.state.last_budget_reset_day is None:
            self.state.last_budget_reset_day = day_key
            return
        if day_key == self.state.last_budget_reset_day:
            return

        for farm in self.state.farms:
            farm.trades_today = 0
            farm.budget_remaining = max(0, int(farm.daily_trade_budget))
            farm.budget_exhausted_event_day = None
            self._append_event(
                {
                    "type": "FARM_BUDGET_RESET",
                    "ts": self._ts(),
                    "step": self.state.step,
                    "payload": {
                        "farm_id": farm.id,
                        "farm_type": farm.farm_type,
                        "day": day_key,
                        "daily_budget": farm.daily_trade_budget,
                    },
                }
            )

        self.state.trades_today = 0
        self.state.last_budget_reset_day = day_key

    def _effective_budget_remaining(self, farm: Farm) -> int:
        remaining = max(0, int(farm.budget_remaining))
        if self.state.binance_feed_quality_state != FEED_QUALITY_DEGRADED:
            return remaining
        degraded_cap = max(0, int(int(farm.daily_trade_budget) * max(0.0, self._degraded_trade_budget_factor)))
        degraded_remaining = max(0, degraded_cap - int(farm.trades_today))
        return min(remaining, degraded_remaining)

    def _base_target_exposure(self, farm: Farm, momentum: float) -> float:
        if self._farm_flip_policy:
            desired_sign = 1.0 if self.state.step % 2 == 0 else -1.0
        else:
            if abs(momentum) < max(0.0, self._strategy_hysteresis):
                return farm.exposure
            desired_sign = 1.0 if momentum > 0.0 else -1.0

        magnitude_by_farm = {
            "CORE_BTC": min(0.40, max(0.05, farm.weight_target)),
            "CORE_ETH": min(0.35, max(0.04, farm.weight_target + 0.02)),
            "ADAPTIVE": min(0.35, max(0.05, farm.weight_target + 0.05)),
            "VENTURE": min(0.30, max(0.03, farm.weight_target + 0.05)),
        }
        magnitude = magnitude_by_farm.get(farm.farm_type, 0.10)
        cap = max(0.0, float(self._farm_exposure_caps.get(farm.farm_type, 1.0)))
        return desired_sign * min(magnitude, cap)

    def _emit_gate_block_event(self, farm: Farm, reason: str, target_exposure: float) -> None:
        if reason not in {REASON_MIN_HOLD_ACTIVE, REASON_COOLDOWN_ACTIVE, REASON_EXEC_FROZEN, REASON_DATA_DEGRADED_CLAMP}:
            return
        self._append_event(
            {
                "type": "FARM_GATE_BLOCKED",
                "ts": self._ts(),
                "step": self.state.step,
                "payload": {
                    "farm_id": farm.id,
                    "farm_type": farm.farm_type,
                    "reason": reason,
                    "target_exposure": round(target_exposure, 8),
                    "current_exposure": round(farm.exposure, 8),
                },
            }
        )

    def _route_farm_intents(self, decision_bars: dict[str, MarketBar]) -> None:
        if not self.state.execution_enabled:
            return
        if not decision_bars:
            return
        if not self._farm_flip_policy and self.state.step % 2 != 0:
            return

        gate_config = FarmGateConfig(
            hysteresis_delta=self._farm_hysteresis_delta,
            confirm_steps=self._farm_confirm_steps,
            cooldown_min=self._cooldown_min,
            feed_quality_state=self.state.binance_feed_quality_state,
            execution_frozen=self.state.execution_frozen,
            degraded_exposure_cap=self._degraded_exposure_cap,
        )
        day_key = self._current_sim_day()

        for farm in self.state.farms:
            symbol = farm.holding.symbol or self._trading_symbol
            decision_bar = decision_bars.get(symbol)
            if decision_bar is None:
                if not self._symbol_data_missing_active.get(symbol, False):
                    self._emit_incident(
                        "SYMBOL_DATA_MISSING",
                        {
                            "symbol": symbol,
                            "farm_id": farm.id,
                            "farm_type": farm.farm_type,
                            "active_symbols": list(self.state.active_symbols),
                        },
                    )
                    self._symbol_data_missing_active[symbol] = True
                continue
            self._symbol_data_missing_active[symbol] = False
            momentum = (decision_bar.close - decision_bar.open) / max(decision_bar.open, 1e-6)
            target_exposure = self._base_target_exposure(farm, momentum)

            original_budget_remaining = farm.budget_remaining
            farm.budget_remaining = self._effective_budget_remaining(farm)
            prev_reason = farm.last_gate_reason
            gated_target, reason_code = apply_trade_gates(
                farm_state=farm,
                target_exposure=target_exposure,
                sim_ts=self._ts(),
                step_index=self.state.step,
                config=gate_config,
            )
            farm.budget_remaining = original_budget_remaining

            if reason_code != REASON_OK:
                if reason_code == REASON_BUDGET_EXHAUSTED and farm.budget_exhausted_event_day != day_key:
                    self._append_event(
                        {
                            "type": "FARM_BUDGET_EXHAUSTED",
                            "ts": self._ts(),
                            "step": self.state.step,
                            "payload": {"farm_id": farm.id, "farm_type": farm.farm_type, "day": day_key},
                        }
                    )
                    farm.budget_exhausted_event_day = day_key
                if reason_code != prev_reason:
                    self._emit_gate_block_event(farm, reason_code, target_exposure)
                continue

            delta_exposure = gated_target - farm.exposure
            if abs(delta_exposure) <= 1e-10:
                continue

            decision_price = max(decision_bar.close, 1e-6)
            qty = abs(delta_exposure) * max(self.state.sim_nav, 1.0) / decision_price
            if self.state.binance_feed_quality_state == FEED_QUALITY_DEGRADED:
                qty *= min(1.0, max(0.0, self._degraded_trade_budget_factor))
            if qty <= 1e-10:
                if REASON_DATA_DEGRADED_CLAMP != prev_reason:
                    self._emit_gate_block_event(farm, REASON_DATA_DEGRADED_CLAMP, target_exposure)
                farm.last_gate_reason = REASON_DATA_DEGRADED_CLAMP
                continue

            side = "BUY" if delta_exposure > 0.0 else "SELL"
            intent = OrderIntent(
                farm_id=farm.id,
                symbol=symbol,
                side=side,
                qty=qty,
                submitted_step=self.state.step,
                submitted_ts=self._ts(),
                order_type=self.router.config.exec_mode_default,
            )
            if not intent.farm_id:
                raise AssertionError("all order intents must be farm-tagged")
            intent = make_limit_intent(intent, decision_bar, self.router.config)
            decision = self.router.submit(self.state, intent, decision_bar=decision_bar)
            self._append_event(
                {
                    "type": "FARM_TRADE_OPEN",
                    "ts": self._ts(),
                    "step": self.state.step,
                    "payload": {
                        "status": "accepted" if decision.accepted else "rejected",
                        "reason": decision.reason,
                        "farm_id": farm.id,
                        "farm_type": farm.farm_type,
                        "symbol": intent.symbol,
                        "side": intent.side,
                        "qty": intent.qty,
                        "order_type": intent.order_type,
                        "limit_price": round(intent.limit_price, 6) if intent.limit_price is not None else None,
                        "target_exposure": round(gated_target, 8),
                        "current_exposure": round(farm.exposure, 8),
                    },
                }
            )

    def _update_farm_nav_and_exposure(self, bars_by_symbol: dict[str, MarketBar]) -> None:
        nav_mark_delta = 0.0
        for farm in self.state.farms:
            bar = bars_by_symbol.get(farm.holding.symbol)
            if bar is None:
                continue
            delta = (bar.close - bar.open) * farm.holding.qty
            farm.nav = max(0.0, farm.nav + delta)
            nav_mark_delta += delta
        self.state.sim_nav += nav_mark_delta

        denominator = max(self.state.sim_nav, 1.0)
        for farm in self.state.farms:
            bar = bars_by_symbol.get(farm.holding.symbol)
            close_price = bar.close if bar is not None else self._symbol_last_price.get(farm.holding.symbol, 1.0)
            farm.exposure = (farm.holding.qty * close_price) / denominator
            farm.weight_current = max(0.0, farm.nav) / denominator

    @staticmethod
    def _std(values: list[float]) -> float:
        if len(values) < 2:
            return 0.0
        mean = sum(values) / len(values)
        variance = sum((value - mean) ** 2 for value in values) / (len(values) - 1)
        return max(0.0, variance) ** 0.5

    def _check_venture_quarantine(self) -> None:
        venture = self._farm_by_type("VENTURE")
        nav = max(0.0, float(venture.nav))
        self._venture_nav_peak = max(self._venture_nav_peak, nav)
        if self._venture_last_nav > 0.0:
            ret = (nav - self._venture_last_nav) / self._venture_last_nav
            self._venture_returns.append(ret)
            if len(self._venture_returns) > 240:
                self._venture_returns = self._venture_returns[-240:]
        self._venture_last_nav = max(nav, 1e-9)

        peak = max(self._venture_nav_peak, 1e-9)
        drawdown = (peak - nav) / peak
        volatility = self._std(self._venture_returns)
        if self.state.venture_quarantine_active:
            return
        if drawdown < self._venture_max_dd and volatility < self._venture_vol_cap:
            return

        venture_weight = min(
            self._venture_cap,
            self._base_farm_weights.get("VENTURE", 0.0),
            max(0.0, self._venture_quarantine_weight),
        )
        remainder = max(0.0, 1.0 - venture_weight)
        core_base = self._base_farm_weights.get("CORE_BTC", 0.0)
        adaptive_base = self._base_farm_weights.get("ADAPTIVE", 0.0)
        ca_total = core_base + adaptive_base
        if ca_total <= 0.0:
            core_weight = remainder
            adaptive_weight = 0.0
        else:
            core_weight = remainder * (core_base / ca_total)
            adaptive_weight = remainder * (adaptive_base / ca_total)
        self._apply_runtime_farm_weights(
            {
                "CORE_BTC": core_weight,
                "ADAPTIVE": adaptive_weight,
                "VENTURE": venture_weight,
            },
            venture_quarantined=True,
        )
        self.state.venture_quarantine_active = True
        self.state.venture_quarantine_generations_remaining = max(1, self._venture_quarantine_gens)
        self._emit_incident(
            "VENTURE_QUARANTINED",
            {
                "drawdown": round(drawdown, 8),
                "volatility": round(volatility, 8),
                "max_drawdown_threshold": self._venture_max_dd,
                "volatility_threshold": self._venture_vol_cap,
                "quarantine_generations": self.state.venture_quarantine_generations_remaining,
                "venture_weight": venture_weight,
            },
        )

    def _advance_quarantine_generation(self) -> None:
        if not self.state.venture_quarantine_active:
            return
        remaining = max(0, int(self.state.venture_quarantine_generations_remaining) - 1)
        self.state.venture_quarantine_generations_remaining = remaining
        if remaining > 0:
            return
        self.state.venture_quarantine_active = False
        self._apply_runtime_farm_weights(dict(self._base_farm_weights), venture_quarantined=False)
        self._emit_incident(
            "VENTURE_UNQUARANTINED",
            {
                "restored_weights": dict(self._farm_weights),
                "generation_step": self.state.step,
            },
        )

    def _validate_trade_count_invariant(self) -> None:
        if self.state.trades_total != self._farm_fill_events_total:
            raise AssertionError(
                f"trade_count_mismatch trades_total={self.state.trades_total} fill_events={self._farm_fill_events_total}"
            )
        expected_today = sum(int(farm.trades_today) for farm in self.state.farms)
        if self.state.trades_today != expected_today:
            raise AssertionError(
                f"trade_count_mismatch_today trades_today={self.state.trades_today} farm_sum={expected_today}"
            )

    @staticmethod
    def _returns_from_curve(curve: list[float]) -> list[float]:
        if len(curve) < 2:
            return []
        out: list[float] = []
        for prev, curr in zip(curve[:-1], curve[1:]):
            if prev == 0:
                out.append(0.0)
            else:
                out.append((curr - prev) / prev)
        return out

    @staticmethod
    def _ewma_volatility(returns: list[float], alpha: float = 0.94) -> float:
        if not returns:
            return 0.0
        var = 0.0
        for ret in returns:
            var = alpha * var + (1.0 - alpha) * (ret * ret)
        return max(0.0, var) ** 0.5

    def _update_dual_curves_state(self) -> None:
        self.state.nav_core = sum(farm.nav for farm in self.state.farms if farm.farm_type in {"CORE_BTC", "CORE_ETH"})
        self.state.nav_adaptive = next((farm.nav for farm in self.state.farms if farm.farm_type == "ADAPTIVE"), 0.0)
        self.state.nav_venture = next((farm.nav for farm in self.state.farms if farm.farm_type == "VENTURE"), 0.0)
        self.state.nav_total = sum(max(0.0, farm.nav) for farm in self.state.farms)
        self.state.sim_nav = self.state.nav_total
        self.state.food_total = self.state.food_reserve
        self.state.food_security_index = self.state.food_total / max(1e-9, self._food_maintenance_per_capita)
        total_core_weight = sum(max(0.0, farm.weight_target) for farm in self.state.farms if farm.farm_type in {"CORE_BTC", "CORE_ETH"})
        split: dict[str, float] = {}
        if total_core_weight > 0:
            for farm in self.state.farms:
                if farm.farm_type in {"CORE_BTC", "CORE_ETH"}:
                    split[farm.holding.symbol] = round(max(0.0, farm.weight_target) / total_core_weight, 6)
        self.state.core_allocation_split = split

    def _update_go_score(self) -> None:
        nav_curve = [close for _day, close in self._daily_nav_closes]
        if not nav_curve:
            nav_curve = [self.state.nav_total]
        returns = self._returns_from_curve(nav_curve)
        mdd = max_drawdown(nav_curve)
        vol = volatility(returns)
        go_inputs = GoScoreInputs(
            calmar=calmar(returns, nav_curve),
            sharpe=sharpe(returns),
            volatility=vol,
            max_drawdown=mdd,
            turnover=float(self.state.trades_today),
            robustness_penalty=float(1 if self.state.venture_quarantine_active else 0),
        )
        score, components = compute_go_score(go_inputs, safe_ranges=self._go_score_safe_ranges)
        self.state.go_score_current = score
        self.state.go_score_components = components
        last7 = [s for _day, s in self._daily_go_scores[-7:]]
        if last7:
            self.state.go_score_rolling_7d = round(sum(last7) / len(last7), 4)
        else:
            self.state.go_score_rolling_7d = score

    def _append_step_metrics_artifact(self, fee_drag: float, slippage_drag: float, turnover_per_day: float) -> None:
        self._append_csv_row(
            self._metrics_step_path,
            [
                "ts",
                "step",
                "day",
                "nav_total",
                "food_total",
                "nav_core",
                "nav_adaptive",
                "nav_venture",
                "food_security_index",
                "go_score_current",
                "go_score_rolling_7d",
                "fee_drag",
                "slippage_drag",
                "turnover_per_day",
                "trades_today",
                "feed_quality_state",
                "drift_state",
                "active_symbols",
                "disabled_symbols",
                "era_name",
                "policy_preset_name",
                "villages_count",
                "towns_count",
                "cities_count",
            ],
            {
                "ts": self._ts(),
                "step": self.state.step,
                "day": self._current_sim_day(),
                "nav_total": round(self.state.nav_total, 6),
                "food_total": round(self.state.food_total, 6),
                "nav_core": round(self.state.nav_core, 6),
                "nav_adaptive": round(self.state.nav_adaptive, 6),
                "nav_venture": round(self.state.nav_venture, 6),
                "food_security_index": round(self.state.food_security_index, 8),
                "go_score_current": round(self.state.go_score_current, 4),
                "go_score_rolling_7d": round(self.state.go_score_rolling_7d, 4),
                "fee_drag": round(fee_drag, 8),
                "slippage_drag": round(slippage_drag, 8),
                "turnover_per_day": round(turnover_per_day, 8),
                "trades_today": int(self.state.trades_today),
                "feed_quality_state": self.state.binance_feed_quality_state,
                "drift_state": self.state.drift_state,
                "active_symbols": ",".join(self.state.active_symbols),
                "disabled_symbols": ",".join(self.state.disabled_symbols),
                "era_name": self.state.era_name,
                "policy_preset_name": self.state.policy_preset_name,
                "villages_count": int(self.state.villages_count),
                "towns_count": int(self.state.towns_count),
                "cities_count": int(self.state.cities_count),
            },
        )

    def _events_for_day(self, day: str) -> list[dict[str, Any]]:
        prefix = f"{day}T"
        return [evt for evt in self.state.events if isinstance(evt.get("ts"), str) and str(evt.get("ts")).startswith(prefix)]

    def _day_metrics_payload(self, day: str) -> dict[str, Any]:
        day_events = self._events_for_day(day)
        tick_events = [evt for evt in day_events if evt.get("type") == "tick.close"]
        if not tick_events:
            nav_close = self.state.nav_total
            food_close = self.state.food_total
        else:
            nav_close = float(tick_events[-1].get("payload", {}).get("sim_nav", self.state.nav_total))
            food_close = float(tick_events[-1].get("payload", {}).get("food_reserve", self.state.food_total))
        self._daily_nav_closes.append((day, nav_close))
        nav_curve = [close for _d, close in self._daily_nav_closes]
        returns = self._returns_from_curve(nav_curve)
        ewma_vol = self._ewma_volatility(returns)
        day_fill_events = [evt for evt in day_events if evt.get("type") == "FARM_FILL"]
        day_notional = sum(float(evt.get("payload", {}).get("notional", 0.0)) for evt in day_fill_events)
        day_fee = sum(float(evt.get("payload", {}).get("fee", 0.0)) for evt in day_fill_events)
        day_slip = sum(float(evt.get("payload", {}).get("slippage", 0.0)) for evt in day_fill_events)
        day_trades = len(day_fill_events)
        incidents = {
            "data_degraded_count": len([evt for evt in day_events if evt.get("type") == "DATA_DEGRADED"]),
            "data_stale_count": len([evt for evt in day_events if evt.get("type") == "DATA_STALE"]),
            "venture_quarantined_count": len([evt for evt in day_events if evt.get("type") == "VENTURE_QUARANTINED"]),
        }
        go_inputs = GoScoreInputs(
            calmar=calmar(returns, nav_curve),
            sharpe=sharpe(returns),
            volatility=volatility(returns),
            max_drawdown=max_drawdown(nav_curve),
            turnover=float(day_trades),
            robustness_penalty=float(1 if incidents["venture_quarantined_count"] > 0 else 0),
        )
        go_score, components = compute_go_score(go_inputs, safe_ranges=self._go_score_safe_ranges)
        self.state.go_score_current = go_score
        self.state.go_score_components = components
        self._daily_go_scores.append((day, go_score))
        rolling7 = [score for _d, score in self._daily_go_scores[-7:]]
        rolling7_score = round(sum(rolling7) / len(rolling7), 4) if rolling7 else go_score
        self.state.go_score_rolling_7d = rolling7_score

        summary = {
            "day": day,
            "go_score_current": round(go_score, 4),
            "go_score_rolling_7d": round(rolling7_score, 4),
            "go_score_components": dict(components),
            "sharpe": round(sharpe(returns), 8),
            "sortino": round(sortino(returns), 8),
            "calmar": round(calmar(returns, nav_curve), 8),
            "volatility": round(volatility(returns), 8),
            "volatility_ewma": round(ewma_vol, 8),
            "max_drawdown": round(max_drawdown(nav_curve), 8),
            "turnover_trades_per_day": float(day_trades),
            "turnover_notional_day": round(day_notional, 8),
            "fee_drag": round(day_fee / max(nav_close, 1.0), 8),
            "slippage_drag": round(day_slip / max(nav_close, 1.0), 8),
            "nav_close": round(nav_close, 6),
            "food_close": round(food_close, 6),
            "food_security_index": round(self.state.food_security_index, 8),
            "drift_state": self.state.drift_state,
            "drift_score": round(self.state.drift_score, 6),
            "era_name": self.state.era_name,
            "policy_preset_name": self.state.policy_preset_name,
            **incidents,
        }
        self._append_csv_row(
            self._metrics_day_path,
            [
                "day",
                "go_score_current",
                "go_score_rolling_7d",
                "sharpe",
                "sortino",
                "calmar",
                "volatility",
                "volatility_ewma",
                "max_drawdown",
                "turnover_trades_per_day",
                "fee_drag",
                "slippage_drag",
                "nav_close",
                "food_close",
                "food_security_index",
                "data_degraded_count",
                "data_stale_count",
                "venture_quarantined_count",
                "drift_state",
                "drift_score",
                "era_name",
                "policy_preset_name",
            ],
            {k: summary[k] for k in [
                "day",
                "go_score_current",
                "go_score_rolling_7d",
                "sharpe",
                "sortino",
                "calmar",
                "volatility",
                "volatility_ewma",
                "max_drawdown",
                "turnover_trades_per_day",
                "fee_drag",
                "slippage_drag",
                "nav_close",
                "food_close",
                "food_security_index",
                "data_degraded_count",
                "data_stale_count",
                "venture_quarantined_count",
                "drift_state",
                "drift_score",
            ]},
        )
        return summary

    def _write_council_artifacts(self, day: str, minutes_md: str, minutes_json: dict[str, Any]) -> None:
        if self._council_dir is None:
            return
        md_path = self._council_dir / f"minutes_{day}.md"
        json_path = self._council_dir / f"minutes_{day}.json"
        md_path.write_text(minutes_md, encoding="utf-8")
        json_path.write_text(json.dumps(minutes_json, sort_keys=True, indent=2) + "\n", encoding="utf-8")

    def _validate_policy_decision_payload(self, payload: dict[str, Any]) -> None:
        if self._policy_schema is None:
            return
        validator = Draft202012Validator(self._policy_schema, format_checker=FormatChecker())
        normalized_payload = json.loads(json.dumps(payload), parse_float=Decimal)
        errors = sorted(validator.iter_errors(normalized_payload), key=lambda err: list(err.path))
        if errors:
            raise ValueError(f"invalid policy_decision payload: {errors[0].message}")

    def _write_policy_decision_artifact(
        self,
        sim_day: str,
        generation_index: int,
        payload: dict[str, Any],
        source_suffix: str | None = None,
    ) -> None:
        if self._policy_decisions_dir is None:
            return
        self._validate_policy_decision_payload(payload)
        suffix = ""
        if isinstance(source_suffix, str) and source_suffix.strip():
            suffix = f"_{source_suffix.strip().lower()}"
        path = self._policy_decisions_dir / f"policy_decision_{sim_day}_{generation_index:04d}{suffix}.json"
        path.write_text(json.dumps(payload, sort_keys=True, indent=2) + "\n", encoding="utf-8")

    def _recent_tick_events(self, window: int = 240) -> list[dict[str, Any]]:
        ticks = [evt for evt in self.state.events if evt.get("type") == "tick.close"]
        return ticks[-window:]

    def _recent_metrics_for_policy(self) -> dict[str, float]:
        ticks = self._recent_tick_events(window=max(16, self.config.generation_interval_minutes * 2))
        nav_curve = [float(evt.get("payload", {}).get("sim_nav", self.state.nav_total)) for evt in ticks]
        if not nav_curve:
            nav_curve = [self.state.nav_total]
        returns = self._returns_from_curve(nav_curve)
        gm = 0.0 if len(nav_curve) < 2 else (nav_curve[-1] / max(nav_curve[0], 1e-9)) - 1.0
        food_security = float(self.state.food_security_index)
        return {
            "gm": float(gm),
            "volatility": float(volatility(returns)),
            "mdd": float(max_drawdown(nav_curve)),
            "turnover": float(self.state.trades_today),
            "fee_drag": float(self.state.total_fees_paid / max(self.state.nav_total, 1.0)),
            "slippage_drag": float(self.state.total_slippage_paid / max(self.state.nav_total, 1.0)),
            "food_security_index": food_security,
            "data_degraded_count": float(len([evt for evt in self.state.events[-500:] if evt.get("type") == "DATA_DEGRADED"])),
            "data_stale_count": float(len([evt for evt in self.state.events[-500:] if evt.get("type") == "DATA_STALE"])),
            "drift_score": float(self.state.drift_score),
        }

    def _roi_estimates_payload(self) -> dict[str, float]:
        payload = {
            "mu_R": float(self._roi_means["mu_R"]),
            "mu_S": float(self._roi_means["mu_S"]),
            "mu_E": float(self._roi_means["mu_E"]),
            "mu_A": float(self._roi_means["mu_A"]),
            "sigma_R": float(self._roi_sigmas["sigma_R"]),
            "sigma_S": float(self._roi_sigmas["sigma_S"]),
            "sigma_E": float(self._roi_sigmas["sigma_E"]),
            "sigma_A": float(self._roi_sigmas["sigma_A"]),
            "kappa_u": float(self._roi_kappa_u),
        }
        return {key: round(value, 8) for key, value in payload.items()}

    def _update_roi_estimates(self, daily_metrics: dict[str, Any]) -> None:
        obs = {
            "mu_R": max(0.0, float(daily_metrics.get("go_score_current", 0.0)) / 100.0),
            "mu_S": max(0.0, 1.0 - float(daily_metrics.get("max_drawdown", 0.0))),
            "mu_E": max(0.0, 1.0 - float(daily_metrics.get("turnover_trades_per_day", 0.0)) / 20.0),
            "mu_A": max(0.0, 1.0 - float(daily_metrics.get("fee_drag", 0.0) + daily_metrics.get("slippage_drag", 0.0))),
        }
        for key, observed in obs.items():
            prev = float(self._roi_means[key])
            updated = 0.85 * prev + 0.15 * observed
            self._roi_means[key] = round(updated, 8)
            sigma_key = key.replace("mu_", "sigma_")
            sigma_prev = float(self._roi_sigmas[sigma_key])
            sigma_updated = max(0.01, (0.90 * sigma_prev) + (0.10 * abs(observed - updated)))
            self._roi_sigmas[sigma_key] = round(sigma_updated, 8)

    def _apply_policy_runtime(self, policy: PolicyVector) -> dict[str, Any]:
        derived = derived_farm_limits_for_risk(policy.risk_aversion)
        self._policy_current = policy
        self._venture_cap = float(policy.venture_cap)
        if not self._farm_hysteresis_explicit:
            self._farm_hysteresis_delta = float(derived.hysteresis)
        self._farm_exposure_caps = {
            "CORE_BTC": float(derived.core_cap),
            "CORE_ETH": float(derived.core_cap),
            "ADAPTIVE": float(derived.adaptive_cap),
            "VENTURE": float(derived.venture_cap),
        }
        target_core_budget = int(derived.core_trades)
        if self._core_trades_budget_explicit:
            target_core_budget = min(target_core_budget, int(self._farm_daily_budgets["CORE_BTC"]))
        core_eth_enabled = self._eth_unlocked() and any(farm.farm_type == "CORE_ETH" for farm in self.state.farms)
        core_btc_budget = target_core_budget
        core_eth_budget = 0
        if core_eth_enabled:
            core_btc_budget = (target_core_budget + 1) // 2
            core_eth_budget = target_core_budget - core_btc_budget
        self._farm_daily_budgets["CORE_BTC"] = core_btc_budget
        self._farm_daily_budgets["CORE_ETH"] = core_eth_budget
        suggested_adaptive_budget, suggested_venture_budget = suggested_trade_budgets_from_core(target_core_budget)
        target_adaptive_budget = suggested_adaptive_budget
        if self._adaptive_trades_budget_explicit:
            target_adaptive_budget = min(target_adaptive_budget, int(self._farm_daily_budgets["ADAPTIVE"]))
        self._farm_daily_budgets["ADAPTIVE"] = target_adaptive_budget
        target_venture_budget = suggested_venture_budget
        if self._venture_trades_budget_explicit:
            target_venture_budget = min(target_venture_budget, int(self._farm_daily_budgets["VENTURE"]))
        self._farm_daily_budgets["VENTURE"] = target_venture_budget
        core_farm = next((farm for farm in self.state.farms if farm.farm_type == "CORE_BTC"), None)
        if core_farm is not None:
            core_farm.daily_trade_budget = int(core_btc_budget)
            core_farm.budget_remaining = min(int(core_farm.budget_remaining), int(core_btc_budget))
        core_eth_farm = next((farm for farm in self.state.farms if farm.farm_type == "CORE_ETH"), None)
        if core_eth_farm is not None:
            core_eth_farm.daily_trade_budget = int(core_eth_budget)
            core_eth_farm.budget_remaining = min(int(core_eth_farm.budget_remaining), int(core_eth_budget))
        adaptive_farm = next((farm for farm in self.state.farms if farm.farm_type == "ADAPTIVE"), None)
        if adaptive_farm is not None:
            adaptive_farm.daily_trade_budget = int(target_adaptive_budget)
            adaptive_farm.budget_remaining = min(int(adaptive_farm.budget_remaining), int(target_adaptive_budget))
        venture_farm = next((farm for farm in self.state.farms if farm.farm_type == "VENTURE"), None)
        if venture_farm is not None:
            venture_farm.daily_trade_budget = int(target_venture_budget)
            venture_farm.budget_remaining = min(int(venture_farm.budget_remaining), int(target_venture_budget))
        core = float(self._base_farm_weights.get("CORE_BTC", 0.80))
        adaptive = float(self._base_farm_weights.get("ADAPTIVE", 0.15))
        venture = min(float(policy.venture_cap), float(self._base_farm_weights.get("VENTURE", 0.05)))
        self._base_farm_weights = self._normalize_farm_weights(core, adaptive, venture)
        if core_eth_enabled:
            core_split = max(0.0, self._base_farm_weights.get("CORE_BTC", 0.0))
            self._farm_weights["CORE_BTC"] = round(core_split * 0.5, 6)
            self._farm_weights["CORE_ETH"] = round(core_split * 0.5, 6)
        else:
            self._farm_weights["CORE_BTC"] = self._base_farm_weights.get("CORE_BTC", 0.0)
            self._farm_weights["CORE_ETH"] = 0.0
        self._farm_weights["ADAPTIVE"] = self._base_farm_weights.get("ADAPTIVE", 0.0)
        self._farm_weights["VENTURE"] = self._base_farm_weights.get("VENTURE", 0.0)
        if not self.state.venture_quarantine_active:
            self._apply_runtime_farm_weights(dict(self._farm_weights), venture_quarantined=False)
        self.state.policy_current = policy.to_dict()
        self.state.policy_derived_limits = derived.to_dict()
        return derived.to_dict()

    def _policy_set_payload(
        self,
        *,
        selected_policy: PolicyVector,
        derived_limits: dict[str, Any],
        reasons: list[str],
        sim_day: str,
        notes: str | None = None,
    ) -> dict[str, Any]:
        state_id = self.state.states[0].id if self.state.states else "state_unknown"
        max_delta = {
            "tax_step": int(self._policy_config.tax_step),
            "budgets_l1": float(self._policy_config.budgets_l1),
            "risk_step": int(self._policy_config.risk_step),
            "venture_step": int(self._policy_config.venture_step),
            "admission_step": int(self._policy_config.admission_step),
            "split_step": int(self._policy_config.split_step),
        }
        core_trades = int(derived_limits.get("core_trades", 0))
        if core_trades <= 0:
            core_trades = int(self._farm_daily_budgets.get("CORE_BTC", 0)) + int(self._farm_daily_budgets.get("CORE_ETH", 0))
        adaptive_trades = int(self._farm_daily_budgets.get("ADAPTIVE", 0))
        venture_trades = int(self._farm_daily_budgets.get("VENTURE", 0))
        hysteresis = float(derived_limits.get("hysteresis", self._farm_hysteresis_delta))
        normalized_reasons = normalize_reason_codes(reasons)
        return {
            "schema_version": "1.0",
            "run_id": self.state.run_id,
            "state_id": state_id,
            "sim_day": sim_day,
            "generation_index": int(self._policy_generation_index),
            "sim_ts_iso": self._ts(),
            "policy": selected_policy.to_dict(),
            "constraints": {
                "budget_sum": round(selected_policy.budget_sum(), 6),
                "budget_sum_max": 1.0,
                "max_delta_per_generation": max_delta,
                "derived_farm_limits": {
                    "core": {
                        "exposure_cap": float(derived_limits.get("core_cap", 1.0)),
                        "trades_per_day": core_trades,
                        "hysteresis_delta": hysteresis,
                    },
                    "adaptive": {
                        "exposure_cap": float(derived_limits.get("adaptive_cap", 1.0)),
                        "trades_per_day": adaptive_trades,
                        "hysteresis_delta": hysteresis,
                    },
                    "venture": {
                        "exposure_cap": float(derived_limits.get("venture_cap", 1.0)),
                        "trades_per_day": venture_trades,
                        "hysteresis_delta": hysteresis,
                    },
                },
            },
            "reasons": normalized_reasons,
            "notes": (notes or "").strip()
            or (
                "Policy set to "
                f"risk_aversion={selected_policy.risk_aversion}, "
                f"venture_cap={selected_policy.venture_cap:.2%}, "
                f"tax_rate={selected_policy.tax_rate:.2%}"
            ),
        }

    def _run_generation_policy_update(self) -> dict[str, Any]:
        previous = self._policy_current
        metrics = self._recent_metrics_for_policy()
        roi_estimates = self._roi_estimates_payload()
        selected, reasons = choose_policy(
            prev_policy=previous,
            recent_metrics=metrics,
            roi_estimates=roi_estimates,
            personality_bias=None,
            config=self._policy_config,
        )
        selected = apply_delta_constraints(previous, selected, self._policy_config)
        self._policy_generation_index += 1
        self.state.policy_generation_index = int(self._policy_generation_index)
        self.state.policy_reasons = list(reasons)
        derived_limits = self._apply_policy_runtime(selected)
        reason_text = policy_reasons_to_english(reasons)
        policy_payload = self._policy_set_payload(
            selected_policy=selected,
            derived_limits=derived_limits,
            reasons=reasons,
            sim_day=self._current_sim_day(),
        )
        self._write_policy_decision_artifact(
            self._current_sim_day(),
            self._policy_generation_index,
            policy_payload,
            source_suffix="policy_engine",
        )
        self._append_event(
            {
                "type": "POLICY_SET",
                "ts": self._ts(),
                "step": self.state.step,
                "payload": {
                    "sim_day": self._current_sim_day(),
                    "generation_index": self._policy_generation_index,
                    "preset_name": self.state.policy_preset_name,
                    "policy": selected.to_dict(),
                    "derived_farm_limits": derived_limits,
                    "reasons": reason_text,
                },
            }
        )
        return policy_payload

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
            "symbol_feed_quality": dict(self.state.symbol_feed_quality),
            "disabled_symbols": list(self.state.disabled_symbols),
        }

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
        if not self.state.symbols_available:
            self.state.symbols_available = list(self._configured_symbols)
        if self._symbol_disabled_reasons:
            self.state.symbols_available = [
                symbol for symbol in self.state.symbols_available if symbol not in self._symbol_disabled_reasons
            ]
            self.state.disabled_symbols = sorted(self._symbol_disabled_reasons.keys())
        self.state.active_symbols = self._active_symbols_for_tick()
        previous_day = self._current_sim_day()
        self.state.step += 1
        self._reset_daily_trade_budgets_if_needed()
        bars = self._generate_bars(self.state.active_symbols)
        self._last_bars = dict(bars)
        self._last_bar = bars.get(self._btc_symbol) or next(iter(bars.values()))
        self.state.last_market_bar_close_ts = self._ts()
        self._last_market_close_epoch = self._parse_iso_ts(self.state.last_market_bar_close_ts)
        self._last_market_close_advanced_wall_ts = self._clock()
        self._ingest_symbol_returns(bars)
        self._apply_drift_gate_overrides()

        if self.state.execution_enabled:
            for decision in self.router.on_bars(self.state, bars):
                if decision.accepted and decision.fill is not None:
                    farm = self.state.get_farm(decision.farm_id) if decision.farm_id else None
                    if farm is not None:
                        self._emit_fill_event(farm, decision.fill, decision.reason)
                elif not decision.accepted:
                    payload: dict[str, Any] = {"reason": decision.reason, "status": "cancelled"}
                    if decision.farm_id:
                        farm = self.state.get_farm(decision.farm_id)
                        payload["farm_id"] = farm.id
                        payload["farm_type"] = farm.farm_type
                    self._append_event(
                        {
                            "type": "FARM_TRADE_CLOSE",
                            "ts": self._ts(),
                            "step": self.state.step,
                            "payload": payload,
                        }
                    )

        self._update_farm_nav_and_exposure(bars)
        self._sync_trade_counters()
        self._check_venture_quarantine()
        self._update_admin_capacity()
        maintenance_drag = max(0.0, 0.1 * (self.state.maintenance_multiplier - 1.0))
        self.state.food_reserve += max(0.0, 1.5 - maintenance_drag)
        self._update_dual_curves_state()
        self._update_go_score()

        moodix = ((self.seed + self.state.step) % 100) / 100.0
        risk_score = self.state.step / max(1, self.config.council_interval_minutes)
        fee_drag = self.state.total_fees_paid / max(self.state.sim_nav, 1.0)
        slippage_drag = self.state.total_slippage_paid / max(self.state.sim_nav, 1.0)
        turnover_per_day = self.state.turnover_notional_total / max(1, self.state.day + 1)
        farm_budgets = {farm.farm_type: int(farm.budget_remaining) for farm in self.state.farms}
        farm_trades_today = {farm.farm_type: int(farm.trades_today) for farm in self.state.farms}
        per_farm_turnover_per_day = {
            farm.farm_type: round(farm.turnover_notional_total / max(1, self.state.day + 1), 6) for farm in self.state.farms
        }

        event = {
            "type": "tick.close",
            "ts": self._ts(),
            "step": self.state.step,
            "payload": {
                "sim_nav": round(self.state.sim_nav, 2),
                "food_reserve": round(self.state.food_reserve, 2),
                "nav_total": round(self.state.nav_total, 2),
                "food_total": round(self.state.food_total, 2),
                "nav_core": round(self.state.nav_core, 2),
                "nav_adaptive": round(self.state.nav_adaptive, 2),
                "nav_venture": round(self.state.nav_venture, 2),
                "food_security_index": round(self.state.food_security_index, 6),
                "go_score_current": round(self.state.go_score_current, 4),
                "go_score_rolling_7d": round(self.state.go_score_rolling_7d, 4),
                "moodix_score": round(moodix, 6),
                "risk_score": round(risk_score, 6),
                "fee_drag": round(fee_drag, 8),
                "slippage_drag": round(slippage_drag, 8),
                "turnover_per_day": round(turnover_per_day, 6),
                "trades_today": self.state.trades_today,
                "farm_budgets_remaining": farm_budgets,
                "farm_trades_today": farm_trades_today,
                "farm_turnover_per_day": per_farm_turnover_per_day,
                "venture_quarantine_active": self.state.venture_quarantine_active,
                "active_symbols": list(self.state.active_symbols),
                "core_allocation_split": dict(self.state.core_allocation_split),
                "drift_state": self.state.drift_state,
                "drift_score": round(self.state.drift_score, 6),
                "drift_reason": self.state.drift_reason,
                "drift_top_contributors": list(self.state.drift_top_contributors),
                "drift_symbol_states": dict(self.state.drift_symbol_states),
                "drift_reference_profile_id": self.state.drift_reference_profile_id,
                "drift_reference_profile_hash": self.state.drift_reference_profile_hash,
                "drift_reference_mode_id": self.state.drift_reference_mode_id,
                "drift_reference_dataset_hash": self.state.drift_reference_dataset_hash,
                "symbol_feed_quality": dict(self.state.symbol_feed_quality),
                "disabled_symbols": list(self.state.disabled_symbols),
                "active_symbol_scores": dict(self.state.active_symbol_scores),
                "era_index": self.state.era_index,
                "era_name": self.state.era_name,
                "policy_preset_name": self.state.policy_preset_name,
                "villages_count": self.state.villages_count,
                "towns_count": self.state.towns_count,
                "cities_count": self.state.cities_count,
                "admin_load": round(self.state.admin_load, 6),
                "maintenance_multiplier": round(self.state.maintenance_multiplier, 6),
                "population_total": int(self.state.population_total),
            },
        }
        self._append_event(event)
        self._append_step_metrics_artifact(fee_drag=fee_drag, slippage_drag=slippage_drag, turnover_per_day=turnover_per_day)
        self._write_run_meta_snapshot()
        if self.state.execution_enabled:
            self._route_farm_intents(bars)
        self._validate_trade_count_invariant()

        if self.state.step % self.config.generation_interval_minutes == 0:
            self.tick_generation()
        current_day = self._current_sim_day()
        if current_day != previous_day and self._last_council_closed_day != previous_day:
            self.tick_council_daily(previous_day)

        self._record_step_advanced(self._clock())
        return event

    def tick_generation(self) -> dict:
        self._update_admin_capacity()
        self._advance_quarantine_generation()
        policy_payload = self._run_generation_policy_update()

        event = {
            "type": "GENERATION_TICK",
            "ts": self._ts(),
            "step": self.state.step,
            "payload": {
                "quant_output": self.state.jobs.quant_output,
                "risk_output": self.state.jobs.risk_output,
                "ops_output": self.state.jobs.ops_output,
                "venture_quarantine_active": self.state.venture_quarantine_active,
                "venture_quarantine_generations_remaining": self.state.venture_quarantine_generations_remaining,
                "policy_generation_index": self._policy_generation_index,
                "policy_risk_aversion": self._policy_current.risk_aversion,
                "policy_venture_cap": self._policy_current.venture_cap,
            },
        }
        self._append_event(event)
        _ = policy_payload
        return event

    def tick_council_daily(self, closed_day: str | None = None) -> list[dict]:
        day = closed_day or self._current_sim_day()
        if self._last_council_closed_day == day:
            return []
        self._record_day_symbol_coverage(day)
        self._maybe_shift_era()

        metrics = self._day_metrics_payload(day)
        self._update_roi_estimates(metrics)
        previous_policy = self._policy_current
        suggestion = suggest_policy_adjustment(
            prev_policy=previous_policy,
            yesterday_metrics=metrics,
            policy_config=self._policy_config,
        )
        reason_codes = list(suggestion.reasons)
        selected_policy = suggestion.suggested_policy if self._council_autopilot else previous_policy
        selected_policy = apply_delta_constraints(previous_policy, selected_policy, self._policy_config)
        applied = bool(self._council_autopilot)
        if applied:
            derived_limits = self._apply_policy_runtime(selected_policy)
            self.state.policy_reasons = list(reason_codes)
        else:
            derived_limits = derived_farm_limits_for_risk(previous_policy.risk_aversion).to_dict()

        reason_text = policy_reasons_to_english(reason_codes)
        council_payload = self._policy_set_payload(
            selected_policy=selected_policy,
            derived_limits=derived_limits,
            reasons=reason_codes,
            sim_day=day,
            notes=suggestion.summary,
        )
        self._write_policy_decision_artifact(
            day,
            self._policy_generation_index,
            council_payload,
            source_suffix="council",
        )

        meeting_event = {
            "type": "COUNCIL_MEETING",
            "ts": self._ts(),
            "step": self.state.step,
            "payload": {
                "day": day,
                "go_score_current": round(float(metrics.get("go_score_current", 0.0)), 4),
                "max_drawdown": round(float(metrics.get("max_drawdown", 0.0)), 8),
                "turnover_trades_per_day": round(float(metrics.get("turnover_trades_per_day", 0.0)), 8),
                "advisory_only": not applied,
                "reasons": reason_codes,
            },
        }
        decision_event = {
            "type": "COUNCIL_DECISION",
            "ts": self._ts(),
            "step": self.state.step,
            "payload": {
                "day": day,
                "summary": suggestion.summary,
                "advisory_only": not applied,
                "applied": applied,
                "reasons": reason_text,
                "policy_generation_index": self._policy_generation_index,
            },
        }
        self._append_event(meeting_event)
        self._append_event(decision_event)

        minutes_md = (
            "# Council Minutes (Policy Advisory)\n\n"
            f"- day: {day}\n"
            f"- advisory_only: {not applied}\n"
            f"- summary: {suggestion.summary}\n"
            f"- reasons: {', '.join(reason_codes)}\n"
        )
        minutes_json = {
            "day": day,
            "summary": suggestion.summary,
            "reasons": reason_codes,
            "advisory_only": not applied,
            "applied": applied,
            "policy_generation_index": self._policy_generation_index,
            "suggested_policy": suggestion.suggested_policy.to_dict(),
            "selected_policy": selected_policy.to_dict(),
            "derived_farm_limits": derived_limits,
        }
        self.state.council_last_summary = suggestion.summary
        self.state.council_last_day = day
        self._write_council_artifacts(day, minutes_md, minutes_json)
        self._write_daily_drift_artifacts(day)
        self._last_council_closed_day = day
        self.state.day += 1
        self.state.population_total += int(os.environ.get("DAILY_POPULATION_GROWTH", "40"))
        self.state.orders_today = 0
        self.state.baseline_nav_today = self.state.sim_nav
        self.state.active_symbols = self._active_symbols_for_tick()
        return [meeting_event, decision_event]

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
