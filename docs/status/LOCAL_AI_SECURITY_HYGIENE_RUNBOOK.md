# LOCAL_AI 安全与仓库卫生操作手册（P1 只读方案，待确认后执行）

- 文档编号：`STATUS-LOCAL-AI-RUNBOOK`
- 阶段：`TASK-LOCAL-AI-P1-001`（P1-14 交付）
- 日期：2026-12-26
- 关联：P0 缺口 G-14/G-15/G-18（`LOCAL_AI_P0_GAP_LIST.md`）、`docs/status/evidence/local_ai_p0_repo_hygiene.json`、ADR-008 / ADR-016。
- **边界声明**：本文档只含风险事实、方案与操作手册，**不含任何 Token / 密码 / 私钥 / Session 明文**；P1 期间未读取或输出凭证内容、未执行任何清理/轮换/历史改写/文件删除操作、未改动 `.gitignore` 与业务代码。以下所有“执行步骤”均为**待用户确认后的独立任务**。
- **子项目边界**：`development-monitor` 是开发期辅助工具（非产品后端、非正式 AI 运行监控系统），不合并其 SQLite 数据、不让其重复实现任务队列/模型注册中心；Git 索引清理手册中的相关路径仅处理其被误跟踪的依赖与构建产物，不删除本地目录。

---

## 1. 风险报告（P0 事实 + 本次只读复核）

| 编号 | 风险 | 证据（不含明文） | 等级 | 影响 | 处置建议（待确认） |
|---|---|---|---|---|---|
| R-01 | Git 跟踪疑似有效 JWT/Session 文件 | `git ls-files` 跟踪 4 个文件：`p1c_session.json`（JSON 含 `token`/`user`/`role` 等键，407 字节）、`p1c_token.txt`、`p2c_token.txt`、`p2d_token.txt`（三个均呈 3 段 JWT 形态、约 188 字符；P0 证据仅检查形态与文件名，未复制内容） | 高 | 若令牌仍有效可被重放；历史提交中永久存在 | 轮换 `SECRET_KEY` 与相关账号密码/令牌 → 确认文件失效后从 Git 索引移除并清理历史（需用户确认） |
| R-02 | Git 跟踪开发监控依赖与构建产物 | P0 证据：`development-monitor/frontend/node_modules` 19,759 个文件；`build_dist` 149 个路径（含根 `development-monitor/frontend/dist` 3 个文件 + `node_modules/*/dist/` 下路径；当前 `git ls-files` 复核 `node_modules=19759`、`development-monitor/frontend/dist=3`、`tsconfig.tsbuildinfo=1`）；`.gitignore` 只忽略 `frontend/node_modules/`、`frontend/dist/`，**未覆盖 `development-monitor/`** | 高（工程卫生） | 仓库体积/克隆/审计噪声大，大二进制（如 esbuild 可执行文件）进入历史 | 先更新 `.gitignore` 规则（见 §3），经确认后 `git rm --cached` 清理索引（不删本地文件）；历史清理另评估 |
| R-03 | `SECRET_KEY` 使用开发占位默认值 | `backend/core/config.py:85` 默认 `change-this-to-a-secure-random-key-in-production`（此处仅写占位事实，不是生产密钥）；`WEAK_SECRET_KEYS` 与 `is_weak_secret_key()` 已能识别弱密钥；`ENVIRONMENT` 默认 `development` | 高 | 若生产/对外暴露沿用默认密钥，JWT/签名保护可被伪造；本地旧令牌风险放大 | 按 §4 轮换为随机强密钥并仅放 `backend/.env`（不入 Git）；部署前校验 `is_weak_secret_key()` 为假；正式运行禁止占位密钥（ADR-008） |
| R-04 | 冒烟脚本存在硬编码凭据赋值 | `backend/scripts/smoke_live_api.py:34` 存在可疑凭据赋值（P0 扫到 1 处非测试路径，medium；P1 只查了行号与变量名并脱敏，未输出/未改明文） | 中 | 若脚本被共享/提交，其中凭据可能泄漏或误用于真实环境 | 用户确认后改为环境变量/交互读取（不写默认口令）；如该凭据曾有效则一并轮换；不把脚本纳入产品运行时 |
| R-05 | 根目录遗留文件与运行产物 | Git 跟踪根遗留 9 个：`image.png`、`full_rename.py`、`rename_project.py`、`项目最终效果全说明.md`、`红方实时内容呈现系统md`、4 个 token/session 文件；磁盘未跟踪：`test_database.db` 3.98 MB + 27 个备份 58 MB、36 个根日志、`backend/venv`、`frontend/node_modules`、`development-monitor/.venv`、`var/`、`evidence/`、pytest cache 等（P0 数据） | 中 | 污染仓库入口，增加误提交/误删/磁盘占用风险 | 有价值的历史文档经确认后归档到 `docs/_archive/`（不直接删除）；运行产物保持忽略并定期清理，清理前确认非当前验收证据；P1 不删 |
| R-06 | 证据目录放行规则需谨慎使用 | `.gitignore` 含 `!docs/status/evidence/`、`!docs/status/evidence/**`，P0/P1 审计 JSON 入库；仓库同时忽略 `evidence/`、`backend/evidence/`、`var/`、`*.db`、`*.log`、`.env` 等 | 中 | 若将来把真实运行证据/带敏感信息的导出放进 `docs/status/evidence/`，可能被提交；`docs/status/evidence/` 目前仅应放脱敏审计 JSON | 维持放行但约定只放脱敏机器证据；密钥/Token/原始敏感响应禁止进入该目录；P2 可加 pre-commit 扫描（规划） |
| R-07 | 本地配置缺失（无 `backend/.env` / 根 `.env`） | 当前 `backend_env_exists=false`、`root_env_exists=false`（P0）；开发依赖默认配置运行 | 中 | 默认值直接进入本地运行，存在 R-03 风险 | 按 §5 规划本地配置迁移：复制 `.env.example` 生成 `backend/.env`（不入库），填入随机 `SECRET_KEY` 与必要的非敏感参数 |

