from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime
from pathlib import Path
from typing import Any


def _canonical_json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def _safe_mean(values: list[float]) -> float:
    if not values:
        return 0.0
    return float(sum(values) / len(values))


def _safe_std(values: list[float]) -> float:
    if len(values) < 2:
        return 0.0
    mean = _safe_mean(values)
    variance = sum((value - mean) ** 2 for value in values) / max(1, len(values) - 1)
    return math.sqrt(max(0.0, variance))


def _regime_distribution(returns: list[float]) -> list[float]:
    if not returns:
        return [1.0 / 3.0, 1.0 / 3.0, 1.0 / 3.0]
    up = sum(1 for value in returns if value > 1e-9)
    down = sum(1 for value in returns if value < -1e-9)
    flat = max(0, len(returns) - up - down)
    total = float(max(1, len(returns)))
    return [up / total, flat / total, down / total]


def _feature_histogram(returns: list[float], bins: int = 12) -> dict[str, Any]:
    # Fixed return range keeps profile comparisons stable across datasets.
    lo = -0.06
    hi = 0.06
    width = (hi - lo) / float(max(1, bins))
    edges = [lo + i * width for i in range(bins + 1)]
    edges[-1] = hi + 1e-12
    counts = [0.0 for _ in range(bins)]
    for value in returns:
        clipped = min(max(float(value), lo), hi)
        idx = 0
        while idx + 1 < len(edges) and clipped >= edges[idx + 1]:
            idx += 1
        idx = max(0, min(bins - 1, idx))
        counts[idx] += 1.0
    total = max(1.0, sum(counts))
    probs = [count / total for count in counts]
    return {
        "edges": [round(edge, 6) for edge in edges],
        "probs": [round(prob, 8) for prob in probs],
    }


def _correlation(xs: list[float], ys: list[float]) -> float:
    n = min(len(xs), len(ys))
    if n < 2:
        return 0.0
    x = xs[:n]
    y = ys[:n]
    mx = _safe_mean(x)
    my = _safe_mean(y)
    vx = sum((value - mx) ** 2 for value in x)
    vy = sum((value - my) ** 2 for value in y)
    if vx <= 0.0 or vy <= 0.0:
        return 0.0
    cov = sum((xv - mx) * (yv - my) for xv, yv in zip(x, y))
    return float(cov / math.sqrt(vx * vy))


def _correlation_matrix(returns_by_symbol: dict[str, list[float]], symbols: list[str]) -> list[list[float]]:
    matrix: list[list[float]] = []
    for left in symbols:
        row: list[float] = []
        for right in symbols:
            if left == right:
                row.append(1.0)
            else:
                row.append(_correlation(returns_by_symbol.get(left, []), returns_by_symbol.get(right, [])))
        matrix.append(row)
    return matrix


def _ewma_volatility(returns: list[float], alpha: float = 0.2) -> float:
    if not returns:
        return 0.0
    ewma = abs(float(returns[0]))
    for value in returns[1:]:
        ewma = (alpha * abs(float(value))) + ((1.0 - alpha) * ewma)
    return ewma


def symbols_signature(symbols: list[str] | tuple[str, ...]) -> str:
    cleaned = sorted({str(symbol).strip().upper() for symbol in symbols if str(symbol).strip()})
    return ",".join(cleaned)


def profile_hash(profile: dict[str, Any]) -> str:
    payload = dict(profile)
    payload.pop("profile_hash", None)
    return hashlib.sha256(_canonical_json(payload).encode("utf-8")).hexdigest()


