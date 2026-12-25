# 05 · 业务流程与接口时序

> 时序图里的接口路径全部来自 `02_API_INTERFACE_CATALOG.md`（真实注册）。**虚线/灰色标注的步骤表示"尚无接口"**，属于设计，不得按已完成理解。
> 图中示例数据一律是占位（`<campaign_id>`、`RNG-XXXX`），不含真实地址与凭据。

## 1. 登录与身份

```mermaid
sequenceDiagram
  participant U as Browser
  participant API as FastAPI
  participant DB as SQLite
  U->>API: POST /api/v1/auth/login {username,password}
  API->>DB: users 校验 bcrypt
  API-->>U: {access_token, user}
  U->>API: GET /api/v1/auth/me (Bearer)
  API->>DB: 解析 sub → users
  API-->>U: 当前用户（is_superuser / role）
  Note over U,API: 之后每个写请求都会先过 observer_read_only_guard
```

前端：`AuthProvider` 把会话写入 `localStorage.art_auth_session`；`AdminLayout` 依据 `identityOfUser()` 决定默认可见工作区（体验层，不是权限）。

## 2. 项目 → 任务 → 执行 → 证据 → 报告（现有真实主链路）

```mermaid
sequenceDiagram
  participant F as 控制中心页面
  participant API as /api/v1
  participant EX as services/execution_runner
  participant EV as evidence_records
  F->>API: GET /projects
  F->>API: POST /tasks
  F->>API: POST /tasks/{task_id}/approve（需管理员）
  F->>API: POST /tasks/{task_id}/execute
  API->>EX: 按步骤调用能力 / 工具
  EX-->>API: steps 结果 + task_events
  API->>EV: 写证据元数据（SHA-256）
  F->>API: GET /evidence
  F->>API: POST /reports（按任务聚合）
  F->>API: GET /reports
```

要点：

- 审批（`task_approvals`）与执行分离：**没有审批记录的任务不会被执行器接受**。
- 证据只写元数据与哈希，原文件落在受控目录；下载走 `GET /evidence/{ref}/download`。
- 报告按任务聚合真实记录，缺项写"未覆盖"，不补写结论。

## 3. 远程靶场：登记 → 连通检查 → 授权判定

```mermaid
sequenceDiagram
  participant F as 靶场页面
  participant R as /api/v1/range
  participant DB as range_targets/range_checks
  F->>R: POST /targets（登记目标）
  F->>R: POST /targets/{target_ref}/check
  R->>R: DNS → TCP → TLS → HTTP 四阶段
  R->>DB: 写 range_checks，更新 connection_status
  F->>R: GET /checks
  F->>R: POST /authorize（判定授权，只读）
  R-->>F: AUTO_APPROVE / MANUAL_REVIEW / NO_SCOPE + writes_performed=false
  F->>R: GET /overview、GET /observer-summary
```

纪律：

1. **连通 ≠ 授权**，**授权 ≠ 已执行**，三段各自有独立状态。
2. `POST /authorize` 当前不写 `task_approvals`、不写 `audit_log`（响应里显式声明），因此不能当作审批记录。
3. `defense_log_status` 恒为 `NOT_CONNECTED`：蓝方没有采集通道，靶场不能代替蓝方。

## 4. 设备测试中心（同意优先）

```mermaid
sequenceDiagram
  participant A as 管理员
  participant T as 测试人员（operator）
  participant API as /api/v1/redteam
  A->>API: POST /redteam/devices（登记测试设备）
  T->>API: POST /redteam/devices/{ref}/heartbeat
  A->>API: POST /redteam/devices/{ref}/consent（授予照片/联系人/文件样本范围）
  A->>API: POST /redteam/devices/{ref}/tasks（下发合成样本任务）
  T->>API: 拉取任务 → 生成 SAMPLE 条目 → POST 结果
  A->>API: POST /redteam/devices/{ref}/consent/revoke
  API->>API: 写 lab_events、activity-ledger 六态
```

