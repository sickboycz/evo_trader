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
