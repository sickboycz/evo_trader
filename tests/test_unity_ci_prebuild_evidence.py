from __future__ import annotations

from pathlib import Path

from scripts.unity_asset_evidence import build_evidence, write_evidence


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def test_unity_ci_prebuild_evidence_deterministic(tmp_path: Path) -> None:
    root = tmp_path
    _write(root / "unity_client/ProjectSettings/ProjectVersion.txt", "m_EditorVersion: 2022.3.17f1\n")
    _write(root / "unity_client/Assets/Scenes/StatusDashboard.unity", "scene-v1\n")
    _write(root / "unity_client/Assets/Prefabs/StatusPanels/StatusHud.prefab", "prefab-hud-v1\n")
    _write(root / "unity_client/Assets/Prefabs/StatusPanels/DriftPanel.prefab", "prefab-drift-v1\n")
    _write(root / "unity_client/Assets/Scripts/UI/Status/StatusPrefabMarker.cs", "public sealed class StatusPrefabMarker {}\n")

    evidence_one = build_evidence(
        repo_root=root,
        builder="EvoCiv.Editor.StatusDashboardBuilder.BuildAll",
        prebuild_status="built",
        utc_ts="2026-02-15T00:00:00Z",
    )
    out_path = root / "outputs/ops/unity_asset_build_evidence.json"
    write_evidence(out_path, evidence_one)
    assert out_path.exists()

    generated_assets = list(evidence_one["generated_assets"])
    assert generated_assets == sorted(generated_assets)
    hash_one = str(evidence_one["evidence_hash"])

    _write(root / "unity_client/Assets/Prefabs/StatusPanels/DriftPanel.prefab", "prefab-drift-v2\n")
    evidence_two = build_evidence(
        repo_root=root,
        builder="EvoCiv.Editor.StatusDashboardBuilder.BuildAll",
        prebuild_status="built",
        utc_ts="2026-02-15T00:00:01Z",
    )
    hash_two = str(evidence_two["evidence_hash"])
    assert hash_two != hash_one