> 说明：P0 证据中 `node_modules=19,759`、`build_dist=149` 两个统计口径存在重叠（`node_modules/*/dist/` 既计入 node_modules 路径也计入 `build_dist` 的模式匹配）；实际清理以**路径前缀**为准，不按相加数字执行（详见 §6）。

---

## 2. 本阶段允许与禁止（复述并核对）

**P1 已做（仅只读/文档）**：核对文件名、大小、JSON 键名、路径形态、配置字段名与行号；检查 `.gitignore` 规则；输出本脱敏手册与 ADR-016；未打印任何 Token/JWT/Session 明文。

**P1 未做且禁止（必须另行确认）**：

- 不读取并在日志/报告/对话中输出 JWT、Session、密码、API Secret、私钥明文；
- 不删除 `p1c_token.txt`、`p2c_token.txt`、`p2d_token.txt`、`p1c_session.json`；
- 不重置任何账号密码、不轮换 `SECRET_KEY`、不修改 `backend/core/config.py`；
- 不运行 `git filter-repo`、不强推、不改写 Git 历史；
- 不执行 `git rm --cached` 清理依赖/构建产物；
- 不删除本地 `node_modules`、`dist`、venv、数据库备份、日志、运行产物；
- 不执行 `migrations/` 下 13 个裸 SQL；
- 不删除/移动根目录旧文档；不修改 `.gitignore`（方案见 §3，待确认后独立执行）。

---

## 3. `.gitignore` 规则检查与建议变更（P1 只检查，不改文件）

**当前规则事实**（`.gitignore` 全文只读核对）：

- 已忽略：`frontend/node_modules/`、`frontend/dist/`、`*.db`、`*.log*`、`backend/.env`、`.env`、`.env.*`（保留 `.env.example`）、`evidence/`、`backend/evidence/`、`var/`、`llama.cpp/`、`docs/status/evidence/**` 例外放行；
- **未忽略**：`development-monitor/frontend/node_modules/`、`development-monitor/frontend/dist/`、`development-monitor/frontend/*.tsbuildinfo`、`development-monitor/.venv/`、`development-monitor/pytest_cache` 等开发监控目录产物；
- 仓库根目录的 `p1c_*` / `p2c_*` / `p2d_*` token/session 文件当前**未被忽略**，且已被跟踪（加入 ignore 不会自动取消跟踪）。

