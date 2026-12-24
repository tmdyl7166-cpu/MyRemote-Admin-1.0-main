# Live Development Monitor

本地开发环境的**实时开发监控中心**：用浏览器打开 `http://127.0.0.1:8787`，就能看到开发 AI 在 Windows 上做了什么——改了哪些文件、跑到哪个阶段、测试通过多少、Git 在哪、卡在哪里、距离最终落地声明还差多少。

它不是静态百分比 Dashboard：

- 进度只来自 [`FEATURE_ACCEPTANCE_MATRIX.md`](../docs/status/FEATURE_ACCEPTANCE_MATRIX.md) 的结构化状态，**不按文件数/页面数估算**；
- “AI 正在做什么”只来自 AI 主动上报的任务事件，**不从文件改动猜测**；
- 事件先进 SQLite 再广播，**刷新页面、断 WebSocket、重启服务都不丢历史**。

## 1. 目录结构

```
development-monitor/
├── agent/                      # 本地采集 Agent（跑在开发机上）
│   ├── client.py               # 上报客户端（服务不可用时不阻断开发）
│   ├── file_watcher.py         # watchdog 文件变更监听（含忽略规则与去抖）
│   ├── git_monitor.py          # Git 只读采集（rev-parse / log / status）
│   ├── test_collector.py       # pytest / Vitest / Playwright 输出解析 + 命令执行
│   ├── ai_task_collector.py    # AI 任务事件上报 CLI
│   └── run.py                  # Agent 主进程
├── server/                     # 独立监控后端（不与业务 FastAPI 混在一起）
│   ├── config.py               # 路径 / 端口 / 九大子系统 / 忽略规则
│   ├── db.py                   # SQLite 事件库（WAL，event_id 唯一去重）
│   ├── main.py                 # 应用工厂（Host 白名单、静态托管）
│   ├── api/routes.py           # REST + WebSocket
│   └── services/
│       ├── store.py            # 事件 + 当前状态投影（任务/测试/Git/问题）
│       ├── progress.py         # 验收矩阵解析与完成度计算
│       ├── redaction.py        # 敏感信息过滤（入库前）
│       └── ws.py               # 连接管理与广播
├── frontend/                   # React + Vite + Ant Design 监控页面
├── tests/                      # 45 项 pytest 测试
├── database/monitor.db         # 事件库（运行时生成）
├── reports/                    # 测试原始输出落盘目录
├── run_server.py               # 服务启动入口（默认 127.0.0.1:8787）
└── requirements.txt
```

## 2. 启动

```powershell
# 1) 安装依赖（已建好独立 venv：development-monitor\.venv）
cd development-monitor
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 2) 构建前端（只需在改动前端后执行）
cd frontend
npm install
npm run build
cd ..

# 3) 启动监控服务
.\.venv\Scripts\python.exe run_server.py
# -> http://127.0.0.1:8787
```

```powershell
# 4) 另开一个终端，启动采集 Agent（监听整个仓库 + Git 轮询）
.\.venv\Scripts\python.exe agent\run.py
```

服务只允许 `127.0.0.1 / localhost / ::1`：`run_server.py` 对非回环 host 直接拒绝启动，应用层再用 `TrustedHostMiddleware` 拒绝外来 Host 头。

## 3. 开发 AI 如何上报任务

文件监听只能证明“文件变了”，不能证明“功能做完了”。阶段与任务必须由 AI 主动上报：

```powershell
# 开始任务
.\.venv\Scripts\python.exe agent\ai_task_collector.py start `
  --name "Monitor Phase 1 后端" --phase "Monitor Phase 1" --desc "事件库 + WS + 进度计算"

# 更新进度
.\.venv\Scripts\python.exe agent\ai_task_collector.py update --desc "正在跑 WebSocket 补拉测试"

# 阻塞
.\.venv\Scripts\python.exe agent\ai_task_collector.py block --reason "8787 端口被占用"

