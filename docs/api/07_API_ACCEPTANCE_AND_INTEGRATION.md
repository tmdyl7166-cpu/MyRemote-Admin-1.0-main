# 07 · API 验收与联调规范

> 目标：任何人拿到这个仓库，都能用**可复跑的命令**证明某个接口"能用 / 不能用"，而不是看截图或听结论。
> 本地环境：Windows + PowerShell；解释器 `backend\venv\Scripts\python.exe`（3.12.10）；不要用 Bash 语法。

## 0. 验收前置（每次都要做）

```powershell
cd D:\D\MyRemote-Admin-1.0-main
$env:PYTHONPATH="."
# 1) 数据库版本必须是 head
.\backend\venv\Scripts\python.exe -m backend.db.migrate verify
# 2) 备份（改库前必做）
Copy-Item test_database.db "test_database.db.bak-$(Get-Date -f yyyyMMddHHmmss)"
# 3) 起后端（8011）
$c = Get-NetTCPConnection -LocalPort 8011 -State Listen -ErrorAction SilentlyContinue
if ($c) { Stop-Process -Id $c.OwningProcess -Force; Start-Sleep 2 }
Start-Process -FilePath ".\backend\venv\Scripts\python.exe" -ArgumentList "-m","uvicorn","backend.main:app","--host","127.0.0.1","--port","8011" -RedirectStandardOutput "p_uvicorn.out.log" -RedirectStandardError "p_uvicorn.err.log" -WorkingDirectory "D:\D\MyRemote-Admin-1.0-main" -WindowStyle Hidden
# 4) 确认存活
Invoke-RestMethod http://127.0.0.1:8011/api/v1/health
```

前端：

```powershell
cd D:\D\MyRemote-Admin-1.0-main\frontend
npm run dev   # 5173，代理到 8011
```

## 1. 自动化测试（真实执行，非"应该能过"）

```powershell
# 后端（约 275s，前台会超时 → 后台跑再轮询）
cd D:\D\MyRemote-Admin-1.0-main
Start-Process -FilePath "cmd.exe" -ArgumentList "/c","`$env:PYTHONPATH='.'; .\backend\venv\Scripts\python.exe -m pytest backend\tests -q > p_pytest.log 2>&1" -WindowStyle Hidden

# 前端类型 / 测试 / 构建（串行，pytest 与 vitest 并行会 Failed to start forks worker）
cd frontend
npx tsc --noEmit
npx vitest run            # 约 440s，建议后台
npm run build             # 约 25s
```

| 检查 | 通过标准 | 说明 |
| --- | --- | --- |
| `pytest backend\tests -q` | 全绿，无 xfail 冒充 | **332 passed / 292.99s**（2026-12-25 FRONT-10 批次实测，`p5_pytest.log`） |
| `npx tsc --noEmit` | 退出码 0 | 本轮 exit 0 |
| `npx vitest run` | 全绿 | **12 files / 81 passed / 533.85s**（2026-12-25 实测，`p5_vitest2.log`；含新增 `frontendIa.test.tsx` 13 条） |
| `npm run build` | 产出 `dist/`，无 error | **27.61s**（2026-12-25 实测） |

> 数字会随批次变化；引用时必须写清"哪一批次、什么时点"。禁止用文件数/页面数当完成率。

## 2. 接口验收模板（逐条照抄使用）

每个接口验收必须能回答下面 10 项，缺一项就算未验收：

| # | 项目 | 要求 |
| --- | --- | --- |
| 1 | 接口编号 | 对应 `02` 的 `API-###` |
| 2 | 请求 | 方法 + 路径 + 完整参数（真实值或脱敏值） |
| 3 | 身份 | 用的哪个账号（超管 / operator / observer） |
| 4 | 期望状态码 | 200/201/204/4xx |
| 5 | 期望响应字段 | 关键字段必须出现在响应里 |
| 6 | 副作用 | 写了哪张表、几行，是否写 `audit_log` |
| 7 | 反例 | 未授权/参数非法/对象不存在时的真实返回 |
| 8 | 复跑命令 | 一条可直接粘贴的 PowerShell 命令 |
| 9 | 观测 | `api_calls` 是否新增、`/developer-center/calls` 是否可见 |
| 10 | 结论 | PASS / FAIL / BLOCKED（BLOCKED 必须写原因） |

### 示例：靶场连通检查（真实可复跑）

```powershell
$t = (Invoke-RestMethod http://127.0.0.1:8011/api/v1/range/targets -Headers @{Authorization="Bearer $env:TOKEN"}).items[0]
Invoke-RestMethod -Method Post "http://127.0.0.1:8011/api/v1/range/targets/$($t.target_ref)/check" -Headers @{Authorization="Bearer $env:TOKEN"} -TimeoutSec 60
```

