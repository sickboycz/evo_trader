from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timezone

logger = logging.getLogger(__name__)

REASON_OK = "OK"
REASON_BUDGET_EXHAUSTED = "BUDGET_EXHAUSTED"
REASON_BELOW_HYSTERESIS = "BELOW_HYSTERESIS"
REASON_CONFIRM_NOT_MET = "CONFIRM_NOT_MET"
REASON_MIN_HOLD_ACTIVE = "MIN_HOLD_ACTIVE"
REASON_COOLDOWN_ACTIVE = "COOLDOWN_ACTIVE"
REASON_DATA_DEGRADED_CLAMP = "DATA_DEGRADED_CLAMP"
REASON_EXEC_FROZEN = "EXEC_FROZEN"


@dataclass(frozen=True)
class FarmGateConfig:
    hysteresis_delta: float
    confirm_steps: int
    cooldown_min: int
    feed_quality_state: str
    execution_frozen: bool
    degraded_exposure_cap: float


def _parse_ts(raw: str | None) -> datetime | None:
    if not isinstance(raw, str) or not raw.strip():
        return None
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00")).astimezone(timezone.utc)
    except ValueError:
        return None


def _minutes_since(last_ts: str | None, now_ts: str) -> float:
    now_dt = _parse_ts(now_ts)
    if now_dt is None:
        return 1e9
    last_dt = _parse_ts(last_ts)
    if last_dt is None:
        return 1e9
    return max(0.0, (now_dt - last_dt).total_seconds() / 60.0)


def apply_trade_gates(
    farm_state,
    target_exposure: float,
    sim_ts: str,
    step_index: int,
    config: FarmGateConfig,
) -> tuple[float, str]:
    if config.execution_frozen:
        farm_state.last_gate_reason = REASON_EXEC_FROZEN
        logger.debug("farm_gate step=%s farm=%s reason=%s", step_index, farm_state.id, REASON_EXEC_FROZEN)
        return farm_state.exposure, REASON_EXEC_FROZEN

    effective_target = target_exposure
    clamped_by_degraded = False
    if str(config.feed_quality_state).upper() == "DEGRADED":
        cap = max(0.0, config.degraded_exposure_cap)
        clamped = max(-cap, min(cap, effective_target))
        if abs(clamped - effective_target) > 1e-12:
            clamped_by_degraded = True
            effective_target = clamped

    if int(farm_state.budget_remaining) <= 0:
        farm_state.last_gate_reason = REASON_BUDGET_EXHAUSTED
        logger.debug("farm_gate step=%s farm=%s reason=%s", step_index, farm_state.id, REASON_BUDGET_EXHAUSTED)
        return farm_state.exposure, REASON_BUDGET_EXHAUSTED

    delta = effective_target - float(farm_state.exposure)
    if abs(delta) < max(0.0, config.hysteresis_delta):
        farm_state.pending_target_exposure = None
        farm_state.confirm_counter = 0
        farm_state.last_gate_reason = REASON_DATA_DEGRADED_CLAMP if clamped_by_degraded else REASON_BELOW_HYSTERESIS
        logger.debug("farm_gate step=%s farm=%s reason=%s", step_index, farm_state.id, farm_state.last_gate_reason)
        return farm_state.exposure, farm_state.last_gate_reason

    pending = farm_state.pending_target_exposure
    if pending is None or abs(pending - effective_target) > 1e-9:
        farm_state.pending_target_exposure = effective_target
        farm_state.confirm_counter = 1
    else:
        farm_state.confirm_counter += 1

    if farm_state.confirm_counter < max(1, config.confirm_steps):
        farm_state.last_gate_reason = REASON_CONFIRM_NOT_MET
        logger.debug(
            "farm_gate step=%s farm=%s reason=%s confirm=%s/%s",
            step_index,
            farm_state.id,
            REASON_CONFIRM_NOT_MET,
            farm_state.confirm_counter,
            max(1, config.confirm_steps),
        )
        return farm_state.exposure, REASON_CONFIRM_NOT_MET

    elapsed_min = _minutes_since(farm_state.last_fill_ts, sim_ts)
    min_hold_min = max(0, int(farm_state.min_hold_min))
    cooldown_min = max(min_hold_min, max(0, int(farm_state.cooldown_min), int(config.cooldown_min)))
    if elapsed_min < min_hold_min:
        reason = REASON_MIN_HOLD_ACTIVE
        farm_state.last_gate_reason = reason
        logger.debug(
            "farm_gate step=%s farm=%s reason=%s elapsed_min=%.3f threshold=%s",
            step_index,
            farm_state.id,
            reason,
            elapsed_min,
            min_hold_min,
        )
        return farm_state.exposure, reason
    if elapsed_min < cooldown_min:
        reason = REASON_COOLDOWN_ACTIVE
        farm_state.last_gate_reason = reason
        logger.debug(
            "farm_gate step=%s farm=%s reason=%s elapsed_min=%.3f threshold=%s",
            step_index,
            farm_state.id,
            reason,
            elapsed_min,
            cooldown_min,
        )
        return farm_state.exposure, reason

    farm_state.pending_target_exposure = None
    farm_state.confirm_counter = 0
    farm_state.last_gate_reason = REASON_OK
    logger.debug("farm_gate step=%s farm=%s reason=%s", step_index, farm_state.id, REASON_OK)
    return effective_target, REASON_OK