# 完成（必须写实际验证结果）
.\.venv\Scripts\python.exe agent\ai_task_collector.py complete --verification "45 项 pytest 通过，页面 E2E 11 项验证通过"
```

任务 ID 会写入 `database/.ai_task_current.json`，因此 `start` 与 `complete` 可以是两次独立的命令调用。

测试结果也可以直接跑：

```powershell
# 真实执行 + 解析 + 上报（报告落盘到 reports/）
.\.venv\Scripts\python.exe -c "from agent.test_collector import run_suite; from agent.client import MonitorClient; from pathlib import Path; print(run_suite('pytest', 'python -m pytest -q', Path('..'), MonitorClient(), report_dir=Path('reports')))"
```

## 4. 接口

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/health` | 服务健康、库路径、WS 在线数、事件计数 |
| GET | `/api/overview` | 页面首屏聚合（进度 / 子系统 / 当前任务 / 测试 / 问题 / Git / 近期事件） |
| GET | `/api/events?after_id=&category=&severity=&limit=` | 历史事件（游标补拉） |
| POST | `/api/events` | 写入单条事件（`event_id` 幂等去重） |
| POST | `/api/events/batch` | 批量写入，返回 accepted / duplicates |
| GET | `/api/timeline` | 开发里程碑事件（file/test/git/task/db/build/api） |
| GET | `/api/ai/status` | 当前任务 + 任务统计 + 近期任务 |
| POST | `/api/ai/task` | AI 任务上报（running / blocked / completed / failed） |
| GET | `/api/tasks` | 任务列表与统计 |
| GET | `/api/tests` | 各套件最新结果 + 汇总 + 历史 |
| POST | `/api/tests/run` | 上报一次测试结果（失败自动开问题、通过自动关闭） |
| GET/POST | `/api/git` | Git 快照读取 / 上报（commit 变化生成提交事件） |
| GET | `/api/progress` | 总体与九大子系统百分比（矩阵实时解析，按 mtime 缓存） |
| GET | `/api/matrix` | 验收矩阵原始行 |
| GET | `/api/gaps` | 差距分析：已验收 / 部分实现 / 尚未实现 / 受阻 |
| GET/POST | `/api/issues` | 问题中心列表 / 手动登记 |
| POST | `/api/issues/{fingerprint}/resolve` | 标记问题修复 |
| WS | `/ws` | 实时推送：`hello`（含 `last_event_id`）、`event`、`ai_task`、`test_run`、`git` |

前端断线重连流程：`onclose` → 指数退避重连 → 收到 `hello.last_event_id` → 若大于本地游标则 `GET /api/events?after_id=` 补拉 → 合并去重。

## 5. 完成度怎么算

规则与矩阵文件头部一致（`server/services/progress.py::feature_score`）：

```
验收=VERIFIED → 1.0
验收=BLOCKED  → 0.0
测试∈{TESTED,VERIFIED} 且 后端∈{IMPLEMENTED,TESTED,VERIFIED} → 0.8
后端=TESTED → 0.8 ；后端=IMPLEMENTED → 0.6
后端/前端=IN_PROGRESS → 0.35
仅前端实现而后端未实现 → 0.15
其余 → 0.0
```

子系统百分比 = 该子系统功能得分平均；总体百分比 = 全部功能得分平均。
矩阵里出现非法状态时不会静默计入，而是在 `warnings` 中列出并在页面顶部提示。

## 6. 测试

```powershell
cd development-monitor
.\.venv\Scripts\python.exe -m pytest -q
```

覆盖：事件写入/去重/游标/跨重启持久化、WebSocket 握手与推送与重连补拉、敏感信息过滤、验收矩阵计分与非法状态、AI 任务生命周期与问题联动、测试结果入库与失败→修复闭环、Git 真实仓库采集与 commit 事件去重、watchdog 忽略规则与真实文件事件、pytest/Vitest/Playwright/JUnit 解析、Host 白名单、前端缺失降级。

## 7. 安全边界

- 只监听本机回环地址，`TrustedHostMiddleware` 拒绝非本机 Host；
- 不采集 `.env`、私钥、`node_modules`、`venv`、`.git` 内部文件；
- 入库前过滤：键名像凭据（password/token/secret/api_key/...）、`Bearer xxx`、`sk-...`、`AKIA...`、URL 内嵌 `user:pass@`、32 位以上十六进制串；
- Git 采集只读，不执行 `add / commit / checkout / reset`；
- 不修改、不重构原有 `backend/` 与 `frontend/`。

## 8. 已知限制

- 仓库当前**没有 `.git/`**，页面 Git 区块会如实显示“未检测到 Git 仓库”，提交事件需要仓库初始化后才有数据；
- 监控服务不做鉴权（仅本机回环）；若要局域网只读访问，必须另行实现认证与访问控制；
- 前端未做移动端专属适配，窄屏可用但不保证最佳排版。
