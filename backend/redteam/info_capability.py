"""红方「信息获取能力」目录（能力与结构，不是采集器）。

设计边界（必须守住）：
1. 这个模块回答的是「红方在授权测试环境里**理论上**具备哪些信息识别、采集、
   提取和整理能力」，以及「每类能力现在真实处在哪个状态」；
2. 它**不部署、不运行、不真实收集**任何内容：本模块没有任何对外请求、
   没有采集器、没有扫描逻辑，只读数据库结构与本表记录；
3. 状态全部现场推导，不写死：
   - 表不存在 → 未开发；
   - 表存在但该类别还没有任何真实记录 → 已预留；
   - 有记录 → 按最新结果状态显示 已识别 / 已获取 / 未发现 / 执行失败 / 待审核；
4. 未来采集器实现后，只要把结果写进 `info_capability_records`（统一结构），
   页面直接显示真实结果，不需要重做页面；
5. 联系人、账号、密钥等高敏类别只允许合成样本（SAMPLE）或脱敏（REDACTED），
   真实采集必须发生在明确授权的测试环境里，并且要过管理员审核才能留存。
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from backend.db.models import InfoCapabilityRecords

# --- 状态口径（九态，与用户定义一致） ---------------------------------------

STATUS_TAXONOMY: List[Dict[str, str]] = [
    {"code": "NOT_DEVELOPED", "label": "未开发", "level": "capability", "meaning": "目前只有界面规划，没有数据结构，也没有接口位置"},
    {"code": "RESERVED", "label": "已预留", "level": "capability", "meaning": "已有数据结构（表/字段）或接口位置，但实际数据来源还没接入"},
    {"code": "CONNECTED", "label": "已接入", "level": "capability", "meaning": "已连接实际数据来源，该类记录由真实执行写入"},
    {"code": "TESTABLE", "label": "可测试", "level": "capability", "meaning": "采集能力与授权范围都就绪，可以在授权环境下真实执行"},
    {"code": "IDENTIFIED", "label": "已识别", "level": "result", "meaning": "已识别到相关信息，但还没有取回数据本体"},
    {"code": "ACQUIRED", "label": "已获取", "level": "result", "meaning": "已取得授权范围内的测试数据（或明确标注的合成样本）"},
    {"code": "NOT_FOUND", "label": "未发现", "level": "result", "meaning": "已实际执行，但没有发现目标信息"},
    {"code": "FAILED", "label": "执行失败", "level": "result", "meaning": "执行未成功（连接、授权或工具错误），失败原因必须写清楚"},
    {"code": "NEEDS_REVIEW", "label": "待审核", "level": "result", "meaning": "结果需要管理员确认后才能留存或使用"},
]

STATUS_LABEL = {item["code"]: item["label"] for item in STATUS_TAXONOMY}

RESULT_STATUSES = ("IDENTIFIED", "ACQUIRED", "NOT_FOUND", "FAILED", "NEEDS_REVIEW")

SOURCE_TYPES = {
    "REAL": "真实请求响应",
    "SAMPLE": "合成样本",
    "REDACTED": "脱敏信息",
}

SENSITIVITY = {
    "LOW": "低",
    "MEDIUM": "中",
    "HIGH": "高",
    "CRITICAL": "极高",
}

REVIEW_STATUS = {
    "NOT_REQUIRED": "无需审核",
    "PENDING": "待审核",
    "APPROVED": "允许留存",
    "REJECTED": "拒绝留存",
}

# 高敏类别：只允许合成样本/脱敏数据，真实采集必须授权 + 审核
HIGH_SENSITIVITY_CATEGORIES = ("contact", "identity", "credential")


def _f(key: str, label: str, type_: str, note: str = "") -> Dict[str, str]:
    return {"key": key, "label": label, "type": type_, "note": note}


# --- 12 类信息 ---------------------------------------------------------------

CATEGORIES: List[Dict[str, Any]] = [
    {
        "key": "image",
        "code": "I01",
        "name": "图片与媒体",
        "purpose": "授权范围内的照片、图片文件、缩略图、音视频与媒体元数据",
        "fields": [
            _f("info_type", "信息类型", "enum", "图片 / 照片 / 缩略图 / 视频 / 音频"),
            _f("file_name", "文件名称", "string", "示例文件名称，不落真实路径"),
            _f("file_format", "文件格式", "enum", "JPG / PNG / WEBP / MP4 / MP3"),
            _f("dimensions", "尺寸/时长", "string", "图片宽高或音视频时长"),
            _f("file_size", "文件大小", "number", "字节"),
            _f("media_metadata", "媒体元数据", "json", "EXIF 等元数据摘要（脱敏后展示）"),
            _f("source_url", "来源地址", "string", "该媒体在目标上的位置"),
            _f("file_hash", "文件哈希", "string", "SHA-256，用于完整性核对（不存原图也能复核）"),
            _f("thumbnail_ref", "缩略图引用", "string", "只允许缩略图引用，不落原图本体"),
        ],
        "sensitivity": "MEDIUM",
        "sources": [
            {"kind": "table", "ref": "crawl_runs", "note": "现有爬虫运行记录（只能证明抓过页面，不代表已取回图片本体）"},
            {"kind": "table", "ref": "content_matches", "note": "图片相似比对记录（比对结论，不是图片本体）"},
        ],
        "authorization": "需项目授权范围包含目标站点，且授权测试类型含页面/公开资源采集",
        "retention": "仅保存元数据与哈希；媒体本体留存需管理员确认并写明位置与期限",
        "blockers": ["没有媒体解析与文件落盘能力：当前只能记录页面里出现过哪些图片地址"],
        "next_step": "先做公开资源清单（URL + 类型 + 大小），再谈媒体本体留存",
    },
    {
        "key": "contact",
        "code": "I02",
        "name": "联系人信息",
        "purpose": "授权测试样本中的联系人姓名、电话、邮箱、组织与关系（默认只展示合成样本）",
        "fields": [
            _f("contact_name", "联系人姓名", "string", "合成样本姓名，例如「测试联系人 A」"),
            _f("phone", "电话号码", "string", "测试号码，例如 138****0000"),
            _f("email", "邮箱", "string", "测试邮箱，例如 sample@example.test"),
            _f("organization", "组织", "string", "所属组织（合成）"),
            _f("relation", "联系人关系", "string", "同事 / 客户 / 供应商等"),
            _f("source_channel", "来源渠道", "string", "该样本来自哪个授权测试数据源"),
            _f("is_sample", "是否合成样本", "boolean", "true 表示合成样本；真实个人信息不得进入演示"),
            _f("mask_status", "脱敏状态", "enum", "未脱敏 / 部分脱敏 / 完全脱敏"),
        ],
        "sensitivity": "HIGH",
        "sources": [],
        "authorization": "只允许合成样本或明确授权的测试数据；真实个人信息采集需单独审批并最小化",
        "retention": "默认不留存；确需留存时必须打码/脱敏、写留存期限，并经管理员审核",
        "blockers": ["没有联系人样本集，也没有脱敏规则；不能拿真实个人资料做演示"],
        "next_step": "先建合成联系人样本集（固定测试号码/邮箱段），再谈识别能力",
    },
    {
        "key": "identity",
        "code": "I03",
        "name": "账号与身份信息",
        "purpose": "授权测试账号的用户名、账号标识、账号类型、身份资料与账号状态",
        "fields": [
            _f("username", "用户名", "string", "测试账号名，例如 tester01"),
            _f("account_id", "账号标识", "string", "系统内账号 ID（脱敏）"),
            _f("account_type", "账号类型", "enum", "普通 / 管理员 / 服务账号 / 匿名"),
            _f("profile", "身份资料", "json", "昵称、角色等非敏感字段"),
            _f("account_state", "账号状态", "enum", "启用 / 停用 / 锁定"),
        ],
        "sensitivity": "HIGH",
        "sources": [],
        "authorization": "仅使用授权的测试账号；不得使用真实用户凭据",
        "retention": "账号资料默认脱敏展示，凭据类字段一律不落库",
        "blockers": [
            "目标系统账号识别能力未实现；平台自身 users 表不能冒充目标账号来源，因此不列为数据来源",
            "没有授权测试账号池，识别能力无从验证",
        ],
        "next_step": "先做「授权测试账号登录成功/失败」这类事实记录，再谈账号画像",
    },
    {
        "key": "credential",
        "code": "I04",
        "name": "密钥与凭据",
        "purpose": "密钥类型、凭据类型、配置中的敏感字段与凭据暴露风险（只做识别与提示）",
        "fields": [
            _f("secret_type", "密钥类型", "enum", "API Key / Token / 证书 / 口令"),
            _f("credential_type", "凭据类型", "enum", "测试凭据 / 配置项 / 环境变量"),
            _f("config_field", "配置敏感字段", "string", "例如 api_key、password（只记字段名，不记值）"),
            _f("exposure_risk", "暴露风险", "enum", "高 / 中 / 低"),
            _f("masked_value", "脱敏值", "string", "只允许 sk-**** 这类掩码，禁止完整值"),
            _f("exposure_location", "暴露位置", "enum", "配置文件 / 环境变量 / 页面 / 日志（只记位置，不记内容）"),
        ],
        "sensitivity": "CRITICAL",
        "sources": [],
        "authorization": "只允许在明确授权的测试环境内识别；禁止采集、导出、复用任何真实凭据",
        "retention": "禁止留存原始凭据；只保留字段名、脱敏掩码与风险结论",
        "blockers": ["没有凭据识别规则与掩码管线；本模块不接收、不存储任何真实密钥"],
        "next_step": "先做「配置里是否存在敏感字段名」的只读检查，输出字段名与掩码",
    },
    {
        "key": "document",
        "code": "I05",
        "name": "文件与文档",
        "purpose": "授权范围内公开文件的名称、格式、大小、目录分类与文档元数据",
        "fields": [
            _f("file_name", "文件名称", "string", "公开文件名"),
            _f("file_format", "文件格式", "enum", "PDF / DOCX / XLSX / ZIP / TXT"),
            _f("file_size", "文件大小", "number", "字节"),
            _f("directory", "目录分类", "string", "按路径归类，不展开内网目录"),
            _f("doc_metadata", "文档元数据", "json", "作者、创建时间等（脱敏）"),
            _f("file_hash", "文件哈希", "string", "SHA-256（正文不落库也能复核清单）"),
            _f("analysis_state", "分析状态", "enum", "未分析 / 已识别类型 / 已提取元数据"),
            _f("file_risk", "文件风险", "enum", "高 / 中 / 低 / 信息"),
        ],
        "sensitivity": "MEDIUM",
        "sources": [],
        "authorization": "仅限授权范围内的公开文件；不得下载业务数据文件后二次分发",
        "retention": "默认只记清单与哈希，正文不落库",
        "blockers": ["没有文件清单采集器；现有爬虫只抽页面链接，不做文件类型识别"],
        "next_step": "在公开资源采集里先识别文件类型与大小，正文一律不取",
    },
    {
        "key": "device",
        "code": "I06",
        "name": "设备信息",
        "purpose": "设备型号、操作系统、设备标识、硬件信息与运行状态",
        "fields": [
            _f("device_model", "设备型号", "string", "测试设备型号"),
            _f("os_family", "操作系统", "string", "Android / iOS / Windows / Linux"),
            _f("device_ref", "设备标识", "string", "平台内设备编号（不采集硬件序列号）"),
            _f("hardware", "硬件信息", "json", "CPU/内存等摘要"),
            _f("runtime_state", "运行状态", "enum", "在线 / 离线 / 心跳超时"),
        ],
        "sensitivity": "MEDIUM",
        "sources": [
            {"kind": "table", "ref": "lab_devices", "note": "设备测试中心的登记设备（同意优先，不是远控）"},
            {"kind": "table", "ref": "lab_events", "note": "设备事件流：心跳、同意、任务回传"},
        ],
        "authorization": "设备必须由本人同意并逐项授予测试范围；未同意不采集任何设备信息",
        "retention": "设备标识与硬件摘要可留存；原始序列号类字段不采集",
        "blockers": ["设备侧只回传心跳与合成任务结果，还没有硬件信息回传字段"],
        "next_step": "给 lab_events 增加硬件摘要字段，再在页面显示真实回传",
    },
    {
        "key": "network",
        "code": "I07",
        "name": "网络信息",
        "purpose": "IP、域名、DNS、端口、网络服务与 TLS 证书信息",
        "fields": [
            _f("ip", "IP 地址", "string", "解析结果（可多个）"),
            _f("domain", "域名", "string", "登记的目标域名"),
            _f("dns", "DNS 解析", "json", "解析是否成功、耗时、地址列表"),
            _f("port", "端口", "number", "只记录目标登记端口，不做端口扫描"),
            _f("service", "网络服务", "string", "http / https 等服务类型"),
            _f("tls_cert", "TLS 证书信息", "json", "颁发者、到期时间、协议版本"),
        ],
        "sensitivity": "LOW",
        "sources": [
            {"kind": "table", "ref": "range_checks", "note": "连通检查已真实产生 dns/tcp/tls 结果（这就是可用的真实数据源）"},
            {"kind": "table", "ref": "range_targets", "note": "目标档案：地址、端口、连接方式"},
        ],
        "authorization": "需目标已登记且授权范围覆盖该地址/域名；连通检查不代替授权",
        "retention": "解析与证书结果可留存，属低敏；留存期限跟项目一致",
        "blockers": ["没有独立端口/服务发现；只有登记端口的连通结果，不做扫描"],
        "next_step": "把 range_checks 的 dns/tls 结果按类别汇入统一记录，形成第一批真实网络信息",
    },
    {
        "key": "website",
        "code": "I08",
        "name": "网站信息",
        "purpose": "授权站点页面、标题、技术框架、公开资源与公开接口",
        "fields": [
            _f("url", "页面地址", "string", "实际访问的页面 URL"),
            _f("page_title", "页面标题", "string", "HTML title"),
            _f("tech_stack", "技术框架", "string", "从响应头/特征识别（识别结果，不是结论）"),
            _f("public_resources", "公开资源", "json", "JS / CSS / 图片等公开资源清单"),
            _f("public_api", "公开接口", "json", "授权范围内识别到的接口地址"),
            _f("http_meta", "响应元数据", "json", "状态码、Content-Type、Server、采样字节"),
        ],
        "sensitivity": "LOW",
        "sources": [
            {"kind": "table", "ref": "range_checks", "note": "http 阶段已记录状态码/Server/Content-Type/采样字节"},
            {"kind": "table", "ref": "crawl_runs", "note": "爬虫采集运行记录（页面、图片、链接计数与 robots 判定）"},
        ],
        "authorization": "需授权范围覆盖该站点，并允许页面与公开资源采集",
        "retention": "页面快照默认不落库，只留元数据与哈希；需要时单独申请",
        "blockers": ["页面结构解析与公开资源清单未实现；现有爬虫记录不等于结构化网站信息"],
        "next_step": "先做单页解析（title/资源/响应头），结果写入统一记录表",
    },
    {
        "key": "application",
        "code": "I09",
        "name": "应用信息",
        "purpose": "应用名称、版本、组件、配置状态与依赖信息；跨平台软件文件（APK/AAB、IPA、EXE/DLL/MSI/MSIX）统一档案",
        "fields": [
            _f("app_name", "应用名称", "string", "被测应用名称"),
            _f("version", "版本", "string", "识别到的版本号"),
            _f("components", "组件", "json", "前端/后端/中间件组件"),
            _f("config_state", "配置状态", "string", "配置是否暴露、是否默认配置"),
            _f("dependencies", "依赖信息", "json", "公开依赖清单（如有）"),
            _f("platform", "所属平台", "enum", "Android / iOS / Windows / Browser"),
            _f("package_name", "包名 / Bundle ID", "string", "Android 包名、iOS Bundle ID 或 Windows 产品标识"),
            _f("signature_info", "签名信息", "json", "签名方案与证书摘要（不导出私钥）"),
            _f("declared_permissions", "权限声明", "json", "APK 权限、Entitlements、Manifest 权限"),
            _f("static_analysis", "静态分析摘要", "json", "结构、组件、风险项的静态结论摘要"),
        ],
        # 跨平台软件文件库：三个平台共用一套档案字段，不建三套软件管理模块
        "platform_profiles": [
            {
                "platform": "Android",
                "label": "Android 软件包",
                "package_types": ["APK", "AAB"],
                "status": "NOT_BUILT",
                "status_label": "未构建",
                "fields": [
                    {"key": "package_name", "label": "包名"},
                    {"key": "version_name", "label": "版本名称"},
                    {"key": "version_code", "label": "版本号"},
                    {"key": "signature_info", "label": "签名摘要"},
                    {"key": "declared_permissions", "label": "权限声明"},
                    {"key": "components", "label": "组件清单（Activity / Service / Receiver）"},
                ],
                "note": "构建产物由测试载体生成中心统一管理；当前没有任何 APK/AAB 文件。",
            },
            {
                "platform": "iOS",
                "label": "iOS 软件包",
                "package_types": ["IPA"],
                "status": "NOT_BUILT",
                "status_label": "未构建",
                "fields": [
                    {"key": "bundle_id", "label": "Bundle ID"},
                    {"key": "version", "label": "版本"},
                    {"key": "signature_info", "label": "签名证书摘要"},
                    {"key": "entitlements", "label": "Entitlements"},
                    {"key": "info_plist", "label": "Info.plist 关键项"},
                ],
                "note": "iOS 需要自有签名证书与描述文件；当前仓库没有 IPA 构建链路。",
            },
            {
                "platform": "Windows",
                "label": "Windows 程序",
                "package_types": ["EXE", "DLL", "MSI", "MSIX"],
                "status": "NOT_BUILT",
                "status_label": "未构建",
                "fields": [
                    {"key": "product_name", "label": "产品名称"},
                    {"key": "file_version", "label": "文件版本"},
                    {"key": "architecture", "label": "架构（x86 / x64 / arm64）"},
                    {"key": "signature_info", "label": "数字签名"},
                    {"key": "manifest", "label": "Manifest 与依赖"},
                ],
                "note": "现有 clients/windows/agent.py 只是设备代理源码，不是可分发的安装包。",
            },
        ],
        "sensitivity": "LOW",
        "sources": [],
        "authorization": "需授权范围覆盖被测应用；不做源码获取、不做依赖投毒验证",
        "retention": "版本与组件清单可留存",
        "blockers": ["没有应用指纹与依赖识别能力；平台自身接口快照不能算作目标应用信息"],
        "next_step": "先做响应头/前端资源版本识别，再谈依赖清单",
    },
    {
        "key": "security",
        "code": "I10",
        "name": "安全信息",
        "purpose": "安全配置、公开漏洞线索、风险项与验证状态",
        "fields": [
            _f("check_item", "检查项", "string", "HTTPS / 响应头 / Cookie 属性 等"),
            _f("finding", "发现", "string", "实际观察到的配置状态"),
            _f("risk_level", "风险等级", "enum", "高 / 中 / 低 / 信息"),
            _f("verification", "验证状态", "enum", "未验证 / 已验证 / 无法验证"),
            _f("evidence_ref", "证据编号", "string", "对应证据或检查记录"),
        ],
        "sensitivity": "MEDIUM",
        "sources": [
            {"kind": "table", "ref": "range_checks", "note": "http 响应头与 TLS 结果是配置检查的原始输入"},
            {"kind": "table", "ref": "analysis_runs", "note": "目标分析执行记录（只读侦察探针的真实结果）"},
        ],
        "authorization": "只做无害配置检查；不做漏洞利用、不上传载荷、不造成业务影响",
        "retention": "结论与证据可留存；原始响应仅留摘要",
        "blockers": ["安全配置检查（RANGE-06）未实现，目前没有这一类结果"],
        "next_step": "先做 HTTPS/响应头/Cookie 三类无害检查，输出「发现 + 证据 + 验证状态」",
    },
    {
        "key": "runtime",
        "code": "I11",
        "name": "系统与运行信息",
        "purpose": "系统版本、运行服务、日志摘要与错误信息",
        "fields": [
            _f("system_version", "系统版本", "string", "从公开响应识别到的系统/服务版本"),
            _f("running_services", "运行服务", "json", "识别到的对外服务（仅登记端口）"),
            _f("log_digest", "日志摘要", "string", "日志统计摘要，不搬运原始日志"),
            _f("error_info", "错误信息", "string", "公开错误页/错误码摘要"),
        ],
        "sensitivity": "MEDIUM",
        "sources": [
            {"kind": "table", "ref": "range_checks", "note": "Server 头与错误原因（如 TCP 拒绝）属真实运行信息"},
            {"kind": "table", "ref": "audit_log", "note": "平台自身审计（不是目标系统日志，不能混用）"},
        ],
        "authorization": "只读取公开响应与错误码；不读取目标系统内部日志",
        "retention": "版本与错误摘要可留存；不搬运日志原文",
        "blockers": ["目标侧日志需要蓝方日志回传通道（RANGE-07 未实现）"],
        "next_step": "先把 Server/错误码汇入，再等蓝方日志接入",
    },
    {
        "key": "business",
        "code": "I12",
        "name": "业务资料",
        "purpose": "项目资料、组织信息、公开业务数据与授权测试样本",
        "fields": [
            _f("business_type", "资料类型", "enum", "项目资料 / 组织信息 / 公开业务数据 / 测试样本"),
            _f("project_name", "关联项目", "string", "所属测试项目"),
            _f("organization", "组织信息", "string", "公开组织信息（合成或公开来源）"),
            _f("public_data", "公开业务数据", "json", "公开可访问的业务数据摘要"),
            _f("sample_ref", "测试样本", "string", "授权测试样本编号"),
        ],
        "sensitivity": "MEDIUM",
        "sources": [
            {"kind": "table", "ref": "test_campaigns", "note": "项目与授权范围（项目资料这一层是真实存在的）"},
            {"kind": "table", "ref": "evidence_records", "note": "任务级证据（不是靶场维度业务资料）"},
        ],
        "authorization": "仅限项目授权范围内的公开业务资料与自有测试样本",
        "retention": "按项目留存策略；超出授权范围立即停止",
        "blockers": ["没有业务资料归集能力；现有项目表只覆盖授权与项目元信息"],
        "next_step": "先做「项目资料自动汇总」，把授权范围、目标、任务串成一份可读档案",
    },
]

CATEGORY_BY_KEY = {item["key"]: item for item in CATEGORIES}

# --- 真实结构探测 -----------------------------------------------------------

MAX_PROBE_TABLES = 6


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _table_names(db: Session) -> set:
    try:
        rows = db.execute(text("SELECT name FROM sqlite_master WHERE type='table'")).all()
        return {row[0] for row in rows}
    except Exception:  # pragma: no cover - 非 sqlite 环境时退化为未知
        return set()


def _count(db: Session, table: str) -> Optional[int]:
    try:
        return int(db.execute(text(f'SELECT COUNT(*) FROM "{table}"')).scalar() or 0)
    except Exception:  # pragma: no cover
        return None


def probe_sources(
    db: Session, category: Dict[str, Any], include_global_counts: bool = True
) -> List[Dict[str, Any]]:
    """现场核对该类别声明的数据来源是否真实存在、有多少行。

    `include_global_counts=False` 时只回答"表是否存在"（普通项目用户看不到全库行数，
    避免通过来源表行数推断其他项目的数据量）。
    """
    names = _table_names(db)
    out: List[Dict[str, Any]] = []
    for source in category.get("sources", [])[:MAX_PROBE_TABLES]:
        ref = source["ref"]
        exists = ref in names
        out.append(
            {
                "kind": source.get("kind", "table"),
                "ref": ref,
                "note": source.get("note", ""),
                "exists": exists,
                "rows": _count(db, ref) if (exists and include_global_counts) else None,
            }
        )
    return out


def record_counts(
    db: Session, campaign_ids: Optional[Set[str]] = None
) -> Dict[str, Dict[str, int]]:
    """按类别 × 状态统计真实记录数（没有记录就是 0）。

    `campaign_ids=None` 表示全局统计（超级管理员）；否则只统计这些项目下的记录，
    `project_id` 为空的记录不对普通项目用户计数（未归属数据默认不开放）。
    """
    stmt = select(
        InfoCapabilityRecords.category, InfoCapabilityRecords.status, func.count()
    ).group_by(InfoCapabilityRecords.category, InfoCapabilityRecords.status)
    if campaign_ids is not None:
        stmt = stmt.where(InfoCapabilityRecords.project_id.in_(campaign_ids))
    rows = db.execute(stmt).all()
    counts: Dict[str, Dict[str, int]] = {}
    for category, status, total in rows:
        counts.setdefault(category, {})[status or "IDENTIFIED"] = int(total)
    return counts


def _derive_status(source_probe: List[Dict[str, Any]], by_status: Dict[str, int]) -> Dict[str, Any]:
    """能力状态现场推导：表不存在=未开发；表在但无记录=已预留；有记录=按最新结果。"""
    total = sum(by_status.values())
    result_status: Optional[str] = None
    if total:
        for candidate in ("ACQUIRED", "NEEDS_REVIEW", "IDENTIFIED", "NOT_FOUND", "FAILED"):
            if by_status.get(candidate):
                result_status = candidate
                break
    any_table = any(item["exists"] for item in source_probe)
    if total:
        capability = "CONNECTED"
        capability_reason = f"已有 {total} 条该类真实记录写入统一记录表"
    elif any_table:
        capability = "RESERVED"
        capability_reason = "声明数据来源的表已存在，但该类还没有任何真实记录"
    else:
        capability = "NOT_DEVELOPED"
        capability_reason = "既没有该类记录表，也没有可用的数据来源表"
    return {
        "capability_status": capability,
        "capability_status_label": STATUS_LABEL[capability],
        "capability_reason": capability_reason,
        "result_status": result_status,
        "result_status_label": STATUS_LABEL.get(result_status) if result_status else None,
        "records_total": total,
    }


def category_view(
    db: Session,
    category: Dict[str, Any],
    counts: Optional[Dict[str, Dict[str, int]]] = None,
    campaign_ids: Optional[Set[str]] = None,
    include_global_counts: bool = True,
) -> Dict[str, Any]:
    counts = counts if counts is not None else record_counts(db, campaign_ids)
    by_status = counts.get(category["key"], {})
    sources = probe_sources(db, category, include_global_counts=include_global_counts)
    derived = _derive_status(sources, by_status)
    return {
        "key": category["key"],
        "code": category["code"],
        "name": category["name"],
        "purpose": category["purpose"],
        "sensitivity": category["sensitivity"],
        "sensitivity_label": SENSITIVITY.get(category["sensitivity"], category["sensitivity"]),
        "high_sensitivity": category["key"] in HIGH_SENSITIVITY_CATEGORIES,
        "fields": category["fields"],
        "field_count": len(category["fields"]),
        "sources": sources,
        "authorization": category["authorization"],
        "retention": category["retention"],
        "blockers": category["blockers"],
        "next_step": category["next_step"],
        # 跨平台软件档案（只有 I09 声明）：三个平台共用一套字段，不建三套模块
        "platform_profiles": category.get("platform_profiles", []),
        "counts_by_status": {code: int(by_status.get(code, 0)) for code in RESULT_STATUSES},
        "capability_status": derived["capability_status"],
        "capability_status_label": derived["capability_status_label"],
        "capability_reason": derived["capability_reason"],
        "result_status": derived["result_status"],
        "result_status_label": derived["result_status_label"],
        "records_total": derived["records_total"],
    }


def build_overview(db: Session, campaign_ids: Optional[Set[str]] = None) -> Dict[str, Any]:
    """能力总览。记录数按项目范围统计；普通项目用户看不到来源表的全库行数。"""
    counts = record_counts(db, campaign_ids)
    include_global = campaign_ids is None
    items = [
        category_view(db, category, counts, include_global_counts=include_global)
        for category in CATEGORIES
    ]
    by_capability: Dict[str, int] = {}
    for item in items:
        by_capability[item["capability_status"]] = by_capability.get(item["capability_status"], 0) + 1
    records_total = sum(item["records_total"] for item in items)
    result_totals = {code: 0 for code in RESULT_STATUSES}
    for by_status in counts.values():
        for code, total in by_status.items():
            if code in result_totals:
                result_totals[code] += int(total)
    return {
        "categories_total": len(items),
        "fields_total": sum(item["field_count"] for item in items),
        "by_capability_status": by_capability,
        "by_capability_status_label": {k: STATUS_LABEL[k] for k in by_capability},
        "by_result_status": result_totals,
        "by_result_status_label": {k: STATUS_LABEL[k] for k in result_totals},
        "records_total": records_total,
        "high_sensitivity_total": sum(1 for item in items if item["high_sensitivity"]),
        "categories": items,
        "taxonomy": STATUS_TAXONOMY,
        "source_types": [{"code": k, "label": v} for k, v in SOURCE_TYPES.items()],
        "sensitivity_scale": [{"code": k, "label": v} for k, v in SENSITIVITY.items()],
        "review_status_scale": [{"code": k, "label": v} for k, v in REVIEW_STATUS.items()],
        "note": "本页只展示能力规划与结构：没有任何采集器在运行，因此 12 类都不会出现真实数据；已预留表示结构就位、数据来源未接入。",
        "generated_at": _now().isoformat(),
    }


def get_category(
    db: Session, key: str, campaign_ids: Optional[Set[str]] = None
) -> Optional[Dict[str, Any]]:
    category = CATEGORY_BY_KEY.get(key)
    if not category:
        return None
    view = category_view(
        db, category, campaign_ids=campaign_ids, include_global_counts=campaign_ids is None
    )
    view["sample_structure"] = {
        "note": "结构示例：只有字段位，没有任何数据；采集能力实现后同一位置显示真实记录",
        "record_ref": None,
        "category": category["key"],
        "category_label": category["name"],
        "title": None,
        "source_type": None,
        "status": None,
        "sensitivity": category["sensitivity"],
        "fields": {field["key"]: None for field in category["fields"]},
        "management_fields": [
            "来源设备 / 目标 / 项目 / 执行任务",
            "授权范围与审批单号",
            "数据来源：真实 / 合成样本 / 脱敏",
            "获取时间与执行状态",
            "敏感程度与风险等级",
            "是否保存、保存位置与留存期限",
            "证据编号与关联报告",
            "管理员审核结论（允许留存 / 拒绝留存）",
        ],
    }
    view["records"] = list_records(db, category=key, campaign_ids=campaign_ids)
    return view


def record_to_dict(record: InfoCapabilityRecords) -> Dict[str, Any]:
    category = CATEGORY_BY_KEY.get(record.category, {})
    return {
        "record_ref": record.record_ref,
        "category": record.category,
        "category_name": category.get("name", record.category),
        "category_code": category.get("code"),
        "sub_type": record.sub_type,
        "title": record.title,
        "source_type": record.source_type,
        "source_type_label": SOURCE_TYPES.get(record.source_type, record.source_type),
        "source_label": record.source_label,
        "summary": record.summary,
        "payload": record.payload or {},
        "status": record.status,
        "status_label": STATUS_LABEL.get(record.status, record.status),
        "sensitivity": record.sensitivity,
        "sensitivity_label": SENSITIVITY.get(record.sensitivity, record.sensitivity),
        "risk_level": record.risk_level,
        "target_ref": record.target_ref,
        "project_id": record.project_id,
        "task_id": record.task_id,
        "device_ref": record.device_ref,
        "tool_key": record.tool_key,
        "authorization_ref": record.authorization_ref,
        "approval_ref": record.approval_ref,
        "is_stored": record.is_stored,
        "storage_location": record.storage_location,
        "retention_until": record.retention_until.isoformat() if record.retention_until else None,
        "evidence_id": record.evidence_id,
        "review_status": record.review_status,
        "review_status_label": REVIEW_STATUS.get(record.review_status, record.review_status),
        "reviewed_by": record.reviewed_by,
        "reviewed_at": record.reviewed_at.isoformat() if record.reviewed_at else None,
        "review_note": record.review_note,
        "discovered_at": record.discovered_at.isoformat() if record.discovered_at else None,
        "created_at": record.created_at.isoformat() if record.created_at else None,
    }


def list_records(
    db: Session,
    category: Optional[str] = None,
    limit: int = 50,
    campaign_ids: Optional[Set[str]] = None,
) -> List[Dict[str, Any]]:
    stmt = select(InfoCapabilityRecords).order_by(InfoCapabilityRecords.created_at.desc())
    if category:
        stmt = stmt.where(InfoCapabilityRecords.category == category)
    if campaign_ids is not None:
        # 未归属项目的记录默认不对普通项目用户开放
        stmt = stmt.where(InfoCapabilityRecords.project_id.in_(campaign_ids))
    stmt = stmt.limit(max(1, min(limit, 200)))
    return [record_to_dict(row) for row in db.execute(stmt).scalars().all()]
