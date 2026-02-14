from __future__ import annotations

import json
import os
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from engine_py.policy.policy_engine import PolicyConfig, PolicyVector, coerce_policy_vector_to_bounds


@dataclass(frozen=True)
class PolicyPreset:
    preset_id: str
    label: str
    description: str
    policy: PolicyVector
    personality_bias: dict[str, float]


def _policy_preset_schema_path() -> Path:
    return Path("protocol/schemas/policy_preset.schema.json")


def _default_preset_dir() -> Path:
    return Path(os.environ.get("POLICY_PRESET_DIR", "engine_py/policy/presets"))


def _load_schema() -> dict[str, Any]:
    schema_path = _policy_preset_schema_path()
    return json.loads(schema_path.read_text(encoding="utf-8"), parse_float=Decimal)


def _validator() -> Draft202012Validator:
    return Draft202012Validator(_load_schema())


def _policy_vector_from_payload(payload: dict[str, Any]) -> PolicyVector:
    return PolicyVector(
        tax_rate=float(payload["tax_rate"]),
        budget_research=float(payload["budget_research"]),
        budget_scouting=float(payload["budget_scouting"]),
        budget_enforcement=float(payload["budget_enforcement"]),
        budget_automation=float(payload["budget_automation"]),
        risk_aversion=int(payload["risk_aversion"]),
        venture_cap=float(payload["venture_cap"]),
        admission_strictness=float(payload["admission_strictness"]),
        split_tolerance=float(payload["split_tolerance"]),
    )


def load_policy_presets(
    preset_dir: Path | None = None,
    *,
    policy_config: PolicyConfig | None = None,
) -> dict[str, PolicyPreset]:
    cfg = policy_config or PolicyConfig()
    root = preset_dir or _default_preset_dir()
    if not root.exists():
        raise FileNotFoundError(f"policy preset dir not found: {root}")
    validator = _validator()
    presets: dict[str, PolicyPreset] = {}
    for path in sorted(root.glob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"), parse_float=Decimal)
        errors = sorted(validator.iter_errors(payload), key=lambda err: list(err.path))
        if errors:
            raise ValueError(f"invalid policy preset {path.name}: {errors[0].message}")
        preset_id = str(payload["preset_id"]).strip().upper()
        if not preset_id:
            raise ValueError(f"invalid policy preset {path.name}: empty preset_id")
        if preset_id in presets:
            raise ValueError(f"duplicate policy preset id: {preset_id}")
        base_policy = _policy_vector_from_payload(dict(payload["policy"]))
        bounded_policy = coerce_policy_vector_to_bounds(base_policy, config=cfg)
        personality = payload.get("personality_bias", {})
        personality_bias = {
            str(k): float(v)
            for k, v in personality.items()
            if isinstance(k, str) and isinstance(v, (int, float))
        }
        presets[preset_id] = PolicyPreset(
            preset_id=preset_id,
            label=str(payload.get("label", preset_id)).strip() or preset_id,
            description=str(payload.get("description", "")).strip(),
            policy=bounded_policy,
            personality_bias=personality_bias,
        )
    return presets


def get_policy_preset(
    preset_id: str,
    preset_dir: Path | None = None,
    *,
    policy_config: PolicyConfig | None = None,
) -> PolicyPreset:
    key = str(preset_id).strip().upper()
    if not key:
        raise ValueError("preset_id must be non-empty")
    presets = load_policy_presets(preset_dir=preset_dir, policy_config=policy_config)
    if key not in presets:
        raise KeyError(f"unknown policy preset: {key}")
    return presets[key]


def list_policy_preset_ids(
    preset_dir: Path | None = None,
    *,
    policy_config: PolicyConfig | None = None,
) -> list[str]:
    presets = load_policy_presets(preset_dir=preset_dir, policy_config=policy_config)
    return sorted(presets.keys())