- 期望：`dns.ok/tcp.ok/tls.skipped|ok/http.status_code/duration_ms` 全部有值；不可达时 `error` 写明原因（例如 `TCP 连接失败：connection refused`）。
- 副作用：`range_checks` 新增 1 行，`range_targets.connection_status` 被更新。
- 反例：目标不存在 → 404；未登录 → 401。

### 示例：授权判定（只读，必须验证"没有写库"）

```powershell
Invoke-RestMethod -Method Post "http://127.0.0.1:8011/api/v1/range/authorize" -ContentType 'application/json' -Headers @{Authorization="Bearer $env:TOKEN"} -Body '{"target_ref":"RNG-XXXX","data_categories":["system"]}'
```

- 期望：`policy_decision` ∈ {`AUTO_APPROVE`,`MANUAL_REVIEW`,`NO_SCOPE`}，且 `writes_performed=false`。
- 副作用：`task_approvals` 行数不变、`audit_log` 行数不变（前后各查一次 count 对比）。

## 3. 权限矩阵验收

| 场景 | 账号 | 期望 |
| --- | --- | --- |
| 读列表 | observer | 200 |
| 写任意业务 | observer | 403「观察用户仅有查看权限」 |
| 改自己密码 | observer | 200 |
| 写非授权模块 | operator | 403 |
| 写被授予模块（`/redteam/*`） | operator | 允许 |
| 平台只读维护模式 | 任意管理员 | 写 403，登录/改密/解除限制例外 |

复跑要点：同一请求换三个身份的 token，分别记录状态码；**不能用前端按钮是否可点代替**。

## 4. 数据一致性验收

| 检查 | 方法 | 通过标准 |
| --- | --- | --- |
| 迁移版本 | `python -m backend.db.migrate verify` | = `0023_info_capability` |
| 表数量 | sqlite 只读查询 | 44 张业务表 |
| 接口快照 | `GET /api/v1/developer-center/endpoints` | 与 `GET /openapi.json` 的 paths 数一致（142 路径 / 168 操作） |
| 证据完整性 | `GET /api/v1/evidence/{ref}/verify` | `sha256_match=true` |
| 信息能力字段 | `GET /api/v1/redteam/info/capabilities` | `fields_total` 与各类 `fields` 长度之和一致（当前 77） |
| 红蓝结论 | 观察方 / 对照页 | 蓝方无数据时只允许"不可判定" |

## 5. 前后端联调顺序（按依赖，不跳步）

1. **auth**：登录 → `/auth/me` → 前端 `AuthProvider` 拿到用户。
2. **projects / environments**：项目与环境必须先有，后续所有对象都要挂 `project_id`。
3. **tasks / approvals**：任务必须能被审批，才允许执行。
4. **capabilities / attack-tools**：能力与工具目录先就绪，任务步骤才能引用。
5. **执行与证据**：`execute` → `task_steps` → `evidence_records` → `/evidence` 可查。
6. **reports**：报告只聚合已有记录，最后做。
7. **range**：目标登记 → 检查 → 授权判定（只读）。
8. **redteam devices**：登记 → 心跳 → 授权范围 → 合成样本任务 → 撤销。
9. **info capability**：只能读目录；结果位保持 0 行，直到采集器真正实现。
10. **blue team / carriers / observer 扩展**：等后端对象建好再联调，前端现在只做窗口。

## 6. 交付判定

| 层级 | 判定依据 | 谁判定 |
| --- | --- | --- |
| 代码存在 | 文件与路由在 | AI 可自证 |
| 已配置 | 迁移 head、配置项存在 | AI 可自证 |
| 已实测 | 有可复跑命令 + 真实响应 + 观测记录 | AI 提交证据，人复核 |
| 生产验收 | 真机、真账号、真数据跑通，含失败路径 | **只能由人写** |

AI 只能提交"完成申请"，**不得**在文档里自行写"已验收"。任何"示例数据"必须标 `示例`，不得混入真实业务状态。

## 7. 常见坑（已踩过，写下来省时间）

- `pytest` 与 `vitest` 并行 → `Failed to start forks worker`；必须串行。
- 前台跑全量测试会超过单次命令 300s 上限 → 用 `Start-Process` 后台 + 轮询日志。
- FastAPI 0.168 的 `app.routes` 里是惰性 `_IncludedRouter`，枚举接口必须读 `app.openapi()`。
- Playwright 里拿不到 `process.env` / `node:fs`，token 必须内联字符串（先 `Read p2e_token.txt`）。
- token 默认 1800s 过期；重签：`.\backend\venv\Scripts\python.exe tmp_sign_token.py`。
