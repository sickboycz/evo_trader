from __future__ import annotations

import hashlib
import json
from pathlib import Path


def run_deterministic_replay(seed: int = 7, ticks: int = 32) -> dict:
    """Produce a deterministic placeholder snapshot for smoke testing."""
    nav = 100_000.0
    food_reserve = 5_000.0

    for tick in range(1, ticks + 1):
        nav += ((tick + seed) % 5 - 2) * 11.5
        food_reserve += 2.0

    payload = {
        "seed": seed,
        "ticks": ticks,
        "mode": "replay",
        "sim_nav": round(nav, 2),
        "food_reserve": round(food_reserve, 2),
    }
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()
    payload["checksum"] = digest
    return payload


def write_snapshot(output_path: Path, seed: int = 7, ticks: int = 32) -> Path:
    snapshot = run_deterministic_replay(seed=seed, ticks=ticks)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(snapshot, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return output_path