边界（必须写进任何产品说明）：

- Windows 代理 `clients/windows/agent.py` 生成的是**合成照片条目、虚构联系人、假文件条目**，不读取真实相册、通讯录、磁盘。
- 仓库只有 Windows 代理源码，**没有 Android / iOS / Windows 安装包**；`download_center.py` 只是预留了三个平台的目录与文件类型。
- 撤销授权后，已下发的任务不得继续产生新记录。

## 5. 信息获取（12 类）——现状只有"目录 + 结果位"

```mermaid
sequenceDiagram
  participant F as 红方信息页
  participant API as /api/v1/redteam/info
  participant T as info_capability_records
  F->>API: GET /capabilities（12 类 + 77 字段位 + 九态）
  F->>API: GET /capabilities/{category_key}（字段、来源、留存、平台档案）
  F->>API: GET /records?category_key=...
  API->>T: 查询结果位
  API-->>F: 0 条（没有采集器）
  rect rgb(240,240,240)
  Note over F,T: 设计中的写入链路（无接口）<br/>执行任务 → 采集器 → 结果 → 证据 → 报告
  end
```

页面规则：0 条就显示"结果位为空"，不允许用样例数据填充；字段结构示例必须标 `SAMPLE` 且注明"结构示例"。

## 6. 测试载体（界面预览，后端未实现）

```mermaid
sequenceDiagram
  participant U as 管理员
  participant FE as /app-factory 向导
  participant API as 现有接口（只读）
  participant S as carriers/test_sessions（未建）
  U->>FE: 第1步 选项目/目标
  FE->>API: GET /projects、GET /range/targets
  U->>FE: 第2步 选载体类型（HTML/APK/IPA/Windows）
  U->>FE: 第3步 勾选信息类别
  FE->>API: GET /redteam/info/capabilities
  U->>FE: 第4步 能力匹配
  FE->>API: GET /capabilities、GET /attack-tools
  U->>FE: 第5步 生成预览
  FE-->>U: 结构预览（无文件、无链接）
  rect rgb(240,240,240)
  Note over FE,S: 未实现：POST /carriers → 构建 → 发布链接 → 访问 → 授权确认 → 会话回传
  end
```

四组状态必须分开：载体（未生成/预览/待构建/已构建/已失效）、链接（未发布/待访问/已访问/已过期/已撤销）、授权（未确认/已确认/部分授权/被拒绝/已撤销）、测试会话（未开始/进行中/已完成/失败/已终止）。

## 7. 红蓝关联与观察方

```mermaid
sequenceDiagram
  participant O as 观察方页面
  participant R as /api/v1/range
  participant L as /api/v1/redteam
  participant E as /api/v1/evidence
  O->>R: GET /range/observer-summary（后端生成句子）
  O->>R: GET /range/overview
  O->>L: GET /redteam/activity-ledger
  O->>L: GET /redteam/info/capabilities
  O->>E: GET /evidence
  O-->>O: 蓝方数据为空 → 结论"不可判定"
```

判定规则（写进代码与页面文案）：

- 红方有结果 ≠ 蓝方已检测；蓝方无告警 ≠ 红方未执行。
- 只有两侧都有记录时才允许输出"已检测 / 未检测"；否则只能"不可判定"。
- 后端句子由 `/range/observer-summary` 生成，前端不写死数字。

## 8. 接口调用观测

```mermaid
sequenceDiagram
  participant API as FastAPI
  participant DC as developer_center
  participant DB as api_endpoints/api_calls
  API->>DC: 启动时注册当前路由
  DC->>DB: upsert api_endpoints（168）
  API->>DC: 每次请求记录
  DC->>DB: insert api_calls（1459）
  participant U as 开发管理中心页面
  U->>DC: GET /developer-center/endpoints、/calls、/modules、/audit
```

用途：回答"这个接口真的被调用过吗、谁调的、什么时候失败"。**不能用它证明业务能力完成**，它只证明调用发生过。
