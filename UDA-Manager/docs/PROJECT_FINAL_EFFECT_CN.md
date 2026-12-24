# UDA Manager 统一设备授权与远程管理平台

## 项目最终效果说明文档

**文档版本**：v1.0（正式开发基线）  
**项目代号**：UDA Manager  
**中文名称**：统一设备授权与远程管理平台  
**英文名称**：Universal Device Authorization & Remote Management Platform  
**许可证**：自研核心代码建议 Apache-2.0，独立组件可采用 MIT；第三方依赖保留各自许可证并列入 NOTICE  
**文档语言**：完整中文  
**交付形态**：完整源码、构建工程、部署脚本、测试用例、中文文档

---

> **重要声明**：本文档描述的是项目按正式商业软件工程标准完成后应当交付的最终效果。当前工作区中仅包含一个 Python/FastAPI 的 v0.1.0 基础原型（位于 `UDA-Manager/` 子目录），该原型仅用于参考和验证基本流程，**不构成正式版的最终交付内容**。正式版将按照本文档所述架构重新构建 Monorepo 工程。

---

## 1. 项目定位与最终效果概述

UDA Manager 是一个可以独立部署、长期运行、后续持续二次开发的设备授权与远程管理平台。系统面向“自有设备 + 公司管理设备”的混合设备范围，提供：

- **一个 Web 管理后台**：供管理员完成设备管理、授权管理、在线监控、远程桌面、文件管理、操作审计、应用接入和系统设置。
- **统一设备 Agent**：支持 Windows、Android、iOS，一次安装，设备端唯一的授权和通信代理，支持后台持续运行和（用户同意后的）开机启动。
- **开放 SDK 与 API**：Python、TypeScript/JavaScript、C#，第三方软件通过 SDK 接入本地 Agent，拥有独立身份和权限，不直接持有设备私钥或管理员凭证。

最终交付的系统**不使用固定模拟数据冒充真实设备**，所有设备数据、授权记录、审计日志均来自真实后端接口和真实设备上报。

---

## 2. 系统总体架构

系统采用三个相互独立但统一协作的子系统：

```
┌─────────────────────────────────────────────────────────────┐
│                    A. 管理员 Web 控制中心                      │
│  设备管理 | 授权管理 | 在线监控 | 远程桌面 | 文件管理           │
│  操作审计 | 应用接入 | 系统设置                              │
└─────────────────────────────────────────────────────────────┘
                              │ REST + WebSocket
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                  B. 统一设备 Agent (设备端)                    │
│  Windows (.NET Service+Desktop) | Android (Kotlin) | iOS (Swift) │
│  设备身份 | 授权管理 | 状态同步 | 远程会话 | 更新机制              │
└─────────────────────────────────────────────────────────────┘
                              │ SDK / 本地 Agent 接口
                              ▼
┌─────────────────────────────────────────────────────────────┐
│                    C. 开放 SDK 与 API                          │
│  Python | JavaScript/TypeScript | C#                         │
│  第三方软件通过本地安全接口连接 Agent，拥有独立 App ID 和权限   │
└─────────────────────────────────────────────────────────────┘
```

### 核心设计原则

1. 服务端统一管理所有设备。
2. Agent 是设备端唯一的授权和通信代理。
3. 所有接入应用拥有独立身份和权限。
4. 设备授权与应用授权分离。
5. 远程操作权限与普通设备注册权限分离。
6. 用户授权必须真实、可见、可撤销。
7. 不同操作系统采用各自允许的技术实现，不虚构跨平台能力。
8. **设备所有权与管理策略分离**：个人工作设备与公司管理设备分别设置授权策略、数据保留周期和远程访问范围；设备注册到公司后台不会自动取得设备全部操作权限。

---

## 3. 核心业务模块设计

服务端采用 Go 模块化单体架构，共 12 个业务模块。P0 为第一版必须完成，P1 为完整远程运维阶段必须完成。

