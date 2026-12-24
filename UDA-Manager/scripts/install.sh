#!/usr/bin/env bash
# UDA Manager 安装脚本
# 用法: ./scripts/install.sh --check | ./scripts/install.sh --setup

set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_DIR"

# ==========================================
# 参数解析
# ==========================================
CHECK_MODE=false
SETUP_MODE=false

while [[ $# -gt 0 ]]; do
    case "$1" in
        --check)      CHECK_MODE=true ;;
        --setup)      SETUP_MODE=true ;;
        --help|-h) echo "用法: $0 --check | $0 --setup"; exit 0 ;;
        *) echo "未知参数: $1"; exit 1 ;;
    esac
    shift
done

if [[ "$CHECK_MODE" == "true" && "$SETUP_MODE" == "true" ]]; then
    echo "错误: --check 和 --setup 互斥，请选择其一"
    exit 1
fi

# ==========================================
# 检查模式：验证环境和依赖
# ==========================================
if [[ "$CHECK_MODE" == "true" ]]; then
    echo "=== 检查 Docker && Docker Compose ==="
    if ! command -v docker &> /dev/null; then
        echo "❌ Docker 未安装"
        exit 1
    fi
    if ! docker compose version &> /dev/null; then
        echo "❌ Docker Compose v2 插件未安装"
        exit 1
    fi
    echo "✓ Docker 和 Docker Compose 可用"

    echo ""
    echo "=== 检查环境变量 ==="
    if [[ ! -f .env ]]; then
        echo "⚠️  未找到 .env 文件，将使用默认值"
    else
        echo "✓ .env 文件存在"
    fi

    echo ""
    echo "=== 检查 PostgreSQL 数据库 ==="
    if ! docker ps --filter "name=uda-postgres" --format "{{.Names}}" | grep -q uda-postgres; then
        echo "⚠️  PostgreSQL 容器未运行"
    else
        echo "✓ PostgreSQL 容器正在运行"
    fi

    echo ""
    echo "=== 检查 Redis ==="
    if ! docker ps --filter "name=uda-redis" --format "{{.Names}}" | grep -q uda-redis; then
        echo "⚠️  Redis 容器未运行"
    else
        echo "✓ Redis 容器正在运行"
    fi

    echo ""
    echo "=== 检查 MinIO ==="
    if ! docker ps --filter "name=uda-minio" --format "{{.Names}}" | grep -q uda-minio; then
        echo "⚠️  MinIO 容器未运行"
    else
        echo "✓ MinIO 容器正在运行"
    fi

    echo ""
    echo "=== 检查 TURN 服务器 ==="
    if ! docker ps --filter "name=uda-turn" --format "{{.Names}}" | grep -q uda-turn; then
        echo "⚠️  TURN 容器未运行"
    else
        echo "✓ TURN 容器正在运行"
    fi

    echo ""
    echo "=== 所有检查完成 ==="
    exit 0
fi

# ==========================================
# 设置模式：部署系统
# ==========================================
if [[ "$SETUP_MODE" == "true" ]]; then
    echo "=== 第一步：验证 .env 文件 ==="
    if [[ ! -f .env ]]; then
        echo "⚠️  .env 文件不存在，正在从模板复制..."
        if [[ -f .env.example ]]; then
            cp .env.example .env
            echo "✓ 已复制 .env.example 为 .env"
            echo "⚠️  请编辑 .env 文件，替换所有敏感值（数据库密码、JWT密钥、管理员密码等）"
        else
            echo "❌ .env.example 不存在，请手动创建 .env 文件"
            exit 1
        fi
    else
        echo "✓ .env 文件已存在"
    fi

    echo ""
    echo "=== 第二步：启动基础设施服务 ==="
    echo "正在启动 PostgreSQL、Redis、MinIO、TURN..."
    docker compose up -d db redis minio turn

    echo "正在等待服务变为就绪状态..."
    docker compose ps

    echo ""
    echo "=== 第三步：初始化数据库 ==="
    echo "正在运行数据库迁移..."
    docker exec uda-postgres psql -U uda -d uda -f /docker-entrypoint-initdb.d/01-init.sql 2>/dev/null || \
    echo "数据库表可能已存在，继续..."

    echo ""
    echo "=== 第四步：启动 API 服务 ==="
    echo "正在启动 UDA API..."
    docker compose up -d api

    echo "正在等待 API 服务就绪..."
    docker compose ps

    echo ""
    echo "=== 第五步：启动 Web 管理后台 ==="
    docker compose up -d web

    echo ""
    echo "=== 第六步：配置 Nginx 反向代理 ==="
    if [[ -f nginx/nginx.conf ]]; then
        echo "✓ Nginx 配置文件存在"
        echo "正在重新加载 Nginx..."
        docker exec nginx nginx -s reload 2>/dev/null || echo "Nginx 可能未在运行，跳过重载"
    fi

    echo ""
    echo "=== 部署完成 ==="
    echo ""
    echo "访问地址:"
    echo "  • 管理后台: http://localhost:3000"
    echo "  • API 服务: http://localhost:8080 (或通过 Nginx: http://localhost/api/*)"
    echo "  • API 文档: http://localhost:8080/v1/swagger/index.html"
    echo ""
    echo "默认管理员账号:"
    echo "  • 用户名: admin"
    echo "  • 密码: 请在 .env 中设置 UDA_ADMIN_PASSWORD"
    echo ""
    echo "下一步:"
    echo "  1. 访问管理后台完成向导"
    echo "  2. 下载 Windows/Android/iOS Agent"
    echo "  3. 完成设备注册和用户授权"
    exit 0
fi