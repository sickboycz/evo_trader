#!/usr/bin/env bash
set -euo pipefail

UNITY_EXE="${UNITY_EXECUTABLE:-}"
if [[ -z "${UNITY_EXE}" ]] && command -v Unity >/dev/null 2>&1; then
  UNITY_EXE="$(command -v Unity)"
fi

if [[ -z "${UNITY_EXE}" ]]; then
  echo "unity_build_assets_missing_unity_executable"
  exit 2
fi

mkdir -p outputs/unity
"${UNITY_EXE}" \
  -batchmode \
  -nographics \
  -projectPath "$(pwd)/unity_client" \
  -executeMethod EvoCiv.Editor.StatusDashboardBuilder.BuildAll \
  -logFile "$(pwd)/outputs/unity/build-assets.log" \
  -quit

echo "unity_build_assets_ok"