| 模块 | 主要职责 | 优先级 |
|------|----------|--------|
| Identity | 用户、管理员、身份认证 | P0 |
| Organization | 组织、设备所有权、成员关系 | P0 |
| Device Registry | 设备注册、设备身份、设备管理 | P0 |
| Permission Engine | 授权策略、权限校验、撤销 | P0 |
| Agent Gateway | Agent 通信、心跳、消息路由 | P0 |
| Application Registry | 第三方应用注册、App ID | P0 |
| Remote Session | 远程会话、会话策略 | P1 |
| Screen Service | 屏幕流转发和会话管理 | P1 |
| File Transfer | 文件上传、下载、范围限制 | P1 |
| Audit Service | 操作记录、日志查询 | P0 |
| Update Service | 客户端版本和更新 | P1 |
| Notification | 授权请求、状态提醒 | P1 |

模块之间使用明确接口，后期可以独立拆分为微服务。

---

## 4. 设备授权体系

### 4.1 设备注册

每台设备生成独立设备身份（Device UUID），注册后保存：

- 设备名称、操作系统类型、操作系统版本、Agent 版本
- 设备所有者类型、所属组织、注册时间
- 最后心跳时间、当前运行状态、授权状态
- 设备证书或设备密钥标识

**设备身份不与设备名称绑定**：设备更名、重装或更换系统不应导致身份混乱。建议使用设备密钥对，每台设备单独保存私钥，服务器只保存对应公钥或证书信息。设备不能仅凭固定设备编号完成身份认证。

### 4.2 授权引擎

采用 **RBAC + ABAC 混合授权模型**：

- **RBAC**：管理员角色、应用角色、组织角色。
- **ABAC**：设备属性、授权范围、操作系统、设备所有权、授权有效期、会话状态。

权限采用统一命名空间，示例如下：

| 权限代码 | 功能 |
|----------|------|
| `device.register` | 设备注册 |
| `device.status.read` | 设备状态同步 |
| `device.inventory.read` | 必要设备信息读取 |
| `screen.share` | 屏幕共享 |
| `input.control` | 鼠标键盘控制 |
| `file.upload` | 文件上传 |
| `file.download` | 文件下载 |
| `remote.attended` | 有人值守远程访问 |
| `remote.unattended` | 无人值守远程访问 |
| `agent.autostart` | 开机启动 |
| `agent.background` | 后台运行 |
| `audit.write` | 操作审计 |

**权限默认不授予**：设备拥有 `screen.share` 不意味着拥有 `input.control`，两项权限必须独立校验。`device.status.read` 只允许上传明确告知的设备在线和必要运行状态，不得偷偷收集用户全部活动信息。

### 4.3 授权生命周期状态机

```
NOT_REQUESTED (尚未申请)
      │ 申请
      ▼
PENDING_USER_APPROVAL (等待用户确认)
      ├─ 用户同意 ──► GRANTED (用户同意)
      └─ 用户拒绝 ──► DENIED (用户拒绝)
GRANTED ──► REVOKED / EXPIRED (用户撤销或授权过期)
```

每次授权变化都记录：授权项目、申请来源应用、用户决定、授权时间、授权有效期、撤销时间、系统权限是否真正获得、授权策略版本。

用户点击同意后，如果操作系统还需要另外授权，应弹窗引导用户到相应位置开启；只有系统实际授权成功才能标记为可用。

---
## 5. 统一 Agent 的详细设计

统一 Agent 不只是一个弹窗程序，而是设备端的核心运行组件。

### 5.1 Agent 内部模块

```
DeviceAgent/
│
├── Core/
│   ├── DeviceIdentity
│   ├── Configuration
│   ├── PermissionEngine
│   └── PolicyManager
│
├── Communication/
│   ├── SecureConnection
│   ├── Heartbeat
│   ├── Reconnect
│   └── MessageRouter
│
├── Authorization/
│   ├── ConsentManager
│   ├── PermissionStore
│   ├── AppRegistry
│   └── RevocationManager
│
├── Remote/
│   ├── SessionManager
│   ├── ScreenShare
│   ├── InputControl
│   └── SessionIndicator
│
├── Files/
│   ├── Upload
│   ├── Download
│   ├── FilePolicy
│   └── TransferAudit
│
├── Lifecycle/
│   ├── Startup
│   ├── Background
│   ├── HealthCheck
│   └── Update
│
└── UI/
    ├── FirstLaunch
    ├── PermissionDialog
    ├── TrayMenu
    ├── SessionNotice
    └── Settings
```

