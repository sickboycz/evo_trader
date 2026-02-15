#!/usr/bin/env bash
set -euo pipefail

UNITY_EXE="${UNITY_EXECUTABLE:-}"
if [[ -z "${UNITY_EXE}" ]] && command -v Unity >/dev/null 2>&1; then
  UNITY_EXE="$(command -v Unity)"
fi

if [[ -z "${UNITY_EXE}" ]]; then
  echo "unity_playmode_ci_missing_unity_executable"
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

"${UNITY_EXE}" \
  -batchmode \
  -nographics \
  -projectPath "$(pwd)/unity_client" \
  -runTests \
  -testPlatform PlayMode \
  -testResults "$(pwd)/outputs/unity/playmode-test-results.xml" \
  -logFile "$(pwd)/outputs/unity/playmode-test.log" \
  -quit

echo "unity_playmode_ci_ok"
