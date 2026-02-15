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


def _correlation_matrix(returns_by_symbol: dict[str, list[float]], symbols: list[str]) -> list[list[float]]:
    matrix: list[list[float]] = []
    for s_left in symbols:
        row: list[float] = []
        for s_right in symbols:
            if s_left == s_right:
                row.append(1.0)
            else:
                row.append(_correlation(returns_by_symbol.get(s_left, []), returns_by_symbol.get(s_right, [])))
        matrix.append(row)
    return matrix


def _frobenius_distance(a: list[list[float]], b: list[list[float]]) -> float:
    if not a or not b:
        return 0.0
    rows = min(len(a), len(b))
    cols = min(len(a[0]), len(b[0])) if rows > 0 else 0
    total = 0.0
    for i in range(rows):
        for j in range(cols):
            diff = float(a[i][j]) - float(b[i][j])
            total += diff * diff
    return math.sqrt(max(0.0, total))


def _state_from_score(score: float, *, green_threshold: float, red_threshold: float) -> str:
    if score >= red_threshold:
        return "RED"
    if score >= green_threshold:
        return "YELLOW"
    return "GREEN"


def compute_drift_report(
    reference_returns_by_symbol: dict[str, list[float]],
    current_returns_by_symbol: dict[str, list[float]],
    *,
    green_threshold: float = 0.35,
    red_threshold: float = 0.70,
    min_samples: int = 30,
    w_jsd: float = 0.35,
    w_psi: float = 0.30,
    w_corr: float = 0.25,
    w_vol_ratio: float = 0.10,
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
    vol_ratio_scores: list[float] = []
    per_symbol: dict[str, dict] = {}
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
        jsd_symbol = js_divergence(_regime_distribution(ref), _regime_distribution(cur))
        ref_bins, cur_bins = _feature_bins(ref, cur, bins=5)
        psi_symbol = population_stability_index(ref_bins, cur_bins)
        ref_std = _safe_std(ref)
        cur_std = _safe_std(cur)
        ratio = cur_std / max(ref_std, 1e-9)
        vol_ratio_penalty = min(1.0, abs(math.log(max(ratio, 1e-9))) / math.log(2.0))
        js_scores.append(jsd_symbol)
        psi_scores.append(psi_symbol)
        vol_ratio_scores.append(vol_ratio_penalty)
        symbol_score = max(
            0.0,
            min(
                1.0,
                w_jsd * min(1.0, jsd_symbol / 0.08)
                + w_psi * min(1.0, psi_symbol / 0.20)
                + w_vol_ratio * vol_ratio_penalty,
            ),
        )
        per_symbol[symbol] = {
            "js_divergence": round(jsd_symbol, 6),
            "psi": round(psi_symbol, 6),
            "vol_ratio_penalty": round(vol_ratio_penalty, 6),
            "drift_score": round(symbol_score, 6),
            "drift_state": _state_from_score(symbol_score, green_threshold=green_threshold, red_threshold=red_threshold),
        }

    corr_baseline_matrix = _correlation_matrix(reference_returns_by_symbol, symbols)
    corr_current_matrix = _correlation_matrix(current_returns_by_symbol, symbols)
    corr = _frobenius_distance(corr_baseline_matrix, corr_current_matrix) / max(1.0, math.sqrt(float(len(symbols) ** 2)))

    jsd = _safe_mean(js_scores)
    psi = _safe_mean(psi_scores)
    vol_ratio_penalty = _safe_mean(vol_ratio_scores)
    drift_score = max(
        0.0,
        min(
            1.0,
            w_jsd * min(1.0, jsd / 0.08)
            + w_psi * min(1.0, psi / 0.20)
            + w_corr * min(1.0, corr / 0.35)
            + w_vol_ratio * vol_ratio_penalty,
        ),
    )

    state = _state_from_score(drift_score, green_threshold=green_threshold, red_threshold=red_threshold)
    top_symbol = max(per_symbol.items(), key=lambda item: (item[1]["drift_score"], item[0]))[0]
    if state == "RED":
        reason = f"market regime mismatch too high ({top_symbol})"
    elif state == "YELLOW":
        reason = f"market weather changed materially ({top_symbol})"
    else:
        reason = "market weather aligned"
    top_contributors = [
        key
        for key, _value in sorted(
            {
                "jsd": min(1.0, jsd / 0.08),
                "psi": min(1.0, psi / 0.20),
                "corr": min(1.0, corr / 0.35),
                "vol_ratio": vol_ratio_penalty,
            }.items(),
            key=lambda item: (-item[1], item[0]),
        )[:3]
    ]
    return {
        "drift_state": state,
        "drift_score": round(drift_score, 6),
        "reason": reason,
        "thresholds": {
            "green_threshold": green_threshold,
            "red_threshold": red_threshold,
            "min_samples": min_required,
            "weights": {
                "jsd": round(w_jsd, 6),
                "psi": round(w_psi, 6),
                "corr": round(w_corr, 6),
                "vol_ratio": round(w_vol_ratio, 6),
            },
        },
        "metrics": {
            "js_divergence": round(jsd, 6),
            "psi": round(psi, 6),
            "correlation_drift": round(corr, 6),
            "vol_ratio_penalty": round(vol_ratio_penalty, 6),
        },
        "symbols": symbols,
        "symbol_metrics": per_symbol,
        "top_contributors": top_contributors,
    }


def compute_drift_report_against_profile(
    reference_profile: dict,
    current_returns_by_symbol: dict[str, list[float]],
    *,
    green_threshold: float = 0.35,
    red_threshold: float = 0.70,
    min_samples: int = 30,
    w_jsd: float = 0.35,
    w_psi: float = 0.30,
    w_corr: float = 0.25,
    w_vol_ratio: float = 0.10,
) -> dict:
    baseline = reference_profile.get("baseline", {}) if isinstance(reference_profile, dict) else {}
    reference_returns = baseline.get("reference_returns_by_symbol", {}) if isinstance(baseline, dict) else {}
    if not isinstance(reference_returns, dict):
        reference_returns = {}
    cleaned_reference = {
        str(symbol): [float(value) for value in values]
        for symbol, values in reference_returns.items()
        if isinstance(symbol, str) and isinstance(values, list)
    }
    report = compute_drift_report(
        cleaned_reference,
        current_returns_by_symbol,
        green_threshold=green_threshold,
        red_threshold=red_threshold,
        min_samples=min_samples,
        w_jsd=w_jsd,
        w_psi=w_psi,
        w_corr=w_corr,
        w_vol_ratio=w_vol_ratio,
    )
    report["reference_profile_id"] = reference_profile.get("profile_id")
    report["reference_profile_hash"] = reference_profile.get("profile_hash")
    report["reference_mode_id"] = reference_profile.get("mode_id")
    report["reference_dataset_hash"] = reference_profile.get("dataset_hash")
    return report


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
        f"- Top contributors: {', '.join(report.get('top_contributors', [])) or 'n/a'}",
        "",
        "## Metrics",
        f"- JSD: {report.get('metrics', {}).get('js_divergence', 0.0)}",
        f"- PSI: {report.get('metrics', {}).get('psi', 0.0)}",
        f"- Correlation drift: {report.get('metrics', {}).get('correlation_drift', 0.0)}",
        f"- Vol ratio penalty: {report.get('metrics', {}).get('vol_ratio_penalty', 0.0)}",
        "",
    ]
    symbol_metrics = report.get("symbol_metrics", {})
    if isinstance(symbol_metrics, dict) and symbol_metrics:
        lines.extend(["## Per Symbol", ""])
        for symbol in sorted(symbol_metrics.keys()):
            metrics = symbol_metrics.get(symbol, {})
            lines.append(
                f"- {symbol}: state={metrics.get('drift_state', 'UNKNOWN')} "
                f"score={metrics.get('drift_score', 0.0)} "
                f"jsd={metrics.get('js_divergence', 0.0)} "
                f"psi={metrics.get('psi', 0.0)} "
                f"vol_ratio={metrics.get('vol_ratio_penalty', 0.0)}"
            )
        lines.append("")
    path_md.write_text("\n".join(lines), encoding="utf-8")