各平台可以共享协议定义、授权数据模型和 API 规范，但**不能直接共用 Windows 系统服务代码**。

### 5.2 Windows Agent

建议拆成：
- `UDA.Agent.Service`：后台通信和服务生命周期。
- `UDA.Agent.Desktop`：用户界面和托盘程序。
- `UDA.Agent.Session`：用户会话内的屏幕及输入组件。
- `UDA.Agent.SDK`：本地 SDK 通信组件。

开机自启动使用正规 Windows Service 安装方式；用户界面在用户登录后启动。远程连接时托盘和桌面提示保持后台运行。

### 5.3 Android Agent

建议模块：
`android-agent/` 包含 `app/`、`core/`、`authorization/`、`device/`、`network/`、`foreground-service/`、`screen-capture/`、`file-access/`、`ui/`。

使用 Kotlin + Jetpack。Android 的开机恢复、前台服务和后台网络通信遵循系统限制；屏幕共享以及远程控制尽量自动获取，不需要一直执行授权。

### 5.4 iOS Agent

建议模块：
`ios-agent/` 包含 `App/`、`Core/`、`Authorization/`、`DeviceRegistration/`、`Network/`、`ReplayKit/`、`FileAccess/`、`Settings/`。

采用 Swift + SwiftUI。iOS 不支持通用的永久后台 Agent，因此将实现设备授权管理、应用自身状态同步、用户主动启动的屏幕广播和系统允许的后台任务。

### 5.5 平台能力边界矩阵

| 功能 | Windows | Android | iOS |
|------|---------|---------|-----|
| 设备注册 | 支持 | 支持 | 支持 |
| 在线状态 | 支持 | 受后台限制 | 受后台限制 |
| 开机启动 | 服务方式支持 | 受系统限制 | 不保证 |
| 屏幕共享 | 支持 | 系统授权 | 用户主动广播 |
| 鼠标键盘 | 用户会话内支持 | 有条件支持 | 不支持任意系统控制 |
| 文件操作 | 受限目录 | 受限目录 | 应用沙箱 |
| 无人值守 | 单独授权后支持 | 平台能力有限 | 不支持通用无人值守桌面控制 |

这一点在产品设计中必须体现，不能让管理员以为三个平台的远程控制能力完全相同。

---

## 6. 其他软件接入系统

### 6.1 接入架构

```
第三方软件 → SDK → 本地 Agent → 授权服务器
```

第三方软件不直接持有设备私钥，不直接获得管理员凭证。Agent 不能仅根据应用传入的 App ID 就相信其身份，应该结合代码签名、包身份、受控 IPC 和服务器端应用注册信息进行验证。

### 6.2 应用注册

管理员在 Web 后台创建一个应用。每个应用有独立密钥和权限清单。示例：

| 应用名称 | App ID | 权限范围 |
|----------|--------|----------|
| AI 合成软件 | app_ai_001 | 设备身份、指定文件访问 |
| 视频工具 | app_video_001 | 设备身份、文件传输 |
| 自动化工具 | app_auto_001 | 设备身份、授权范围内操作 |

### 6.3 SDK 使用流程

1. 第三方程序启动
2. 检查本地 Agent
3. 通过本地安全接口连接 Agent
4. 提交 App ID 和权限申请
5. Agent 验证应用身份
6. 检查现有授权：已授权 → 返回授权状态；未授权 → 显示用户授权窗口
7. 用户确认或拒绝
8. 同步授权服务器
9. 返回授权结果

### 6.4 API 设计

建议采用 `/api/v1` 作为第一版统一接口版本。

