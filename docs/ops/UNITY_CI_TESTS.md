# Unity CI Tests (v2.4)

## Overview
Unity tests run in GitHub Actions using managed GameCI runners.

Workflow:
- `.github/workflows/unity-tests.yml`
- matrix: `EditMode`, `PlayMode`
- project path: `unity_client`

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

## Failure Behavior
- `unity-tests.yml` fails the pipeline on any EditMode/PlayMode test failure.
- Python-side `verify_all` remains local-safe and does not require a Unity installation.
