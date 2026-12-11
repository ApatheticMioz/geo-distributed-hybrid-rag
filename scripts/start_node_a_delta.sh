#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
NODE_A_DIR="${REPO_ROOT}/systems/node_a/implementation"
PY="${NODE_A_DIR}/.venv/bin/python"

if [[ ! -x "${PY}" ]]; then
  echo "ERROR: Node A venv python not found at ${PY}" >&2
  exit 1
fi

export NODE_A_MOCK_MODE="${NODE_A_MOCK_MODE:-0}"
export NODE_A_GENERATION_BACKEND="${NODE_A_GENERATION_BACKEND:-external}"
export NODE_A_EXTERNAL_ENDPOINT="${NODE_A_EXTERNAL_ENDPOINT:-http://127.0.0.1:18020/v1}"
export NODE_A_EXTERNAL_MODEL="${NODE_A_EXTERNAL_MODEL:-qwen3.8-27b}"
export NODE_A_GRPC_PORT="${NODE_A_GRPC_PORT:-50052}"
export NODE_A_HTTP_PORT="${NODE_A_HTTP_PORT:-8001}"

echo "Starting Node A SPHP-Delta from ${NODE_A_DIR}"
echo "  MOCK_MODE=${NODE_A_MOCK_MODE} BACKEND=${NODE_A_GENERATION_BACKEND} MODEL=${NODE_A_EXTERNAL_MODEL}"
echo "  ENDPOINT=${NODE_A_EXTERNAL_ENDPOINT} HTTP=:${NODE_A_HTTP_PORT} gRPC=:${NODE_A_GRPC_PORT}"

cd "${NODE_A_DIR}"
exec "${PY}" -m src.main