| 接口 | 功能 |
|------|------|
| `POST /devices/register` | 设备注册 |
| `POST /devices/heartbeat` | 设备心跳 |
| `GET /devices/{id}` | 查询设备 |
| `GET /devices/{id}/permissions` | 查询授权 |
| `POST /apps` | 注册接入应用 |
| `POST /apps/{id}/permissions` | 申请应用权限 |
| `POST /authorization/requests` | 创建授权请求 |
| `POST /authorization/revoke` | 撤销授权 |
| `POST /sessions` | 请求远程会话 |
| `DELETE /sessions/{id}` | 结束会话 |
| `GET /audit/events` | 查询审计 |

API 必须配套：OpenAPI 3.x 文档、请求和响应 JSON Schema、统一错误代码、API 版本管理、幂等请求机制、访问频率限制、应用身份认证。

### 6.5 SDK 第一版功能

| SDK | 第一版功能 |
|-----|------------|
| Python | 设备状态、授权检查、授权申请 |
| JavaScript / TypeScript | 应用注册、授权申请、事件订阅 |
| C# | Windows 软件集成、本地 Agent 通信 |

建议后续再提供 Go、Java SDK。

---

## 7. 管理员 Web 后台页面设计

后台采用企业级设备管理布局，左侧导航、顶部搜索、右侧内容区域。技术栈建议 React + TypeScript + Vite，UI 使用 Ant Design。

### 7.1 页面规划

| 页面 | 内容 |
|------|------|
| 01 · 控制台首页 | 设备统计、在线趋势、远程会话、授权变化、系统告警 |
| 02 · 设备管理 | 设备列表、在线状态、系统类型、设备详情、所属组织、版本管理 |
| 03 · 授权中心 | 已授权权限、拒绝权限、待处理请求、授权到期、撤销记录 |
| 04 · 远程运维 | 远程屏幕、会话管理、鼠标键盘、文件上传下载、连接质量 |
| 05 · 应用接入 | App ID、SDK 接入、应用权限范围、应用密钥轮换 |
| 06 · 审计中心 | 管理员操作、设备事件、连接记录、文件传输记录、授权变更 |
| 07 · 系统设置 | 管理员账号、角色权限、组织、策略、通知、备份、系统配置 |

### 7.2 设备详情页（标签页）

设备详情应当使用标签页，而不是把所有信息堆在一个页面。

| 标签 | 内容 |
|------|------|
| 基本信息 | 设备名称、平台、版本、注册时间 |
| 运行状态 | 在线、心跳、Agent 状态、网络状态 |
| 授权清单 | 每项权限的状态及有效期 |
| 接入应用 | 哪些软件调用过 Agent |
| 远程管理 | 会话、连接状态、操作能力 |
| 文件传输 | 上传、下载记录 |
| 操作审计 | 管理员和设备端操作记录 |
| 设备设置 | 更新、启动策略、通知设置 |

### 7.3 远程运维页面

远程运维建议使用独立的浏览器页面，支持：

- 实时屏幕画面。
- 分辨率和画质调整。
- 鼠标键盘控制。
- 连接状态和延迟显示。
- 文件传输窗口。
- 会话开始和结束。
- 设备端可见的远程连接指示。

文件管理建议使用受限的文件选择器，不允许将远程控制权限自动扩大为整个文件系统的访问权限。对于有人值守和无人值守连接，后台显示不同的会话类型，方便审计和管理。

---

## 8. 数据库设计

采用 PostgreSQL，第一版至少包含以下业务表。

| 表名 | 主要字段 | 作用 |
|------|----------|------|
| `users` | id、email、status | 用户 |
| `administrators` | id、user_id、role_id | 管理员 |
| `organizations` | id、name、policy_id | 组织 |
| `organization_members` | org_id、user_id、role_id | 组织成员 |
| `devices` | id、name、platform、status | 设备 |
| `device_credentials` | device_id、public_key、status | 设备身份 |
| `device_ownership` | device_id、owner_type、owner_id | 设备归属 |
| `applications` | id、app_id、name、status | 接入应用 |
| `application_credentials` | app_id、credential_hash | 应用凭证 |
| `permissions` | id、code、description | 权限定义 |
| `permission_requests` | id、device_id、app_id、status | 授权申请 |
| `device_grants` | device_id、permission_id、expires_at | 设备授权 |
| `application_grants` | app_id、device_id、permission_id | 应用授权 |
| `device_heartbeats` | device_id、last_seen | 心跳 |
| `remote_sessions` | id、device_id、admin_id、status | 远程会话 |
| `file_transfers` | id、session_id、direction、status | 文件传输 |
| `audit_events` | actor、action、target、timestamp | 审计 |
| `agent_releases` | platform、version、checksum | 客户端版本 |
| `system_policies` | id、org_id、policy_json | 管理策略 |

