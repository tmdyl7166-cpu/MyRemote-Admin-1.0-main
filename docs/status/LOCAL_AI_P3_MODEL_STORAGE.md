# LOCAL_AI P3 模型存储与安全校验（Model Storage）

- 任务：`TASK-LOCAL-AI-P3-001`（P3A-04）
- 日期：2026-12-26（UTC+8）
- 实现：`backend/domains/models/storage.py`、`backend/domains/models/constants.py`、`backend/core/config.py`
- 测试：`backend/tests/test_local_ai_p3_runtime.py`（存储/安全 7 个用例；运行结果见 `LOCAL_AI_P3_TEST_REPORT.md`）
- 状态：`IMPLEMENTED` + `LOGIC_VERIFIED` + `RUNTIME_NOT_TESTED`（真实 GGUF 权重未提供，仅使用合成 GGUF 头文件验证逻辑）

---

## 1. 配置项（`backend/core/config.py`）

| 配置 | 默认值 | 校验 / 说明 |
|---|---|---|
| `MODEL_STORAGE_ROOT` | `~/.local-ai/models`（`Path.home()/".local-ai"/"models"`） | 不允许空值/`\x00`；相对路径按仓库根解析（`settings.model_storage_path`），但 `ModelStorageService` 会**拒绝任何解析后位于仓库内的根目录**（`MODEL_STORAGE_UNSAFE` / HTTP 503） |
| `MODEL_MAX_FILE_BYTES` | `200 * 1024 * 1024 * 1024`（200 GiB） | 必须为正整数；单文件校验/登记/加载上限 |
| `MODEL_SCAN_MAX_FILES` | `500` | 必须为正整数；扫描文件数量上限，超限返回 `truncated=true` |
| `MODEL_RUNTIME_EXECUTABLE` | 空字符串 | 空 = 未配置（`NOT_CONFIGURED`）；必须为绝对路径，不使用 PATH 搜索（详见 `LOCAL_AI_P3_RUNTIME_IMPLEMENTATION.md`） |

> 说明：默认存储根位于用户目录、仓库之外；`.gitignore` 额外加入 `*.gguf`、`*.gguf.*`、`*.ggml`、`*.bin.gguf`，防止权重误入 Git。仓库内 `var/` 目录仍被忽略，但**不**作为默认模型存储根。

---

## 2. 受控路径解析（防逃逸）

`storage_ref` 是相对 `MODEL_STORAGE_ROOT` 的 POSIX 风格路径（例如 `qwen/Qwen2.5-7B-Instruct-Q4_K_M.gguf`）。解析规则（`_normalize_storage_ref` / `_resolve_inside_root`）：

