r"""从 docs/api/api_inventory_snapshot.json 生成 docs/api 的两份"由代码推导"的文档（02 / 03 + 快照）。

只读 JSON，不碰数据库与配置。用法（仓库根目录执行）：
$env:PYTHONPATH="."; .\backend\venv\Scripts\python.exe scripts\audit\gen_api_inventory.py; .\backend\venv\Scripts\python.exe scripts\audit\gen_api_docs.py
"""
from __future__ import annotations

import json
from collections import Counter, OrderedDict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs" / "api"
DOCS.mkdir(parents=True, exist_ok=True)

data = json.loads((DOCS / "api_inventory_snapshot.json").read_text(encoding="utf-8"))
routes = data["routes"]
tables = data["tables"]
pages = data["pages"]

DOCS.joinpath("api_inventory_snapshot.json").write_text(
    json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
)

MODULE_LABEL = {
    "auth": "认证与身份",
    "health": "健康检查",
    "status": "系统状态",
    "root": "根路径",
    "admin": "管理中心聚合",
    "projects": "项目",
    "tasks": "任务与审批",
    "environments": "环境与连接",
    "credentials": "凭据引用",
    "capabilities": "能力目录",
    "attack-tools": "工具台账",
    "tools": "工具接入中心",
    "egress": "出口网络",
    "scenarios": "攻防场景",
    "analysis": "目标分析",
    "crawler": "爬虫采集",
    "content": "内容匹配",
    "laboratories": "设备测试中心",
    "redteam": "红方（活动台账 / 信息获取 / 设备）",
    "range": "远程靶场",
    "evidence": "证据",
    "reports": "报告",
    "developer-center": "开发管理中心",
    "platform": "平台结构",
    "operation-modes": "攻防模式",
    "events": "事件",
}


def module_of(path: str) -> str:
    parts = [p for p in path.split("/") if p]
    if len(parts) >= 3 and parts[0] == "api":
        return parts[2]
    return "root"


# ---------- 02 接口完整目录 ----------
numbered = []
for index, route in enumerate(routes, start=1):
    module = module_of(route["path"])
    numbered.append({**route, "api_id": f"API-{index:03d}", "module": module})

by_module: "OrderedDict[str, list]" = OrderedDict()
for module in sorted({item["module"] for item in numbered}, key=lambda m: (-len([i for i in numbered if i["module"] == m]), m)):
    by_module[module] = [item for item in numbered if item["module"] == module]

lines = [
    "# 02 · API 接口完整目录（由代码生成）",
    "",
    "> 生成脚本：`scripts/audit/gen_api_inventory.py` → `scripts/audit/gen_api_docs.py`（读取 `app.openapi()` 与 SQLite 只读连接）。",
    f"> 生成时点：{__import__('datetime').datetime.now().strftime('%Y-%m-%d %H:%M')}；"
    f"OpenAPI 路径 {data['openapi_paths']} 条、操作 {data['operation_count']} 条；数据库 {data['table_count']} 张表。",
    "",
    "## 使用说明",
    "",
    "- 本文件只收录**启动时真实注册**的接口，`/openapi.json` 里没有的路径不会出现在这里。",
    "- 「认证」列：`需要` 表示 OpenAPI 里声明了 security；`无` 表示该接口不声明 security（多数是 health / status / 登录）。",
    "- 预留接口（页面已设计、后端未实现）不在本文件，统一登记在 `06_API_IMPLEMENTATION_STATUS_AND_GAPS.md`。",
    "- 改完接口请重跑：`$env:PYTHONPATH=\".\"; .\\backend\\venv\\Scripts\\python.exe scripts\\audit\\gen_api_inventory.py`，再跑 `scripts\\audit\\gen_api_docs.py` 重写本文件。",
    "",
    "## 模块分布",
    "",
    "| 模块键 | 模块 | 接口数 |",
    "| --- | --- | --- |",
]
for module, items in by_module.items():
    lines.append(f"| `{module}` | {MODULE_LABEL.get(module, '（未登记中文名）')} | {len(items)} |")
lines.append(f"| — | **合计** | **{len(numbered)}** |")
lines.append("")

