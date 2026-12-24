#!/usr/bin/env bash
# 云端 / 容器启动：后端监听 0.0.0.0:<PORT>，前端监听 0.0.0.0:<前端端口>，只暴露一个公网入口
#
# 用法（GitHub Codespaces / Gitpod / 云主机容器内）：
#   bash scripts/start_cloud.sh
#
# 环境变量：
#   PORT          后端端口（默认 8000，云平台注入的 PORT 会被采用）
#   VITE_DEV_PORT 前端端口（默认 5173；与后端端口相同时自动 +1，避免抢占）
#   BACKEND_URL   前端代理目标（默认 http://127.0.0.1:<PORT>）
#   PYTHON        后端解释器（默认 backend/venv/bin/python）
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

BACKEND_PORT="${PORT:-8000}"
FRONTEND_PORT="${VITE_DEV_PORT:-5173}"
if [ "$FRONTEND_PORT" = "$BACKEND_PORT" ]; then
  FRONTEND_PORT=$((FRONTEND_PORT + 1))
fi

PYTHON_BIN="${PYTHON:-backend/venv/bin/python}"
if [ ! -x "$PYTHON_BIN" ]; then
  echo "[start] 未找到解释器 $PYTHON_BIN，改用系统 python3"
  PYTHON_BIN="$(command -v python3)"
fi

LOG_DIR="${TMPDIR:-/tmp}"
mkdir -p "$LOG_DIR"

echo "[start] 后端 0.0.0.0:${BACKEND_PORT}（日志 $LOG_DIR/myremote-backend.log）"
HOST=0.0.0.0 PORT="$BACKEND_PORT" PYTHONPATH="$REPO_ROOT" \
  "$PYTHON_BIN" -m backend.main > "$LOG_DIR/myremote-backend.log" 2>&1 &
BACKEND_PID=$!

cleanup() {
  echo "[start] 停止后端（pid=$BACKEND_PID）"
  kill "$BACKEND_PID" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

# 等后端就绪：真实请求 /api/v1/health，最多 60 秒
for _ in $(seq 1 60); do
  if "$PYTHON_BIN" - "$BACKEND_PORT" <<'PY'
import json, sys, urllib.request
port = sys.argv[1]
try:
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/v1/health", timeout=2) as r:
        print("health", r.status, json.loads(r.read().decode()).get("schema_revision"))
except Exception as exc:  # noqa: BLE001
    print("waiting:", exc)
    raise SystemExit(1)
PY
  then
    break
  fi
  sleep 1
done

echo "[start] 前端 0.0.0.0:${FRONTEND_PORT}（代理 /api → http://127.0.0.1:${BACKEND_PORT}）"
cd frontend
BACKEND_URL="http://127.0.0.1:${BACKEND_PORT}" VITE_DEV_PORT="$FRONTEND_PORT" \
  VITE_PUBLIC_ENTRY="${VITE_PUBLIC_ENTRY:-1}" npm run dev
