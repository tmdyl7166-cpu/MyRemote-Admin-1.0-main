# 架构与部署
服务端为 FastAPI + SQLAlchemy；开发默认 SQLite，Compose 使用 PostgreSQL。Web 管理台调用真实 API。Agent 使用注册令牌注册、设备令牌心跳和任务轮询。Python SDK 封装管理 API。

## 本机
Python 3.11+，安装 `backend/requirements.txt`，设置 `UDA_ADMIN_PASSWORD`、`UDA_JWT_SECRET`、`UDA_ENROLLMENT_TOKEN`，运行 `uvicorn backend.app.main:app --host 127.0.0.1 --port 8080`。

## Docker
复制 `.env.example` 为 `.env`，填写强随机值，再运行 `docker compose up --build -d`。浏览器访问 8080。

## 生产前必做
启用 HTTPS；为每台设备生成独立随机密钥或 mTLS 证书（当前演示令牌不适合生产）；加入 MFA、RBAC、限速、数据库迁移、备份恢复、监控和审计防篡改；不得直接公网暴露数据库。
