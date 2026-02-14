from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from engine_py.council.rag_store import RAGStore


@dataclass(frozen=True)
class CouncilDecision:
    risk_bias: float
    venture_bias: float
    confidence: float
    reason: str


@dataclass(frozen=True)
class CouncilLiteDecision:
    day: str
    summary: str
    risk_aversion_step_from: int
    risk_aversion_step_to: int
    venture_weight_from: float
    venture_weight_to: float
    budget_recommendation: dict[str, int]
    advisory_only: bool
    autopilot_applied: bool
    reason: str


class CouncilEngine:
    def __init__(self, inertia_penalty: float = 0.15) -> None:
        self.inertia_penalty = inertia_penalty
        self._last = CouncilDecision(risk_bias=0.5, venture_bias=0.2, confidence=0.5, reason="bootstrap")

    def forecast_regime(self, moodix_score: float) -> str:
        if moodix_score >= 0.66:
            return "favorable"
        if moodix_score >= 0.33:
            return "neutral"
        return "defensive"

    def daily_meeting(
        self,
        step: int,
        moodix_score: float,
        rag_store: RAGStore,
        digest_summary: str = "",
    ) -> tuple[list[dict], str, CouncilDecision]:
        now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        forecast = self.forecast_regime(moodix_score)
        rag_hits = rag_store.query("risk drawdown operations")
        rag_note = ", ".join(hit.doc_id for hit in rag_hits) if rag_hits else "none"

        target_risk = max(0.0, min(1.0, 1.0 - moodix_score))
        target_venture = max(0.0, min(1.0, moodix_score * 0.6))

        risk_bias = self._last.risk_bias + (target_risk - self._last.risk_bias) * (1.0 - self.inertia_penalty)
        venture_bias = self._last.venture_bias + (target_venture - self._last.venture_bias) * (1.0 - self.inertia_penalty)
        confidence = 0.5 + abs(moodix_score - 0.5)

        decision = CouncilDecision(
            risk_bias=round(risk_bias, 6),
            venture_bias=round(venture_bias, 6),
            confidence=round(min(confidence, 0.99), 6),
            reason=f"forecast={forecast}; rag={rag_note}",
        )
        self._last = decision

        minutes = (
            "# Council Minutes\n\n"
            f"- step: {step}\n"
            f"- forecast: {forecast}\n"
            f"- digest: {digest_summary or 'none'}\n"
            f"- rag_refs: {rag_note}\n"
            f"- decision: risk_bias={decision.risk_bias}, venture_bias={decision.venture_bias}, confidence={decision.confidence}\n"
        )

        events = [
            {
                "type": "COUNCIL_MEETING",
                "ts": now,
                "step": step,
                "payload": {
                    "forecast": forecast,
                    "digest_summary": digest_summary,
                    "rag_refs": rag_note,
                },
            },
            {
                "type": "COUNCIL_DECISION",
                "ts": now,
                "step": step,
                "payload": {
                    "risk_bias": decision.risk_bias,
                    "venture_bias": decision.venture_bias,
                    "confidence": decision.confidence,
                    "reason": decision.reason,
                },
            },
        ]
        return events, minutes, decision

    def daily_meeting_lite(
        self,
        *,
        step: int,
        ts: str,
        day: str,
        metrics: dict,
        incidents: dict,
        current_policy: dict,
        autopilot: bool = False,
    ) -> tuple[list[dict], str, dict, CouncilLiteDecision]:
        go_score = float(metrics.get("go_score_current", 0.0))
        mdd = float(metrics.get("max_drawdown", 0.0))
        turnover = float(metrics.get("turnover_trades_per_day", 0.0))
        degraded_count = int(incidents.get("data_degraded_count", 0))
        stale_count = int(incidents.get("data_stale_count", 0))
        quarantine_count = int(incidents.get("venture_quarantined_count", 0))

        risk_from = int(current_policy.get("risk_aversion_step", 5))
        venture_from = float(current_policy.get("venture_weight", 0.05))
        budgets_from = {
            "CORE_BTC": int(current_policy.get("core_budget", 4)),
            "ADAPTIVE": int(current_policy.get("adaptive_budget", 6)),
            "VENTURE": int(current_policy.get("venture_budget", 10)),
        }

        if go_score < 45.0 or mdd > 0.12 or stale_count > 0:
            risk_to = min(10, risk_from + 1)
        elif go_score > 75.0 and stale_count == 0 and degraded_count == 0:
            risk_to = max(1, risk_from - 1)
        else:
            risk_to = risk_from

        venture_to = venture_from
        if quarantine_count > 0 or mdd > 0.10:
            venture_to = max(0.02, min(0.08, venture_from - 0.02))
        elif go_score >= 70.0 and degraded_count == 0:
            venture_to = max(0.02, min(0.08, venture_from))
        else:
            venture_to = max(0.02, min(0.08, venture_from - 0.01))

        tighten = go_score < 60.0 or turnover > 10.0 or degraded_count > 0 or stale_count > 0
        if tighten:
            budget_to = {
                "CORE_BTC": max(1, budgets_from["CORE_BTC"] - 1),
                "ADAPTIVE": max(1, budgets_from["ADAPTIVE"] - 1),
                "VENTURE": max(1, budgets_from["VENTURE"] - 1),
            }
        else:
            budget_to = dict(budgets_from)

        summary = (
            f"Council recommends risk {risk_from}->{risk_to}, venture {venture_from:.2%}->{venture_to:.2%}, "
            f"budgets CORE/ADAPT/VENT {budgets_from['CORE_BTC']}/{budgets_from['ADAPTIVE']}/{budgets_from['VENTURE']} "
            f"-> {budget_to['CORE_BTC']}/{budget_to['ADAPTIVE']}/{budget_to['VENTURE']} due to "
            f"go_score={go_score:.1f}, mdd={mdd:.2%}, turnover={turnover:.2f}, "
            f"incidents(degraded={degraded_count}, stale={stale_count}, quarantined={quarantine_count})."
        )

        decision = CouncilLiteDecision(
            day=day,
            summary=summary,
            risk_aversion_step_from=risk_from,
            risk_aversion_step_to=risk_to,
            venture_weight_from=round(venture_from, 6),
            venture_weight_to=round(venture_to, 6),
            budget_recommendation=budget_to,
            advisory_only=not autopilot,
            autopilot_applied=autopilot,
            reason="daily_offline_lite",
        )

        payload = {
            "day": day,
            "summary": summary,
            "risk_aversion_step_from": risk_from,
            "risk_aversion_step_to": risk_to,
            "venture_weight_from": round(venture_from, 6),
            "venture_weight_to": round(venture_to, 6),
            "budget_recommendation": budget_to,
            "advisory_only": not autopilot,
            "autopilot_applied": autopilot,
            "reason": decision.reason,
        }
        minutes_md = (
            "# Council Minutes (Lite)\n\n"
            f"- day: {day}\n"
            f"- step: {step}\n"
            f"- go_score: {go_score:.4f}\n"
            f"- max_drawdown: {mdd:.6f}\n"
            f"- turnover_trades_per_day: {turnover:.6f}\n"
            f"- incidents: degraded={degraded_count}, stale={stale_count}, venture_quarantined={quarantine_count}\n"
            f"- recommendation: {summary}\n"
            f"- advisory_only: {not autopilot}\n"
        )
        events = [
            {
                "type": "COUNCIL_MEETING",
                "ts": ts,
                "step": step,
                "payload": {
                    "day": day,
                    "go_score_current": round(go_score, 4),
                    "max_drawdown": round(mdd, 8),
                    "turnover_trades_per_day": round(turnover, 8),
                    "incidents": {
                        "data_degraded_count": degraded_count,
                        "data_stale_count": stale_count,
                        "venture_quarantined_count": quarantine_count,
                    },
                },
            },
            {
                "type": "COUNCIL_DECISION",
                "ts": ts,
                "step": step,
                "payload": payload,
            },
        ]
        return events, minutes_md, payload, decision
