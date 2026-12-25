# API 文档目录（docs/api）

本目录回答"接口现在到底是什么状态"。全部以代码与运行结果为准，不以设计稿为准。

| 文档 | 回答的问题 | 维护方式 |
| --- | --- | --- |
| `01_API_ARCHITECTURE.md` | 接口怎么分层、怎么鉴权、怎么观测 | 手写，机制变更时改 |
| `02_API_INTERFACE_CATALOG.md` | 现在到底有哪些接口（168 个操作 / 142 路径） | **脚本生成，禁止手改** |
| `03_PAGE_API_MAPPING.md` | 每个页面调了哪些接口、是否都能对上 | **脚本生成，禁止手改** |
| `04_DATA_MODEL_AND_FIELD_DICTIONARY.md` | 44 张表、核心对象、状态枚举、12 类信息字段 | 手写，迁移时改 |
| `05_BUSINESS_FLOWS_AND_SEQUENCES.md` | 项目/授权/设备/载体/证据/报告的调用顺序 | 手写，流程变更时改 |
| `06_API_IMPLEMENTATION_STATUS_AND_GAPS.md` | 哪些只是预留、哪些有缺陷 | 手写，每批次更新 |
| `07_API_ACCEPTANCE_AND_INTEGRATION.md` | 怎么用命令证明接口真的可用 | 手写，验收口径变更时改 |
| `api_inventory_snapshot.json` | 生成 02/03 时的原始数据快照（路由/表/服务/页面） | 脚本覆盖 |

## 重新生成（改了接口或 service 之后必做）

```powershell
cd D:\D\MyRemote-Admin-1.0-main
$env:PYTHONPATH="."
.\backend\venv\Scripts\python.exe scripts/audit/gen_api_inventory.py       # 采路由/表/服务/页面 → docs/api/api_inventory_snapshot.json
.\backend\venv\Scripts\python.exe scripts/audit/gen_api_docs.py            # 生成 02 / 03 + 快照
.\backend\venv\Scripts\python.exe scripts/audit/gen_database_schema_doc.py # 重生成 docs/architecture/DATABASE_SCHEMA.md（读真实库 PRAGMA）
```

生成脚本的两条硬规则：

1. `02` 只收录**启动时真实注册**的接口（读 `app.openapi()`，不读设计稿）。
2. `03` 只记录**代码里真实存在的调用**（解析 `frontend/src/services/*.ts` 与页面的 import）。

## 当前一致性（2026-12-25 时点）

- 前端调用但后端未注册：**0**
- 有服务调用的页面：43 / 55
- 后端注册但服务层未静态引用：31（设备代理、下载、凭据、CLI 用途，明细见 `06` 第 2 节）

## 与其他文档的关系

- 完成度只看 `docs/status/FEATURE_ACCEPTANCE_MATRIX.md`，本目录不提供完成率。
- 表结构逐列 DDL 在 `docs/architecture/DATABASE_SCHEMA.md`，本文只写对象关系与枚举。
- 前端页面层级与预览边界在 `docs/frontend/FRONTEND_INFORMATION_ARCHITECTURE.md`。