for module, items in by_module.items():
    lines += [
        f"## {MODULE_LABEL.get(module, module)}（`{module}`）· {len(items)} 条",
        "",
        "| 编号 | 方法 | 路径 | 说明 | 标签 | 认证 |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for item in items:
        name = (item["name"] or item["operation_id"]).replace("|", "\\|")
        tags = ", ".join(item["tags"]) or "—"
        auth = "需要" if item["security"] else "无"
        deprecated = "（已废弃）" if item["deprecated"] else ""
        lines.append(f"| {item['api_id']} | {item['method']} | `{item['path']}` | {name}{deprecated} | {tags} | {auth} |")
    lines.append("")

DOCS.joinpath("02_API_INTERFACE_CATALOG.md").write_text("\n".join(lines), encoding="utf-8")

# ---------- 03 页面 → 接口映射 ----------
def norm(path: str) -> str:
    """把前端模板路径与后端参数路径归一：去掉 /api/v1 前缀，把所有参数段折成 {}。"""
    import re as _re

    p = path.split("?")[0]
    if p.startswith("/api/v1"):
        p = p[len("/api/v1"):] or "/"
    # 路径参数：${encodeURIComponent(x)} → {}；直接 ${x} 且前面是斜杠也当路径参数
    p = _re.sub(r"\$\{encodeURIComponent\([^)]*\)\}", "{}", p)
    p = _re.sub(r"/\$\{[A-Za-z_$][\w$.]*\}", "/{}", p)
    # 其余模板串（query 拼接、函数调用）直接截断
    p = p.split("${")[0]
    p = _re.sub(r"\{[^}]*\}", "{}", p)
    return p.rstrip("/") or "/"


all_service_entries = {(e["method"], norm(e["path"])) for items in data["service_funcs"].values() for e in items}
used_by_pages = {(e["method"], norm(e["path"])) for items in pages.values() for e in items}
route_keys = {(r["method"], norm(r["path"])) for r in routes}
route_paths_by_key = {(r["method"], norm(r["path"])): r["path"] for r in routes}

missing = sorted(key for key in used_by_pages if key not in route_keys)
not_called = sorted(key for key in route_keys if key not in all_service_entries)

map_lines = [
    "# 03 · 前端页面 ↔ API 映射（由代码生成）",
    "",
    "> 数据来源：`frontend/src/pages/*.tsx` 的 `import { … } from '../services/…'` 与 `frontend/src/services/*.ts` 里的请求路径。",
    "> 只记录**真实被前端调用的接口**；页面里写死 URL 的情况不会出现在表中，如有请在 Review 时指出。",
    f"> 页面（有服务调用）{len(pages)} 个；被前端引用的接口 {len(used_by_pages)} 个；后端注册 {len(routes)} 个操作（归一化后 {len(route_keys)} 个键，`/health` 与 `/api/v1/health` 归一为同一键）。",
    "",
    "## 一致性核对",
    "",
    f"- 前端调用了但后端没有注册：**{len(missing)} 个**" + ("" if not missing else "（必须修）"),
]
for method, path in missing:
    map_lines.append(f"  - `{method} {path}`")
map_lines.append(
    f"- 后端注册但前端服务层没有引用：**{len(not_called)} 个**（多是管理/观测类接口，或仅 CLI/测试使用；不代表缺陷）"
)
map_lines.append("")
map_lines.append("## 页面映射")
map_lines.append("")

for page, entries in sorted(pages.items()):
    map_lines += [
        f"### {page}",
        "",
        "| 服务函数 | 方法 | 路径 | 后端是否注册 |",
        "| --- | --- | --- | --- |",
    ]
    seen = set()
    for entry in entries:
        key = (entry["method"], entry["path"])
        if key in seen:
            continue
        seen.add(key)
        registered = "是" if key in route_keys else "**否**"
        map_lines.append(f"| `{entry['service']}.{entry['func']}` | {entry['method']} | `{entry['path']}` | {registered} |")
    map_lines.append("")

# 没有服务调用的页面（纯结构预览 / 静态页）
all_pages = {p.stem for p in (ROOT / "frontend" / "src" / "pages").glob("*.tsx")}
no_service = sorted(all_pages - set(pages))
map_lines += [
    "## 没有服务调用的页面",
    "",
    "这些页面不请求任何业务接口：要么是纯结构预览，要么只读全局上下文。",
    "",
    "| 页面 | 说明 |",
    "| --- | --- |",
]
for page in no_service:
    map_lines.append(f"| {page} | 无 services 调用（结构预览 / 静态说明） |")
map_lines.append("")

DOCS.joinpath("03_PAGE_API_MAPPING.md").write_text("\n".join(map_lines), encoding="utf-8")

print(f"02 catalog: {len(numbered)} endpoints in {len(by_module)} modules")
print(f"03 mapping: {len(pages)} pages, missing {len(missing)}, uncalled {len(not_called)}, no-service pages {len(no_service)}")