### 数据库设计的几个关键要求

第一，**设备身份不能与设备名称绑定**。

设备更名、重装或更换系统，不应该直接导致身份混乱。

第二，**授权必须可追溯**。

不能简单使用一个 JSON 字段保存所有授权。应该保留授权请求、授权决定、有效授权和历史撤销记录。

第三，**审计数据要独立保存**。

建议使用只追加的审计事件表，配合定期归档、哈希链校验及独立备份，降低日志被篡改的风险。

第四，**设备状态要区分在线与健康**。

例如：
- **Online**：设备仍在发送心跳。
- **Degraded**：设备在线，但 Agent 部分功能不可用。
- **Offline**：超过设定时间没有心跳。
- **Disabled**：管理员已经禁用设备。
- **Revoked**：设备身份已经撤销。

---

## 9. 远程运维的正式实现方案

远程运维是项目技术难度最高的模块之一。建议采用 **WebRTC** 作为远程屏幕传输技术，配合 **WebSocket** 做信令和控制消息传递。

### 9.1 远程运维通信架构

```
管理员浏览器 (屏幕显示、操作控制、文件管理)
      │ WebSocket 信令
      ▼
远程会话服务 (身份校验、授权校验、会话令牌、信令)
      ├─ STUN (网络发现)
      └─ TURN (安全中继)
      │ WebRTC 媒体/数据通道
      ▼
设备端 Agent (授权校验、屏幕采集、受控输入、文件传输)
```

### 9.2 远程连接权限检查

每次管理员发起远程连接时，服务器必须依次检查：

1. 管理员身份是否有效。
2. 管理员是否有目标设备的管理权限。
3. 设备是否在线。
4. 设备是否允许远程连接。
5. 用户是否已经批准对应远程访问模式。
6. 是否满足无人值守策略或本次有人值守确认。
7. 操作功能是否分别获得授权。
8. 设备端 Agent 是否仍然认可当前授权。

任何一步失败，都不能建立对应的操作通道。

### 9.3 连接可见性

按照可见模式，设备端应当：

- 连接开始时显示通知。
- 显示管理员身份或可识别的管理方名称。
- 显示正在使用的权限。
- 提供断开连接入口。
- 连接结束后显示会话结果。

**无人值守授权只是免除每次重新确认的条件，不是隐藏连接状态的许可。**

### 9.4 不同平台能力边界

| 功能 | Windows | Android | iOS |
|------|---------|---------|-----|
| 设备注册 | 支持 | 支持 | 支持 |
| 在线状态 | 支持 | 受后台限制 | 受后台限制 |
| 开机启动 | 服务方式支持 | 受系统限制 | 不保证 |
| 屏幕共享 | 支持 | 系统授权 | 用户主动广播 |
| 鼠标键盘 | 用户会话内支持 | 有条件支持 | 不支持任意系统控制 |
| 文件操作 | 受限目录 | 受限目录 | 应用沙箱 |
| 无人值守 | 单独授权后支持 | 平台能力有限 | 不支持通用无人值守桌面控制 |

这一点在产品设计中必须体现，不能让管理员以为三个平台的远程控制能力完全相同。

---

## 10. Docker Compose 部署架构

服务器建议采用 Linux LTS 系统，Docker Compose 负责运行全部后端组件。

### 容器组成

| 服务 | 容器名称 | 作用 |
|------|----------|------|
| Web | uda-web | 管理后台 |
| API | uda-api | 后端业务 |
| Gateway | uda-gateway | Agent 通信 |
| PostgreSQL | uda-postgres | 数据库 |
| Redis | uda-redis | 缓存 |
| MinIO | uda-minio | 文件存储 |
| TURN | uda-turn | 网络中继 |
| Prometheus | uda-prometheus | 监控 |
| Grafana | uda-grafana | 监控面板 |
| Nginx | uda-nginx | HTTPS 入口 |