def build_reference_profile(
    *,
    mode_id: str,
    dataset_hash: str,
    calibration_id: str,
    reference_window: dict[str, str],
    returns_by_symbol: dict[str, list[float]],
) -> dict[str, Any]:
    symbols = sorted({symbol.strip().upper() for symbol in returns_by_symbol.keys() if symbol.strip()})
    normalized_returns: dict[str, list[float]] = {
        symbol: [float(value) for value in returns_by_symbol.get(symbol, [])]
        for symbol in symbols
    }
    regime_baseline = {
        symbol: [round(value, 8) for value in _regime_distribution(normalized_returns.get(symbol, []))]
        for symbol in symbols
    }
    feature_baseline = {
        symbol: _feature_histogram(normalized_returns.get(symbol, []))
        for symbol in symbols
    }
    corr_matrix = _correlation_matrix(normalized_returns, symbols)
    corr_matrix_rounded = [[round(value, 8) for value in row] for row in corr_matrix]
    vol_baseline = {
        symbol: {
            "std": round(_safe_std(normalized_returns.get(symbol, [])), 8),
            "ewma": round(_ewma_volatility(normalized_returns.get(symbol, [])), 8),
        }
        for symbol in symbols
    }

    profile: dict[str, Any] = {
        "schema_version": "1.0.0",
        "type": "drift_reference_profile",
        "mode_id": str(mode_id),
        "dataset_hash": str(dataset_hash),
        "calibration_id": str(calibration_id),
        "created_at_ts": str(reference_window.get("end_iso", "")) or str(reference_window.get("start_iso", "")),
        "symbols_signature": symbols_signature(symbols),
        "symbols": symbols,
        "reference_window": {
            "start_iso": str(reference_window.get("start_iso", "")),
            "end_iso": str(reference_window.get("end_iso", "")),
        },
        "baseline": {
            "regime_distribution": regime_baseline,
            "feature_histograms": feature_baseline,
            "correlation_symbols": symbols,
            "correlation_matrix": corr_matrix_rounded,
            "volatility": vol_baseline,
            "reference_returns_by_symbol": {
                symbol: [round(value, 10) for value in normalized_returns.get(symbol, [])]
                for symbol in symbols
            },
        },
    }
    profile_id_seed = {
        "mode_id": profile["mode_id"],
        "dataset_hash": profile["dataset_hash"],
        "calibration_id": profile["calibration_id"],
        "symbols_signature": profile["symbols_signature"],
        "reference_window": profile["reference_window"],
        "baseline": profile["baseline"],
    }
    profile_id_digest = hashlib.sha256(_canonical_json(profile_id_seed).encode("utf-8")).hexdigest()
    profile["profile_id"] = f"driftref-{profile_id_digest[:12]}"
    profile["profile_hash"] = profile_hash(profile)
    return profile


def render_profile_markdown(profile: dict[str, Any]) -> str:
    symbols = profile.get("symbols", [])
    symbol_text = ", ".join(symbols) if isinstance(symbols, list) and symbols else "n/a"
    mode_id = str(profile.get("mode_id", "unknown"))
    dataset_hash = str(profile.get("dataset_hash", "unknown"))
    calibration_id = str(profile.get("calibration_id", "unknown"))
    ref_window = profile.get("reference_window", {}) if isinstance(profile.get("reference_window"), dict) else {}
    start_iso = str(ref_window.get("start_iso", ""))
    end_iso = str(ref_window.get("end_iso", ""))
    lines = [
        "# Drift Reference Profile",
        "",
        f"- Profile ID: {profile.get('profile_id', 'unknown')}",
        f"- Profile hash: {profile.get('profile_hash', 'unknown')}",
        f"- Mode: {mode_id}",
        f"- Symbols: {symbol_text}",
        f"- Dataset hash: {dataset_hash}",
        f"- Calibration ID: {calibration_id}",
        f"- Reference window: {start_iso} -> {end_iso}",
        "",
        "This profile captures baseline market weather used for deterministic drift comparisons.",
    ]
    return "\n".join(lines) + "\n"


def _load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def load_reference_catalog(index_path: Path) -> dict[str, Any]:
    payload = _load_json(index_path, default={})
    if not isinstance(payload, dict):
        payload = {}
    profiles = payload.get("profiles")
    if not isinstance(profiles, list):
        profiles = []
    return {
        "schema_version": str(payload.get("schema_version", "1.0.0")),
        "type": "drift_reference_profile_catalog",
        "profiles": [entry for entry in profiles if isinstance(entry, dict)],
    }


