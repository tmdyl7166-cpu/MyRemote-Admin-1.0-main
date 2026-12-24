# UDA Manager —— 统一设备授权与远程管理平台

Universal Device Authorization & Remote Management Platform

## 项目概述

UDA Manager 是一个可以独立部署、长期运行、后续持续二次开发的设备授权与远程管理平台。系统面向“自有设备 + 公司管理设备”的混合设备范围，提供：

- **管理员 Web 控制中心**（React + TypeScript + Ant Design）：设备管理、授权管理、在线监控、远程桌面、文件管理、操作审计、应用接入、系统设置。
- **统一设备 Agent**（Windows/.NET、Android/Kotlin、iOS/Swift）：设备端唯一的授权和通信代理，支持后台持续运行和用户同意后的开机启动。
- **开放 SDK 与 API**（Python、TypeScript/JavaScript、C#）：第三方软件通过 SDK 接入本地 Agent，拥有独立身份和权限。
- **服务端**（Go + PostgreSQL + Redis + MinIO + TURN）：Docker Compose 一键部署。

## 仓库结构

```
UDA-Manager/
├── backend/              # Go 后端（身份、设备、授权、网关、会话、屏幕、文件、审计、更新、通知）
├── admin-web/            # React + TypeScript 管理后台
├── agent/                # 统一 Agent（windows/android/ios + shared-protocol）
├── sdk/                  # Python / TypeScript / C# SDK
├── api-spec/             # OpenAPI 3.x 规范
├── deployment/           # Docker Compose、Nginx、PostgreSQL、MinIO、TURN、监控、脚本
├── tests/                # 单元/集成/API/安全/跨平台/E2E 测试
├── docs/                 # 完整中文文档（00-14 编号）
└── .github/workflows/    # CI/CD
```

## 快速开始（Docker Compose）

```bash
cd deployment

# 1. 初始化配置
cp .env.example .env
# 修改 .env 中的所有敏感值（POSTGRES_PASSWORD、UDA_JWT_SECRET、UDA_ADMIN_PASSWORD、UDA_ENROLLMENT_TOKEN 等）

# 2. 启动系统
docker compose up -d

# 3. 查看运行状态
docker compose ps

# 4. 查看服务日志
docker compose logs -f api
```

- 管理后台：http://localhost:3000
- API 服务：http://localhost:8080
- API 文档（OpenAPI）：见 `api-spec/openapi.yaml`

## 开发阶段

| 阶段 | 名称 | 验收目标 |
|------|------|----------|
| 1 | 项目基础工程 | 服务器可完整启动，管理员可登录 |
| 2 | 设备授权中心 | 设备授权真实写入数据库，管理员能查看 |
| 3 | Windows Agent | Windows 安装后可注册，重启后按用户设置恢复运行 |
| 4 | 管理后台 | 所有显示数据来自真实后端接口 |
| 5 | 远程运维 | 在支持的 Windows 环境下完成受控远程运维 |
| 6 | Android Agent | 在真实 Android 设备上安装测试 |
| 7 | iOS Agent | 通过真实 iPhone 和签名构建测试 |
| 8 | SDK、发布和安全测试 | 独立软件能通过 SDK 接入，完整部署和升级流程通过测试 |

## 交付标准

- 不允许提交空实现冒充已完成模块。
- 不允许使用固定模拟数据冒充真实设备数据。
- 不允许将密钥、密码写死在源码中。
- 所有重要接口必须有错误处理。
- 数据库变更必须通过 Migration。
- 核心授权模块必须有自动化测试。
- 设备通信必须支持断线恢复。
- SDK 必须有可运行的示例。
- 所有功能必须有对应的使用文档。
- 第三方依赖必须保留许可证及 NOTICE。
- 发布包必须记录版本、校验和及签名信息。

## 许可证

自研核心代码采用 Apache-2.0；第三方依赖保留各自许可证并列入 NOTICE。

更多文档请参阅 `docs/` 目录。