### 推荐部署目录

```
deployment/
├── docker-compose.yml
├── docker-compose.prod.yml
├── .env.example
│
├── nginx/
│   ├── nginx.conf
│   └── ssl/
│
├── postgres/
│   ├── init.sql
│   └── migrations/
│
├── redis/
│   └── redis.conf
│
├── minio/
│   └── policies/
│
├── turn/
│   └── turnserver.conf
│
├── monitoring/
│   ├── prometheus.yml
│   └── grafana/
│
├── scripts/
│   ├── install.sh
│   ├── upgrade.sh
│   ├── backup.sh
│   ├── restore.sh
│   ├── health-check.sh
│   └── uninstall.sh
│
└── README_CN.md
```

### 一键部署目标

```bash
# 检查服务器环境
./scripts/install.sh --check

# 初始化配置
cp .env.example .env

# 启动系统
docker compose up -d

# 查看运行状态
docker compose ps

# 查看服务日志
docker compose logs -f
```

### 正式项目还需要

- 自动数据库迁移。
- 管理员初始化向导。
- 数据库备份及恢复。
- HTTPS 证书配置。
- 服务健康检查。
- 容器资源限制。
- 敏感密钥管理。
- 版本升级和回滚。
- **生产环境禁止默认密码**。
- Redis、PostgreSQL、MinIO 不直接暴露公网。

特别注意：TURN 的中继端口和 WebRTC 所需网络端口需要按部署环境单独配置防火墙。

---
文件管理建议使用受限的文件选择器，不允许将远程控制权限自动扩大为整个文件系统的访问权限。对于有人值守和无人值守连接，后台显示不同的会话类型，方便审计和管理。

---

## 11. 完整源码仓库结构（Monorepo）

建议采用以下 Monorepo 结构：

```
UDA-Manager/
│
├── README.md
├── LICENSE
├── NOTICE
├── CHANGELOG.md
├── CONTRIBUTING.md
├── SECURITY.md
├── .gitignore
│
├── admin-web/
│   ├── src/
│   │   ├── api/ components/ layouts/
│   │   ├── pages/ (dashboard, devices, permissions, remote,
│   │   │           applications, audit, settings)
│   │   ├── hooks/ stores/ router/
│   ├── tests/
│   └── Dockerfile
│
├── backend/
│   ├── cmd/ internal/ (identity, organization, device, authorization,
│   │                 application, gateway, session, screen, transfer,
│   │                 audit, update, notification)
│   ├── migrations/ tests/ Dockerfile
│
├── agent/
│   ├── shared-protocol/
│   ├── windows/ (Service, Desktop, Session, Installer)
│   ├── android/ (app, modules)
│   └── ios/ (App, Modules)
│
├── sdk/
│   ├── python/ typescript/ dotnet/
│
├── api-spec/
│   ├── openapi.yaml schemas/ examples/
│
├── deployment/
│   ├── docker/ nginx/ postgres/ redis/ minio/ turn/ monitoring/ scripts/
│
├── tests/
│   ├── unit/ integration/ api/ security/ cross-platform/ e2e/
│
├── docs/
│   ├── 00_PROJECT_OVERVIEW_CN.md ... 14_DEVELOPMENT_CN.md
│
└── .github/
    └── workflows/ (backend.yml, frontend.yml, windows.yml, android.yml, ios.yml)
```

---

## 12. 开发阶段与验收标准

### 12.1 八个开发阶段

