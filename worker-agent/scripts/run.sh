#!/usr/bin/env bash
# Linux / macOS 启动脚本
set -euo pipefail
cd "$(dirname "$0")/.."
CONFIG="${1:-worker.yaml}"
exec "${PYTHON:-python3}" -m worker_agent.main --config "$CONFIG"
