#!/usr/bin/env bash
# Codespaces / Dev Container 首次创建后的依赖安装（幂等，可重复执行）
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

echo "[setup] 仓库根：$REPO_ROOT"

# 1. 后端虚拟环境
if [ ! -x backend/venv/bin/python ]; then
  echo "[setup] 创建后端虚拟环境 backend/venv"
  python3 -m venv backend/venv
fi
backend/venv/bin/python -m pip install --quiet --upgrade pip
if [ -f backend/requirements.txt ]; then
  echo "[setup] 安装后端依赖"
  backend/venv/bin/python -m pip install --quiet -r backend/requirements.txt
fi

# 2. 前端依赖（node_modules 不存在或 package-lock 更新后才装）
if [ ! -d frontend/node_modules ]; then
  echo "[setup] 安装前端依赖（npm ci）"
  (cd frontend && npm ci --no-audit --no-fund)
else
  echo "[setup] frontend/node_modules 已存在，跳过 npm ci"
fi

# 3. 数据库迁移（失败不阻断容器创建，启动脚本会再报一次）
if [ -f test_database.db ] || [ "${INIT_DB:-1}" = "1" ]; then
  echo "[setup] 迁移数据库到 head"
  PYTHONPATH="$REPO_ROOT" backend/venv/bin/python -m backend.db.migrate upgrade || \
    echo "[setup] 迁移失败：请检查 backend/.env 的 DATABASE_URL"
fi

echo "[setup] 完成。启动：bash scripts/start_cloud.sh"