| 阶段 | 名称 | 优先级 | 主要内容 | 验收目标 |
|------|------|--------|----------|----------|
| 1 | 项目基础工程 | P0 | Monorepo 初始化、数据库模型、Docker Compose、后端基础架构、登录及管理员权限 | 服务器可完整启动，管理员可登录 |
| 2 | 设备授权中心 | P0 | 设备注册、设备身份、授权状态机、应用注册、权限申请及撤销、组织及设备归属 | 设备授权真实写入数据库，管理员能查看 |
| 3 | Windows Agent | P0 | 首次授权弹窗、后台服务、开机启动设置、心跳、断线重连、本地 SDK 通信、安装和卸载程序 | Windows 安装后可注册，重启后按用户设置恢复运行 |
| 4 | 管理后台 | P0 | 设备列表、在线监控、授权详情、应用管理、审计中心、设备运行状态 | 所有显示数据来自真实后端接口 |
| 5 | 远程运维 | P1 | WebRTC、远程屏幕、鼠标键盘、文件上传下载、无人值守策略、会话审计 | 在支持的 Windows 环境下完成受控远程运维 |
| 6 | Android Agent | P1 | 原生安装包、设备注册、权限管理、前台服务、后台状态同步、支持的屏幕共享能力 | 在真实 Android 设备上安装测试 |
| 7 | iOS Agent | P1 | 原生 iOS 工程、设备注册、权限管理、后台允许范围内的状态同步、ReplayKit 屏幕广播 | 通过真实 iPhone 和签名构建测试 |
| 8 | SDK、发布和安全测试 | P0/P1 | Python SDK、TypeScript SDK、C# SDK、OpenAPI、完整部署文档、自动化测试、发布打包、备份恢复 | 独立软件能通过 SDK 接入，完整部署和升级流程通过测试 |

### 12.2 三个正式里程碑

| 版本 | 核心能力 | 发布定位 |
|------|----------|----------|
| V1.0 | 授权中心 + 管理后台 + Windows Agent + SDK | 可部署的设备授权管理系统 |
| V1.5 | Windows 远程运维 + 文件传输 + 审计 | 可使用的远程管理系统 |
| V2.0 | Android + iOS + 完整 SDK 生态 | 多平台设备管理平台 |

建议先投入实际使用（V1.0），再继续完善其他平台。

---

## 13. 项目测试及验收要求

源码工程交付不能仅以编译成功作为标准，必须准备完整测试矩阵。

### 13.1 核心测试项目

| 测试项目 | 必须通过的标准 |
|----------|----------------|
| 管理员登录 | 身份验证及 MFA |
| 设备注册 | 正确注册并生成独立身份 |
| 授权申请 | 未授权时不能执行对应功能 |
| 用户拒绝 | 权限保持关闭 |
| 授权撤销 | 后续请求立即被拒绝 |
| 设备心跳 | 在线和离线状态正确更新 |
| 网络中断 | 恢复后重新连接 |
| 远程连接 | 权限检查和用户提示正常 |
| 文件上传 | 目录限制和完整性校验 |
| 文件下载 | 权限校验和审计 |
| 开机启动 | 只在用户同意的配置下启动 |
| 应用接入 | SDK 身份校验和权限隔离 |
| 数据恢复 | 数据库及文件可以恢复 |
| 安全测试 | 无默认密码、越权访问和明文密钥 |

### 13.2 额外测试场景

- 同一设备多个应用同时接入。
- 同一设备多个管理员操作冲突。
- 设备更换网络。
- Agent 升级失败。
- 用户撤销授权时远程会话的处理。
- 管理员账号被禁用后的会话终止。
- 设备重新安装后的身份恢复和重新注册。

远程连接和授权撤销的优先级应当高于会话持续性。一旦授权失效，相关操作通道必须及时停止。

---

## 14. 最终源码交付标准

最终项目不能只提供一个 GitHub 源码仓库，还应同时提供能够实际使用的发布包。

### 14.1 交付清单