**建议追加规则（P2 待用户确认后修改，不在 P1 执行）**：

```gitignore
# development-monitor 开发期产物（不入库）
development-monitor/frontend/node_modules/
development-monitor/frontend/dist/
development-monitor/frontend/*.tsbuildinfo
development-monitor/.venv/
development-monitor/**/__pycache__/
development-monitor/**/.pytest_cache/

# 根目录临时/凭据文件默认不入库（更名或迁移后删除规则）
p1c_session.json
p1c_token.txt
p2c_token.txt
p2d_token.txt
```

> 注意：ignore 规则只是防止新的未跟踪文件进入；已被跟踪的文件必须经用户确认后从索引移除（§6）才会生效。凭据类文件不建议只靠 `.gitignore` 兜底，根本处置是轮换 + 删索引 + 清理历史。

---

## 4. 凭据轮换操作手册（SECRET_KEY / 账号令牌 / 冒烟脚本凭据，待确认后执行）

> 目标：让已进入 Git 历史/工作区的旧令牌与默认密钥失效，新密钥只存在受控环境；P1 不执行。建议由项目所有者在维护窗口操作，先备份数据库与当前配置（备份不入 Git）。

### 4.1 轮换 `SECRET_KEY`（高优先级）

**影响评估**：现有 JWT 由 `SECRET_KEY` 签发；轮换后**所有现有用户/Worker/执行节点令牌立即失效**，需要重新登录/重新签发；正在运行的 Worker 心跳/令牌校验会失败，需在窗口期重启/重发令牌。轮换不修改数据库表结构，`audit_log` 仍保留历史。详见 `backend/core/config.py` 的 `is_weak_secret_key()` 与认证流程（P1 仅核对配置，不改代码）。

**前置确认清单（全部勾选后才执行）**：

1. 用户/所有者确认轮换时间窗口与受影响账号（`yeling`、`yeling-view`、`yeling-user`、`dev-admin`、`dev-observer` 等当前库内 5 个 users 记录，不列密码）；
2. 备份 `test_database.db`（已验证备份文件）与需要保留的运行数据；
3. 检查是否有正在运行的后台任务/Worker/执行节点需在轮换前优雅停止（当前主库 `task_queue`/`workers`/`execution_nodes` 为 0 行，仍应以实时探测为准）；
4. 明确回滚策略（保留旧密钥的受控临时备份；如新密钥异常，仅窗口内可回退旧密钥，旧令牌随回退恢复有效——因此回滚后需再次轮换并确保旧令牌已被清理）。

**操作步骤（Windows PowerShell，示例；实际执行需用户批准）**：

```powershell
# 0) 生成随机强密钥（只在本地终端显示/写入受控文件，不写入日志或聊天）
$bytes = New-Object byte[] 48
[System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
$secret = [Convert]::ToBase64String($bytes)

# 1) 在 backend/.env 中写入（该文件被 .gitignore 忽略；不覆盖已有非相关配置）
#    ENVIRONMENT=production（或非开发环境）
#    SECRET_KEY=<刚生成值>
#    不要提交 .env，不要 echo 到日志/命令行历史

# 2) 校验配置：is_weak_secret_key() 为 false；确认 config 从环境/受控配置读取 SECRET_KEY
Set-Location D:\D\MyRemote-Admin-1.0-main
.\backend\venv\Scripts\python.exe -c "from backend.core.config import settings; print('weak=', settings.is_weak_secret_key())"

# 3) 重启后端进程，验证未携带旧令牌请求返回 401、重新登录可获得新令牌
```

**验收**：`is_weak_secret_key()` 为 `False`；旧 JWT 调受保护接口 401；新登录正常；日志/响应不含 SECRET_KEY；配置代码未硬编码新密钥；轮换记录写 `docs/status/`（脱敏，不写密钥）。

