#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(pwd)"
EVIDENCE_PATH="${REPO_ROOT}/outputs/ops/unity_asset_build_evidence.json"
BUILDER_METHOD="EvoCiv.Editor.StatusDashboardBuilder.BuildAll"
PREBUILD_STATUS="unknown"
SKIP_BUILD=0
PYTHON_BIN="${PYTHON_BIN:-}"
if [[ -z "${PYTHON_BIN}" ]]; then
  if [[ -x "${REPO_ROOT}/.venv/bin/python" ]]; then
    PYTHON_BIN="${REPO_ROOT}/.venv/bin/python"
  elif command -v python3 >/dev/null 2>&1; then
    PYTHON_BIN="$(command -v python3)"
  else
    PYTHON_BIN="$(command -v python)"
  fi
fi

for arg in "$@"; do
  case "${arg}" in
    --skip-build)
      SKIP_BUILD=1
      ;;
    *)
      echo "unity_ci_prebuild_unknown_arg=${arg}"
      exit 2
      ;;
  esac
done

echo "PREBUILD_START"
mkdir -p "${REPO_ROOT}/outputs/unity" "${REPO_ROOT}/outputs/ops"

UNITY_EXE="${UNITY_EXECUTABLE:-}"
if [[ -z "${UNITY_EXE}" ]] && command -v Unity >/dev/null 2>&1; then
  UNITY_EXE="$(command -v Unity)"
fi

if [[ "${SKIP_BUILD}" == "1" ]]; then
  PREBUILD_STATUS="skipped_external_builder"
  echo "PREBUILD_DONE status=${PREBUILD_STATUS}"
else
  if [[ -z "${UNITY_EXE}" ]]; then
    PREBUILD_STATUS="missing_unity_executable"
    "${PYTHON_BIN}" scripts/unity_asset_evidence.py \
      --repo-root "${REPO_ROOT}" \
      --output "${EVIDENCE_PATH}" \
      --builder "${BUILDER_METHOD}" \
      --prebuild-status "${PREBUILD_STATUS}"
    echo "EVIDENCE_WRITTEN path=${EVIDENCE_PATH}"
    echo "DIFF_GATE"
    if [[ "${CI:-false}" == "true" || "${CI:-0}" == "1" ]]; then
      echo "unity_ci_prebuild_error missing Unity executable in CI; set UNITY_EXECUTABLE or run with managed Unity builder"
      exit 3
    fi
    echo "unity_ci_prebuild_notice missing Unity executable locally; install Unity and set UNITY_EXECUTABLE"
    exit 0
  fi

  "${UNITY_EXE}" \
    -batchmode \
    -nographics \
    -projectPath "${REPO_ROOT}/unity_client" \
    -executeMethod "${BUILDER_METHOD}" \
    -logFile "${REPO_ROOT}/outputs/unity/build-assets.log" \
    -quit
  PREBUILD_STATUS="built"
  echo "PREBUILD_DONE status=${PREBUILD_STATUS}"
fi

"${PYTHON_BIN}" scripts/unity_asset_evidence.py \
  --repo-root "${REPO_ROOT}" \
  --output "${EVIDENCE_PATH}" \
  --builder "${BUILDER_METHOD}" \
  --prebuild-status "${PREBUILD_STATUS}"

echo "EVIDENCE_WRITTEN path=${EVIDENCE_PATH}"
echo "DIFF_GATE"
