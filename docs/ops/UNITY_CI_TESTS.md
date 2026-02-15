# Unity CI Tests (v2.4)

## Overview
Unity tests run in GitHub Actions using managed GameCI runners.

Workflow:
- `.github/workflows/unity-tests.yml`
- prebuild job + matrix test job (`EditMode`, `PlayMode`)
- project path: `unity_client`

## Deterministic Prebuild Gate
Before EditMode/PlayMode tests, CI runs deterministic asset rebuild and a git diff gate:
1. `game-ci/unity-builder` executes `EvoCiv.Editor.StatusDashboardBuilder.BuildAll`.
2. `scripts/unity_ci_prebuild.sh --skip-build` writes evidence:
   - `outputs/ops/unity_asset_build_evidence.json`
3. CI runs:
   - `git status --porcelain -- unity_client/`
   - fails if any diff is produced.

Failure message:
- `Unity asset rebuild produced changes; commit generated assets or fix determinism.`

## Required Secrets
Preferred:
- `UNITY_LICENSE`

Fallback:
- `UNITY_SERIAL`
- `UNITY_USERNAME`
- `UNITY_PASSWORD`

GameCI env mapping used in workflow:
- `UNITY_LICENSE`
- `UNITY_SERIAL`
- `UNITY_EMAIL` <= `UNITY_USERNAME`
- `UNITY_PASSWORD`

## What CI Validates
- EditMode:
  - `PrefabReferenceValidationTests`
  - checks marker `StatusPrefabMarker` version `v2.4`
  - checks binder serialized refs are non-null
- PlayMode:
  - `StatusDashboardPlayModeTests`
  - fixture rendering in `StatusDashboard` scene
  - freeze and healthy UI states
  - `NoRawJsonUiAudit`

## Local Commands
Local fast static gate (no Unity required):
- `make unity_playmode_tests`

Local true headless (requires Unity installed and `UNITY_EXECUTABLE`):
- `make unity_tests_headless`

Optional asset regeneration:
- `make unity_build_assets`
- `make unity_ci_prebuild`

## Failure Behavior
- `unity-tests.yml` fails the pipeline on any EditMode/PlayMode test failure.
- `unity-tests.yml` also fails if deterministic prebuild produces a diff in `unity_client/`.
- Python-side `verify_all` remains local-safe and does not require a Unity installation.