**禁止**：不要将新密钥写入文档、Git、ADR、`.env.example`；不要把旧密钥继续留作默认值；不要跳过账号/令牌清理。

### 4.2 处置被跟踪的 JWT/Session 文件（先轮换，再移除）

1. 完成 §4.1 后，旧 JWT 已失效；同时检查 `p1c_session.json` 对应账号与 `p1c/p2c/p2d_token` 的签发主体（不读取 token 值），如相关账号仍在使用，按 §4.3 改密。
2. 用户确认后，从工作区删除这 4 个文件（当前仅确认存在于根目录且被 Git 跟踪；删前确认不是其他脚本运行必需）；执行 `git rm --cached` 移除索引并提交；不要强推。
3. 是否进一步清理 Git 历史由用户另行决定（§6.3，需 `git filter-repo`/强推，不可逆）；若历史中仍有旧 token，必须确保已失效。

### 4.3 账号密码/服务账号令牌

- 通过管理员接口 `PATCH /api/v1/admin/users/{username}`（现有，body `{"password":"..."}`）按最小范围重置受影响账号；或按现有运维流程创建新令牌/执行节点令牌（`POST /api/v1/execution-nodes/{node_ref}/rotate-token`、`/api/v1/workers/{worker_ref}/rotate-token`，现有接口，当前主库均 0 行）。
- 不在聊天、工单、文档中写新密码；更新任何本地未入库的凭据管理记录；轮换后做登录/权限回归（旧令牌 401、只读账号仍 403、管理员正常）。
- 若确认 `smoke_live_api.py` 内凭据曾有效，同步轮换对应账号，并把脚本改为环境变量读取（单独代码改动任务，P1 不改）。

### 4.4 `smoke_live_api.py` 硬编码凭据赋值（R-04）

- 仅确认 `backend/scripts/smoke_live_api.py:34` 存在赋值形态；P1 不输出值、不修改脚本。
- 待确认后：删除脚本内默认明文，改为读取 `os.environ["SMOKE_USER"]`/`os.environ["SMOKE_PASSWORD"]`（或交互输入），缺省即报错退出；同步检查仓库其他脚本（P0 仅 1 处非测试命中，其余为测试夹具）。
- 若该凭据已在 Git 历史出现，按 §4.3 轮换；测试夹具中的示例值不得被用于真实环境。

---

## 5. 本地配置迁移规划（`.env`）

1. 以 `backend/.env.example` 为模板创建 `backend/.env`（已被 `.gitignore` 忽略）；不提交，不复制到聊天/文档。
2. 必填/关键变量：`ENVIRONMENT`（区分 development/production）、`SECRET_KEY`（按 §4.1 生成，禁止占位值）、数据库路径/连接、必要的 `CORS_ORIGINS`；生产关闭不需要的调试与预览域名放行；`ENABLE_ISOLATED_EXECUTION` 在未验证前保持 `false`。
3. 前端环境变量（`frontend/.env.local` 等）只放非敏感 Vite 变量；不把后端密钥注入前端。
4. 启动校验：后端启动日志打印环境（不打印密钥）、`is_weak_secret_key()` 为 false（生产）；部署前检查 `.env` 未被 `git status` 跟踪。
5. `SECRET_KEY` 轮换/失效策略：轮换后旧 Token 全部失效，需重新登录；未来若需无感轮换，再由认证模块单独设计多密钥验签/宽限期（P1 不设计代码实现，记录为后续可选 ADR）。

---

## 6. Git 索引清理操作手册（依赖/构建产物，待用户确认后执行）

### 6.1 目标清单（路径前缀精确匹配）

1. `development-monitor/frontend/node_modules/**`（P0：19,759 个跟踪文件）；
2. `development-monitor/frontend/dist/**`（根 dist 3 个文件；P0 `build_dist=149` 的其余命中在 `node_modules/*/dist/` 下，随第 1 项一起移除）；
3. `development-monitor/frontend/tsconfig.tsbuildinfo`（1 个）；
4. 4 个凭据/session 文件（须先完成 §4 轮换，见 §4.2）。
5. 根目录遗留文件（`image.png`、`full_rename.py`、`rename_project.py`、`项目最终效果全说明.md`、`红方实时内容呈现系统md`）是否清理/归档需单独确认（G-18，P1 不处理）；有价值历史文档建议归档到 `docs/_archive/` 而不是直接删除。

