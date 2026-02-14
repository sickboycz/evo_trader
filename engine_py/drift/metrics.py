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


def _l2_norm(values: list[float]) -> float:
    return math.sqrt(sum(value * value for value in values))


def _safe_mean(values: list[float]) -> float:
    if not values:
        return 0.0
    return sum(values) / len(values)


def _safe_std(values: list[float]) -> float:
    if len(values) < 2:
        return 0.0
    mean = _safe_mean(values)
    variance = sum((value - mean) ** 2 for value in values) / (len(values) - 1)
    return math.sqrt(max(0.0, variance))


def _regime_distribution(returns: list[float]) -> list[float]:
    if not returns:
        return [1 / 3, 1 / 3, 1 / 3]
    up = sum(1 for ret in returns if ret > 1e-9)
    down = sum(1 for ret in returns if ret < -1e-9)
    flat = max(0, len(returns) - up - down)
    total = float(max(1, len(returns)))
    return [up / total, flat / total, down / total]


def _feature_bins(reference: list[float], current: list[float], bins: int = 5) -> tuple[list[float], list[float]]:
    all_values = list(reference) + list(current)
    if not all_values:
        uniform = [1.0 / bins for _ in range(bins)]
        return uniform, uniform
    lo = min(all_values)
    hi = max(all_values)
    if abs(hi - lo) < 1e-12:
        uniform = [1.0 / bins for _ in range(bins)]
        return uniform, uniform
    width = (hi - lo) / bins
    edges = [lo + i * width for i in range(bins + 1)]
    edges[-1] = hi + 1e-12

    def _counts(values: list[float]) -> list[float]:
        counts = [0.0 for _ in range(bins)]
        for value in values:
            idx = 0
            while idx + 1 < len(edges) and value >= edges[idx + 1]:
                idx += 1
            idx = max(0, min(bins - 1, idx))
            counts[idx] += 1.0
        total = max(1.0, sum(counts))
        return [count / total for count in counts]

    return _counts(reference), _counts(current)


def _correlation(xs: list[float], ys: list[float]) -> float:
    n = min(len(xs), len(ys))
    if n < 2:
        return 0.0
    x = xs[:n]
    y = ys[:n]
    mx = _safe_mean(x)
    my = _safe_mean(y)
    vx = sum((v - mx) ** 2 for v in x)
    vy = sum((v - my) ** 2 for v in y)
    if vx <= 0 or vy <= 0:
        return 0.0
    cov = sum((xv - mx) * (yv - my) for xv, yv in zip(x, y))
    return cov / math.sqrt(vx * vy)


def compute_drift_report(
    reference_returns_by_symbol: dict[str, list[float]],
    current_returns_by_symbol: dict[str, list[float]],
    *,
    green_threshold: float = 0.35,
    red_threshold: float = 0.70,
    min_samples: int = 30,
) -> dict:
    symbols = sorted(set(reference_returns_by_symbol.keys()) | set(current_returns_by_symbol.keys()))
    if not symbols:
        return {
            "drift_state": "GREEN",
            "drift_score": 0.0,
            "reason": "no symbols",
            "metrics": {"js_divergence": 0.0, "psi": 0.0, "correlation_drift": 0.0},
            "symbols": [],
        }

    js_scores: list[float] = []
    psi_scores: list[float] = []
    min_required = max(1, int(min_samples))
    for symbol in symbols:
        ref = list(reference_returns_by_symbol.get(symbol, []))
        cur = list(current_returns_by_symbol.get(symbol, []))
        if len(ref) < min_required or len(cur) < min_required:
            return {
                "drift_state": "GREEN",
                "drift_score": 0.0,
                "reason": "insufficient drift samples",
                "thresholds": {"green_threshold": green_threshold, "red_threshold": red_threshold},
                "metrics": {"js_divergence": 0.0, "psi": 0.0, "correlation_drift": 0.0},
                "symbols": symbols,
            }
        js_scores.append(js_divergence(_regime_distribution(ref), _regime_distribution(cur)))
        ref_bins, cur_bins = _feature_bins(ref, cur, bins=5)
        psi_scores.append(population_stability_index(ref_bins, cur_bins))

    corr_baseline = 0.0
    corr_current = 0.0
    if "BTCUSDT" in reference_returns_by_symbol and "ETHUSDT" in reference_returns_by_symbol:
        corr_baseline = _correlation(reference_returns_by_symbol["BTCUSDT"], reference_returns_by_symbol["ETHUSDT"])
    if "BTCUSDT" in current_returns_by_symbol and "ETHUSDT" in current_returns_by_symbol:
        corr_current = _correlation(current_returns_by_symbol["BTCUSDT"], current_returns_by_symbol["ETHUSDT"])
    corr = correlation_drift(corr_baseline, corr_current)

    jsd = _safe_mean(js_scores)
    psi = _safe_mean(psi_scores)
    drift_score = max(0.0, min(1.0, 0.45 * min(1.0, jsd / 0.08) + 0.35 * min(1.0, psi / 0.20) + 0.20 * min(1.0, corr / 0.25)))

    if drift_score >= red_threshold:
        state = "RED"
        reason = "market regime mismatch too high"
    elif drift_score >= green_threshold:
        state = "YELLOW"
        reason = "market weather changed materially"
    else:
        state = "GREEN"
        reason = "market weather aligned"
    return {
        "drift_state": state,
        "drift_score": round(drift_score, 6),
        "reason": reason,
        "thresholds": {"green_threshold": green_threshold, "red_threshold": red_threshold},
        "metrics": {
            "js_divergence": round(jsd, 6),
            "psi": round(psi, 6),
            "correlation_drift": round(corr, 6),
        },
        "symbols": symbols,
    }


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


def export_drift_reports(path_json: Path, path_md: Path, report: dict) -> None:
    path_json.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    lines = [
        "# Drift Report",
        "",
        f"- Drift state: {report.get('drift_state', 'UNKNOWN')}",
        f"- Drift score: {report.get('drift_score', 0.0)}",
        f"- Reason: {report.get('reason', 'n/a')}",
        f"- Symbols: {', '.join(report.get('symbols', [])) or 'n/a'}",
        "",
        "## Metrics",
        f"- JSD: {report.get('metrics', {}).get('js_divergence', 0.0)}",
        f"- PSI: {report.get('metrics', {}).get('psi', 0.0)}",
        f"- Correlation drift: {report.get('metrics', {}).get('correlation_drift', 0.0)}",
        "",
    ]
    path_md.write_text("\n".join(lines), encoding="utf-8")