1. 拒绝空值、绝对路径（`/` 开头）、Windows 盘符（`C:`）、反斜杠 `\`、`.`/`..` 段、空段、非法字符与控制字符。
2. 规范化后逐段 `lstat` 检查：任何一段为符号链接 → `MODEL_SYMLINK_ESCAPE`（`ModelStorageError`）。
3. `Path.resolve()` 后再次确认路径位于受控根目录内（`root == path` 或 `root in path.parents`），否则 `MODEL_SYMLINK_ESCAPE`。
4. 根目录自身若解析后位于仓库目录内 → 构造/使用时 `MODEL_STORAGE_UNSAFE`（HTTP 503），整个存储服务拒绝工作。
5. API 层 `storage_ref` 使用 Pydantic 校验与字符串长度限制（禁止路径穿越/盘符）；服务层再调用存储解析二次校验（纵深防御）。

**不返回绝对路径**：扫描结果、模型/版本/实例/运行时响应只含相对 `storage_ref`、文件名、大小、SHA-256 与错误码；`resolve_for_runtime()` 仅在服务内部用于启动 `llama-server`，不序列化到 API/审计/日志。

---

## 3. GGUF 与完整性校验

| 检查 | 实现 | 错误码 |
|---|---|---|
| 扩展名 | 必须以 `.gguf` 结尾（大小写不敏感） | `MODEL_FORMAT_UNSUPPORTED` |
| 文件大小 | `stat().st_size > 0` 且 ≤ `MODEL_MAX_FILE_BYTES` | `MODEL_FILE_CORRUPT` / `MODEL_FILE_TOO_LARGE` |
| 文件头 | 前 4 字节魔数 `b"GGUF"` | `MODEL_FILE_CORRUPT` / `MODEL_FORMAT_UNSUPPORTED` |
| 格式版本 | 读取头部 GGUF 版本（小端 uint32），仅接受受支持版本（当前 `2`/`3`） | `MODEL_FORMAT_UNSUPPORTED` |
| SHA-256 | 流式分块计算（1 MiB） | 计算值为后续登记/加载/篡改检测依据 |
| 期望哈希 | 登记/校验时若传入 `expected_sha256` 则比对（小写规范化） | `MODEL_HASH_MISMATCH` |
| 读取失败 | 权限/IO 异常 | `MODEL_FILE_MISSING` / `MODEL_FILE_CORRUPT` |

错误分类：`classify_error_code(exc)` 将缺失类映射为 `MODEL_FILE_MISSING`，格式/损坏/哈希类映射为 `MODEL_FILE_CORRUPT`，其它存储错误映射为 `MODEL_STORAGE_ERROR`；服务层据此把版本 `file_status` 置为 `MISSING/CORRUPT/ERROR`，制品置 `UNAVAILABLE/ERROR`（加载阶段篡改检测见生命周期服务）。

---

## 4. 扫描语义（`ModelStorageService.scan`）

- 入口：`POST /api/v1/models/scan`（`model.manage`，审计 `model.scan`）；**只读**，不自动登记、不自动导入、不下载。
- 遍历受控根目录：跳过符号链接（计入 `skipped_symlinks`，不跟随、不返回目标）；忽略非 `.gguf` 文件/目录；扫描文件总数受 `MODEL_SCAN_MAX_FILES` 限制，超限停止并返回 `truncated=true`。
- 每个文件返回：`storage_ref`（相对）、`file_name`、`size_bytes`、`format`、`sha256`、`valid`/校验状态、`error_code`、`registration_status`：
  - `registered`：该 SHA-256 已在 `model_versions` 登记（可给出 `model_ref`/`version_ref`）；
  - `duplicate`：目录中存在相同 SHA-256 的多个文件（非首个重复项）；
  - `error`：GGUF 头/版本/大小/哈希校验失败，附错误码；
  - 有效且未登记 → 前端显示“未登记”，提供「登记此文件」预填 `storage_ref`+`sha256` 打开登记弹窗。
- 根不可用/未创建：`ensure_root()` 以 `0o700` 创建受控根；不可用/不安全时存储状态返回 `available=false` + 错误说明，不抛未处理异常。
- 已知 `known_hashes` 由服务层查询 `model_versions` 传入（不把 DB 逻辑放进存储层）。

---

## 5. 登记、校验与生命周期联动

- `register_model`（`POST /api/v1/models`，`model.manage`）：校验 `storage_ref` → 存储服务读取/校验 GGUF 头 + SHA-256 + 期望哈希/大小上限 → 创建 `model_artifacts`（状态 `REGISTERED`，文件有效时版本 `file_status=VALID` 且 `validated_at` 写入）→ 写入声明的 `model_capabilities`（`verified=False`，仅声明）→ 审计 `model.register`。同模型同版本唯一（`(artifact_id, version)`）；重复存储引用/哈希冲突按真实冲突返回错误（不覆盖已有文件）。
- `update_model`（`PATCH`，`model.manage`）：更新元数据/状态/描述等，审计 `model.update`。
- `delete_model`（`DELETE`，`model.manage`）：软删除注销登记（`RETIRED`/`deleted_at`），存在活跃/关联实例时按真实业务约束阻止（`409`）；**从不删除磁盘模型权重**（审计 `model.delete`）。前端弹窗文案明确提示“仅注销登记，不删除磁盘文件”。
- `load_instance`：加载前再次调用存储服务校验文件仍存在且 SHA-256 与登记一致；缺失/篡改 → 版本 `file_status=MISSING/CORRUPT/ERROR`、制品 `UNAVAILABLE/ERROR`、实例 `FAILED`，拒绝启动。

---

## 6. 测试证据（实测）

文件：`backend/tests/test_local_ai_p3_runtime.py`（存储/安全部分）：

| 用例 | 覆盖点 | 最近结果 |
|---|---|---|
| `test_storage_describe_valid_gguf_and_sha` | 合成 GGUF 头文件描述、大小、SHA-256 正确 | PASS |
| `test_storage_rejects_bad_extension_magic_version_and_corrupt` | 错误扩展名/魔数/版本/过短文件拒绝 | PASS |
| `test_storage_rejects_traversal_absolute_backslash_and_missing` | `..` 穿越、绝对路径、盘符、反斜杠、缺失文件拒绝 | PASS |
| `test_storage_hash_mismatch_size_limit_and_format` | 期望哈希不一致、超大小上限、格式错误 | PASS |
| `test_storage_rejects_root_inside_repo` | 根目录位于仓库内 → `MODEL_STORAGE_UNSAFE`（503） | PASS |
| `test_storage_rejects_symlink_escape_and_scan_skips_symlink` | 符号链接逃逸拒绝 + 扫描跳过符号链接 | SKIP（Windows 当前账户 `SeCreateSymbolicLinkPrivilege` 不可用，见下） |
| `test_storage_scan_marks_registered_duplicate_invalid_and_truncated` | 已登记/重复/非法/截断标记 | PASS |

> 符号链接用例在测试内 `pytest.skip`（无法创建符号链接时）；非 Windows / 有权限环境可执行。扫描跳过符号链接的分支另由测试代码在可创建链接时断言；本机未执行该分支，属于**未实测环境限制**，不是通过。

存储 API 端到端校验（登记/篡改/删除阻止/扫描接口）在 `backend/tests/test_local_ai_p3_models_api.py` 覆盖：
- `test_model_register_security_validation`（非法 storage_ref/穿越/格式/哈希/重复等真实错误）；
- `test_instance_load_detects_tampered_model_file`（登记后篡改文件 → 加载失败并标记版本/制品）；
- `test_model_admin_register_scan_detail_patch_delete_and_audit`（登记/详情/更新/注销/审计与文件保留）；
- `test_delete_model_blocked_by_instances_and_active_state`（有关联实例/活跃状态阻止注销）。

---

## 7. 运行手册（配置默认存储根示例）

```powershell
# 默认根为当前用户 ~/.local-ai/models，可用环境变量覆盖成仓库外绝对路径
$env:MODEL_STORAGE_ROOT = "D:\local-ai-models"
$env:MODEL_RUNTIME_EXECUTABLE = ""   # 未安装 llama-server 时保持为空，API 如实返回 NOT_CONFIGURED

# 目录由服务端 ensure_root() 以 0o700 创建；手动放入合法 GGUF 后：
# 1) 只读扫描：POST /api/v1/models/scan （管理员，model.manage）
# 2) 登记：POST /api/v1/models {name, storage_ref, version, ...}
```

禁止：把 `MODEL_STORAGE_ROOT` 指向仓库内部（会被 503 拒绝）；把 `.gguf`/`.ggml` 权重提交到 Git；在 API/日志/文档中写入真实绝对存储路径或模型隐私内容。

（完）