def upsert_reference_profile(root_dir: Path, profile: dict[str, Any]) -> tuple[Path, Path, Path, dict[str, Any]]:
    mode_id = str(profile.get("mode_id", "unknown"))
    profile_id = str(profile.get("profile_id", "unknown"))
    mode_dir = root_dir / mode_id
    mode_dir.mkdir(parents=True, exist_ok=True)
    profile_json_path = mode_dir / f"{profile_id}.json"
    profile_md_path = mode_dir / f"{profile_id}.md"
    profile_json_path.write_text(json.dumps(profile, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    profile_md_path.write_text(render_profile_markdown(profile), encoding="utf-8")

    index_path = root_dir / "index.json"
    catalog = load_reference_catalog(index_path)
    entries = [entry for entry in catalog["profiles"] if str(entry.get("profile_id")) != profile_id]
    max_order = 0
    for entry in entries:
        try:
            max_order = max(max_order, int(entry.get("catalog_order", 0)))
        except (TypeError, ValueError):
            continue

    next_order = max_order + 1
    existing_order = None
    existing_entries = [entry for entry in catalog["profiles"] if str(entry.get("profile_id")) == profile_id]
    if existing_entries:
        try:
            existing_order = int(existing_entries[0].get("catalog_order", next_order))
        except (TypeError, ValueError):
            existing_order = next_order
    entry = {
        "profile_id": profile_id,
        "profile_hash": str(profile.get("profile_hash", "")),
        "mode_id": mode_id,
        "symbols_signature": str(profile.get("symbols_signature", "")),
        "dataset_hash": str(profile.get("dataset_hash", "")),
        "calibration_id": str(profile.get("calibration_id", "")),
        "reference_window": dict(profile.get("reference_window", {})),
        "file_json": str(profile_json_path.relative_to(root_dir)),
        "file_md": str(profile_md_path.relative_to(root_dir)),
        "catalog_order": existing_order if existing_order is not None else next_order,
        "created_at_ts": str(profile.get("created_at_ts", "")) or datetime.utcnow().isoformat() + "Z",
    }
    entries.append(entry)
    entries.sort(
        key=lambda item: (
            str(item.get("mode_id", "")),
            str(item.get("symbols_signature", "")),
            str(item.get("dataset_hash", "")),
            int(item.get("catalog_order", 0) or 0),
            str(item.get("profile_id", "")),
        )
    )
    catalog["profiles"] = entries
    index_path.write_text(json.dumps(catalog, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return profile_json_path, profile_md_path, index_path, entry


def select_reference_profile_entry(
    entries: list[dict[str, Any]],
    *,
    mode_id: str,
    symbols: list[str] | tuple[str, ...],
    dataset_hash: str,
) -> dict[str, Any] | None:
    if not entries:
        return None
    signature = symbols_signature(symbols)
    mode_matches = [entry for entry in entries if str(entry.get("mode_id", "")) == str(mode_id)]
    if not mode_matches:
        return None
    exact_signature = [entry for entry in mode_matches if str(entry.get("symbols_signature", "")) == signature]
    exact_signature_dataset = [
        entry for entry in exact_signature if str(entry.get("dataset_hash", "")) == str(dataset_hash)
    ]

    # Priority tiers:
    # 1) mode + symbol signature + dataset hash
    # 2) mode + symbol signature (latest)
    # 3) mode only (latest)
    if exact_signature_dataset:
        tier = exact_signature_dataset
    elif exact_signature:
        tier = exact_signature
    else:
        tier = mode_matches

    def _created_rank(entry: dict[str, Any]) -> float:
        raw = str(entry.get("created_at_ts", ""))
        if not raw:
            return 0.0
        try:
            return datetime.fromisoformat(raw.replace("Z", "+00:00")).timestamp()
        except Exception:
            return 0.0

    def _key(entry: dict[str, Any]) -> tuple[float, int, str]:
        order = int(entry.get("catalog_order", 0) or 0)
        # Prefer newest timestamp, then newest catalog order, then deterministic profile id.
        return (-_created_rank(entry), -order, str(entry.get("profile_id", "")))

    return sorted(tier, key=_key)[0]


def load_profile_from_entry(root_dir: Path, entry: dict[str, Any]) -> dict[str, Any] | None:
    rel = entry.get("file_json")
    if not isinstance(rel, str) or not rel:
        return None
    path = root_dir / rel
    payload = _load_json(path, default=None)
    if not isinstance(payload, dict):
        return None
    return payload