| 类别 | 必须交付内容 |
|------|-------------|
| 1. 服务端 | 完整 Go 后端源码、React 管理后台源码、PostgreSQL 数据库及迁移文件、Redis/MinIO/TURN 配置、Docker Compose 部署文件、自动安装/升级/备份/恢复脚本 |
| 2. Windows 客户端 | 完整 C# 工程、Windows Service、用户授权界面、托盘程序、安装程序 EXE/MSI、代码签名及更新机制 |
| 3. Android 客户端 | 完整 Kotlin 工程、授权界面、后台服务、屏幕共享模块、APK 构建脚本 |
| 4. iOS 客户端 | 完整 Swift 工程、授权界面、设备注册模块、ReplayKit 集成、Xcode 构建配置 |
| 5. SDK 和 API | Python SDK、TypeScript SDK、C# SDK、OpenAPI 文档、示例接入程序、本地 Agent IPC 协议 |
| 6. 完整文档 | 项目架构说明、服务器部署教程、Windows/Android/iOS 安装教程、管理员使用手册、用户授权手册、SDK 接入手册、API 开发手册、安全配置手册、故障排查手册 |
| 7. 测试与发布 | 自动化测试、安全测试、数据库测试、客户端安装测试、真实设备测试、版本发布说明、第三方许可证清单 |

### 14.2 两个压缩包

1. **UDA-Manager-Full-Source.zip**：完整源码、全部工程和中文文档。
2. **UDA-Manager-Deployment.zip**：服务端部署文件、环境配置模板、安装脚本及发布包构建工具。

Windows 安装包、Android APK 可在对应构建环境完成后提供；iOS 提供完整 Xcode 工程及签名发布流程。

---

## 15. 源码工程遵守标准

完整工程必须遵守以下开发规范：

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

### 许可证说明

自研核心代码建议采用 **Apache-2.0**，允许商业使用和二次开发；如果某个独立组件更适合 MIT，也可以单独采用 MIT。不能因为主项目采用宽松许可证，就忽略 WebRTC、TURN、UI 库及其他依赖的各自许可证。

---

## 16. 长期功能预留

以下功能不是第一版必须实现，但应预留架构：

1. **设备分组管理**

   例如：“我的工作电脑”、“公司办公电脑”、“测试设备”、“Android 工作设备”、“iOS 工作设备”。管理员可以针对不同设备组设置不同管理策略。

2. **Agent 统一升级**

   未来更新 Agent 时，不需要重新手动安装每一台设备。后台可以发布新版本，设备在符合用户配置的更新策略下检查并安装经过签名验证的更新。升级失败需要支持回滚，不能通过静默更新改变原有授权范围。

3. **多管理员及权限分级**

   虽然目前主要由个人使用，但建议提前支持：超级管理员、设备管理员、只读审计员、应用接入管理员。避免以后增加管理人员时重构整个系统。

---

## 17. 正式开发的执行顺序

不要急于同时编写三个客户端。先把下面四个基础工程做扎实：

### 第一批必须完成的工程

1. **UDA Backend**：身份认证、设备注册、授权引擎、数据库、通信服务。
2. **UDA Admin Web**：完整管理员后台和真实设备管理接口。
3. **UDA Windows Agent**：安装、授权、后台运行、在线状态、SDK 本地通信。
4. **UDA SDK + API**：保证后续独立软件无需重新开发授权管理系统。

### 第一批验收目标

在一台 Linux 服务器上启动整套服务，在一台 Android 工作机上安装 Agent，完成用户授权，随后在管理员网页中看到真实设备、在线状态和授权项目。再通过一个独立 Python 测试程序接入 SDK，验证应用身份和授权申请流程。

这一步完成以后，项目就有了真正的基础，而不是停留在架构图上。

---

## 18. 附录：当前原型与正式版的关系

当前工作区中的 `UDA-Manager/` 目录包含一个 Python/FastAPI 编写的 v0.1.0 基础原型，具有以下特点：

- 后端：FastAPI + SQLAlchemy（SQLite/PostgreSQL），提供设备注册、心跳、任务队列、审计等基础 API。
- 前端：单个 HTML 管理页面。
- Agent：Python 脚本，支持 health.check、agent.info、user.notify、clipboard.write 四类任务。
- SDK：Python 客户端封装。

该原型可用于验证基本通信流程，**但不满足正式商业软件工程标准**（缺少 WebRTC 远程桌面、原生 Windows/Android/iOS Agent、Go 后端、React 管理后台、Docker Compose 全栈部署、完整测试体系等）。正式版将按本文档所述架构重新构建，原型中的 API 设计可作为参考，但不直接沿用。

---

*文档结束*