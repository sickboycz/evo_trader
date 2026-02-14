from __future__ import annotations

import json
import math
from pathlib import Path


def js_divergence(p: list[float], q: list[float]) -> float:
    if len(p) != len(q) or not p:
        return 0.0

    def _kl(a: list[float], b: list[float]) -> float:
        total = 0.0
        for ai, bi in zip(a, b):
            if ai <= 0 or bi <= 0:
                continue
            total += ai * math.log(ai / bi)
        return total

    m = [(pi + qi) / 2.0 for pi, qi in zip(p, q)]
    return 0.5 * _kl(p, m) + 0.5 * _kl(q, m)


def population_stability_index(expected: list[float], actual: list[float]) -> float:
    if len(expected) != len(actual) or not expected:
        return 0.0
    psi = 0.0
    for e, a in zip(expected, actual):
        if e <= 0 or a <= 0:
            continue
        psi += (a - e) * math.log(a / e)
    return psi


def correlation_drift(baseline: float, current: float) -> float:
    return abs(current - baseline)


def evaluate_go_live_gate(jsd: float, psi: float, corr: float) -> dict:
    reasons: list[str] = []
    state = "green"

    if jsd > 0.08:
        reasons.append("regime_jsd")
        state = "red"
    if psi > 0.2:
        reasons.append("feature_psi")
        state = "red"
    if corr > 0.25:
        reasons.append("correlation_drift")
        state = "red"

    if not reasons and (jsd > 0.04 or psi > 0.1 or corr > 0.15):
        reasons.append("watch")
        state = "yellow"

    return {
        "go_live_state": state,
        "paper_only": state == "red",
        "reasons": reasons,
        "metrics": {
            "js_divergence": round(jsd, 6),
            "psi": round(psi, 6),
            "correlation_drift": round(corr, 6),
        },
    }


def export_drift_report(path: Path, jsd: float, psi: float, corr: float) -> dict:
    report = evaluate_go_live_gate(jsd=jsd, psi=psi, corr=corr)
    path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return report
