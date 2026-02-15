from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _now_utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _read_project_version(repo_root: Path) -> str:
    path = repo_root / "unity_client" / "ProjectSettings" / "ProjectVersion.txt"
    if not path.exists():
        return "unknown"
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line.startswith("m_EditorVersion:"):
            return line.split(":", 1)[1].strip()
    return "unknown"


def _sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def _sha256_file(path: Path) -> str:
    return _sha256_bytes(path.read_bytes())


def gather_generated_assets(repo_root: Path) -> list[Path]:
    assets: list[Path] = []
    scene = repo_root / "unity_client" / "Assets" / "Scenes" / "StatusDashboard.unity"
    if scene.exists():
        assets.append(scene)
    prefabs = sorted((repo_root / "unity_client" / "Assets" / "Prefabs" / "StatusPanels").glob("*.prefab"))
    assets.extend([path for path in prefabs if path.exists()])
    marker = repo_root / "unity_client" / "Assets" / "Scripts" / "UI" / "Status" / "StatusPrefabMarker.cs"
    if marker.exists():
        assets.append(marker)
    return sorted(assets, key=lambda p: p.as_posix())


def build_evidence(
    *,
    repo_root: Path,
    builder: str,
    prebuild_status: str,
    unity_project_version: str | None = None,
    utc_ts: str | None = None,
) -> dict[str, Any]:
    assets = gather_generated_assets(repo_root)
    asset_hash_rows: list[dict[str, str]] = []
    concat = []
    for path in assets:
        rel = path.relative_to(repo_root).as_posix()
        digest = _sha256_file(path)
        asset_hash_rows.append({"path": rel, "sha256": digest})
        concat.append(f"{rel}|{digest}")
    evidence_hash = _sha256_bytes("\n".join(concat).encode("utf-8"))
    payload = {
        "utc_ts": utc_ts or _now_utc_iso(),
        "unity_project_version": unity_project_version or _read_project_version(repo_root),
        "builder": builder,
        "prebuild_status": prebuild_status,
        "generated_assets": [row["path"] for row in asset_hash_rows],
        "asset_hashes": asset_hash_rows,
        "evidence_hash": evidence_hash,
    }
    return payload


def write_evidence(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Write deterministic Unity asset build evidence")
    parser.add_argument("--repo-root", default=".")
    parser.add_argument("--output", default="outputs/ops/unity_asset_build_evidence.json")
    parser.add_argument("--builder", default="StatusDashboardBuilder.BuildAll")
    parser.add_argument("--prebuild-status", default="unknown")
    args = parser.parse_args()

    repo_root = Path(args.repo_root).resolve()
    output = Path(args.output)
    if not output.is_absolute():
        output = repo_root / output
    payload = build_evidence(
        repo_root=repo_root,
        builder=str(args.builder),
        prebuild_status=str(args.prebuild_status),
    )
    write_evidence(output, payload)
    print(f"unity_asset_evidence_ok output={output} assets={len(payload['generated_assets'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