### 6.2 步骤（只移出索引，不删本地文件；不触碰历史）

```powershell
# 前置：不要在工作区有未提交 P1 文档/脚本时执行；先确认 git status，保存当前工作
Set-Location D:\D\MyRemote-Admin-1.0-main
git status --short

# 1) 先更新 .gitignore（§3 规则；需用户确认后编辑）
# 2) 取消跟踪（仅索引，本地文件保留；执行前再次确认路径列表）
git rm -r --cached -- "development-monitor/frontend/node_modules"
git rm -r --cached -- "development-monitor/frontend/dist"
git rm --cached -- "development-monitor/frontend/tsconfig.tsbuildinfo"
# 3) 凭据文件：必须先完成轮换且用户确认
# git rm --cached -- p1c_session.json p1c_token.txt p2c_token.txt p2d_token.txt
# 4) 核对：这些路径不再出现在 git ls-files；本地文件仍存在
git status --short
git ls-files | Select-String -Pattern '^development-monitor/frontend/(node_modules|dist)/|tsconfig\.tsbuildinfo$'

# 5) 提交（由用户确认提交信息；不要夹带业务代码）
git commit -m "chore: stop tracking development-monitor dependencies and build artifacts"
```

**验收**：`git ls-files` 中上述路径为 0；`git status` 不显示删除本地文件（`--cached` 保留工作区）；克隆体积明显下降；`.gitignore` 规则阻止重新加入；现有开发监控与主平台构建/测试不受影响（本地 `node_modules` 未删）；提交后记录到 `VERSION_HISTORY.md`/状态文档。

### 6.3 Git 历史清理（不可逆，需单独书面确认）

- 删除当前索引**不会**从历史提交移除文件；历史清理需要 `git filter-repo`（或 `git filter-branch`）+ `git push --force`，会改变所有提交哈希、影响协作者与 CI，属不可逆操作。
- P1 禁止执行。若用户决定清理：先 `git bundle create` 完整备份、列出受影响路径、在镜像/副本演练、评估协作者迁移、确认已轮换所有历史凭据、在维护窗口执行并通知；若仓库无需公开/共享，保留历史但凭据失效亦为可接受方案（用户选择）。
- 清历史完成后核对：敏感路径在历史对象中不可检出、克隆正常、构建/测试回归（由用户确认执行）。

---

## 7. 待用户确认事项（阻塞后续清理，不阻塞 P1 文档验收）

| 编号 | 待确认动作 | 不可逆性 | 建议优先级 |
|---|---|---|---|
| H-01 | 按 §4 轮换 `SECRET_KEY`、重置相关账号/令牌 | 中（令旧令牌失效；可保留受控回滚窗口） | 高（建议立即安排，不必等 P2） |
| H-02 | 轮换后从索引移除 4 个 token/session 文件并提交 | 低-中（工作区文件删除可恢复；历史仍在） | 高 |
| H-03 | 更新 `.gitignore` 并按 §6.2 清理 development-monitor 依赖/构建产物索引 | 低（本地文件保留；可回退提交） | 中 |
| H-04 | 是否清理 Git 历史（`git filter-repo`+强推） | 高（不可逆、改哈希） | 低-中（须书面确认） |
| H-05 | 修改 `smoke_live_api.py` 凭据读取方式并轮换其可能有效凭据 | 低代码改动 + 可能账号轮换 | 中 |
| H-06 | 根目录遗留文件归档/清理（G-18），13 个裸 SQL 归档（G-17），`network_evidence` 删除选项（G-16） | 中（删除/移动不可逆） | 中 |
| H-07 | 是否批准进入 P2（前端导航重构） | 否 | P1 验收后 |

> 以上确认项与 ADR-016 一致；P1 不自行执行。执行后请更新本手册与 `LOCAL_AI_P1_DECISION_LOG.md`/`CURRENT_PROJECT_STATE.md` 证据。

（完）