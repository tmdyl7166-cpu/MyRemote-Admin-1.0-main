"""attack tool catalog + natural-language capability fields + analysis runs

Revision ID: 0014_attack_tools_and_plans
Revises: 0013_operation_modes
Create Date: 2026-12-24

变更内容（攻方工具目录 + 方案分析执行）：
- capability_catalog 增加自然语言字段（plain_purpose / plain_results / requires_tools / plan_hint）
  与进程内探针字段 probe_key；新增 5 条真实可执行的侦察能力（DNS / TLS 证书 / 安全响应头 /
  策略文件 / 轻量端口面），并把原先 planned 的端口面能力升级为真实探针；
- attack_tools        攻方/防御/靶场/逆向 工具台账（真实探测本机是否安装，不猜）；
- analysis_runs       “输入目标 → 方案分析 → 执行 → 结果”的运行记录（保存方案快照与逐步结果）。

升级幂等：列/表已存在则跳过；种子按 tool_key 插入；自然语言字段按 capability_key 更新。
降级：删表删列（先删索引）。
"""
import json

import sqlalchemy as sa
from alembic import op

revision = "0014_attack_tools_and_plans"
down_revision = "0013_operation_modes"
branch_labels = None
depends_on = None

CAPABILITY_NEW_COLUMNS = (
    ("plain_purpose", sa.Text(), True),
    ("plain_results", sa.Text(), True),
    ("requires_tools", sa.JSON(), True),
    ("plan_hint", sa.Text(), True),
    ("probe_key", sa.String(length=60), True),
)

NEW_INDEXES = (
    ("ix_attack_tools_tool_key", "attack_tools", ["tool_key"]),
    ("ix_attack_tools_group_key", "attack_tools", ["group_key"]),
    ("ix_attack_tools_status", "attack_tools", ["status"]),
    ("ix_analysis_runs_run_id", "analysis_runs", ["run_id"]),
    ("ix_analysis_runs_status", "analysis_runs", ["status"]),
    ("ix_analysis_runs_created_at", "analysis_runs", ["created_at"]),
)


def _tables() -> set:
    return set(sa.inspect(op.get_bind()).get_table_names())


def _columns(table: str) -> set:
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)}


def upgrade() -> None:
    existing = _tables()

    # ---------- 1. capability_catalog 自然语言字段 ----------
    if "capability_catalog" in existing:
        have = _columns("capability_catalog")
        for name, type_, nullable in CAPABILITY_NEW_COLUMNS:
            if name not in have:
                op.add_column("capability_catalog", sa.Column(name, type_, nullable=nullable))

    # ---------- 2. attack_tools ----------
    if "attack_tools" not in existing:
        op.create_table(
            "attack_tools",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("tool_key", sa.String(length=60), nullable=False),
            sa.Column("name", sa.String(), nullable=False),
            sa.Column("group_key", sa.String(length=30), nullable=False),
            sa.Column("phase", sa.String(length=40), nullable=False),
            sa.Column("plain_purpose", sa.Text(), nullable=True),
            sa.Column("plain_results", sa.Text(), nullable=True),
            sa.Column("binary_candidates", sa.JSON(), nullable=True),
            sa.Column("exec_mode", sa.String(length=20), nullable=False, server_default="cli"),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="not_installed"),
            sa.Column("detected_path", sa.String(), nullable=True),
            sa.Column("detected_version", sa.String(length=120), nullable=True),
            sa.Column("probe_command", sa.String(), nullable=True),
            sa.Column("last_probe_at", sa.DateTime(), nullable=True),
            sa.Column("safety_note", sa.Text(), nullable=True),
            sa.Column("doc_source", sa.String(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
        )

    # ---------- 3. analysis_runs ----------
    if "analysis_runs" not in existing:
        op.create_table(
            "analysis_runs",
            sa.Column("id", sa.String(), primary_key=True),
            sa.Column("run_id", sa.String(length=50), nullable=False),
            sa.Column("input_type", sa.String(length=20), nullable=False),
            sa.Column("input_value", sa.String(length=500), nullable=False),
            sa.Column("environment_id", sa.String(), nullable=True),
            sa.Column("environment_ref", sa.String(length=50), nullable=True),
            sa.Column("operation_mode", sa.String(length=4), nullable=True),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="PLANNED"),
            sa.Column("plan", sa.JSON(), nullable=True),
            sa.Column("results", sa.JSON(), nullable=True),
            sa.Column("summary", sa.Text(), nullable=True),
            sa.Column("step_total", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("step_executed", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("step_blocked", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("created_by", sa.String(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("finished_at", sa.DateTime(), nullable=True),
        )

    current_indexes = {i["name"] for i in sa.inspect(op.get_bind()).get_indexes("attack_tools")} if "attack_tools" in existing else set()
    for name, table, cols in NEW_INDEXES:
        if table in _tables() and name not in current_indexes:
            try:
                op.create_index(name, table, cols)
            except sa.exc.OperationalError:
                pass  # 并发/重复创建时忽略

    # ---------- 4. 能力自然语言描述（按 capability_key 更新，幂等） ----------
    cap_text = [
        ("web.http_baseline", "打开目标的网页入口，看它是否正常应答、返回什么状态",
         "网页是否可达、HTTP 状态码、页面首屏内容（最多 200 字）",
         None, "第一步：先确认目标活着，再谈其他检查"),
        ("identity.authz_matrix", "用登记好的测试账号试试能不能看到别人的数据（水平/垂直越权检查）",
         "哪些接口越权可访问、哪些被正确拦截、每条的请求与响应摘要",
         None, "有登录接口时补充：验证权限边界是否真的生效"),
        ("data.integrity_probe", "向隔离接收端发一条带标记的合成数据，核对收到的内容是否一致",
         "发送与接收的哈希是否一致、耗时、差异位置",
         None, "有数据接收端时补充：验证数据链路是否被篡改"),
        ("network.port_surface", "对授权目标做一次轻量 TCP 探测，看哪些常见端口是开着的",
         "开放端口列表、每个端口的连接耗时、关闭端口的失败原因；不等同于 Nmap 全端口扫描",
         None, "第二步：先看服务面（仅单个 IP，网段级需要 Nmap）"),
        ("recon.dns_profile", "查这个域名解析到哪些地址、有没有反向解析记录",
         "A/AAAA 地址列表、反向解析主机名、解析失败原因",
         None, "第一步：先把域名落到具体 IP 上"),
        ("recon.tls_certificate", "和目标的 443 端口握手一次，看证书是谁签的、什么时候到期、覆盖哪些域名",
         "证书主体、签发者、有效期、SAN 域名列表、TLS 版本",
         None, "第二步：证书信息能暴露真实资产与过期风险"),
        ("web.http_security_headers", "看网页响应头里有没有基础安全设置（防点击劫持、内容安全策略等）",
         "缺失的安全响应头清单、已设置的值、服务器指纹",
         None, "第三步：低风险、只读，适合日常巡检"),
        ("web.policy_files", "看站点有没有公开的 robots.txt 与 security.txt（安全联系方式）",
         "两个文件是否存在、大小、前几行内容",
         None, "第三步：只读两个公开文件，用于判断资产规范程度"),
        ("web.asset_enum", "把这个站点上能发现的页面、目录和子域名尽量列出来",
         "发现的路径/子域名清单、每个的响应状态；需要资产测绘工具（httpx / subfinder / ffuf）",
         None, "补充步：资产面越大，后续检查越准"),
        ("data.authorized_crawler", "在授权范围内按规则抓取站点内容，看有没有敏感信息被公开",
         "抓取的页面数量、命中的敏感信息类型与位置（内容脱敏展示）",
         None, "有内容型站点时补充：验证是否误公开内部信息"),
        ("mobile.android_app_static", "对上传的安卓安装包做静态检查，看它申请了什么权限、有没有风险点",
         "权限清单、组件暴露情况、硬编码敏感信息位置提示、签名信息",
         None, "有 APK 时使用：只做静态解析，不安装不运行"),
        ("mobile.ios_device_check", "对已授权的 iOS 应用或描述文件做静态核对",
         "描述文件条目、权限项、签名来源与有效期",
         None, "有 iOS 包或描述文件时使用"),
        ("malware.behavior_sim", "在隔离环境里跑样本，观察它到底做了什么（行为仿真）",
         "进程、文件、注册表、网络行为序列与落点；只记录不接触真实业务网络",
         None, "有样本且已有隔离环境时使用"),
        ("vuln.public_threat_template", "拿公开威胁情报模板对目标做无害化特征匹配，看是否存在已知问题",
         "命中的模板清单、匹配位置与证据；只做版本/特征匹配，不做漏洞利用",
         None, "资产指纹清楚后补充：把结果与真实版本对齐"),
        ("chain.orchestration", "把多个检查步骤串成一条受控链路，按依赖顺序自动推进",
         "链路顺序、每一步的结论与整体成败、失败点在哪一步",
         None, "多步组合时使用：先跑通单步再串联"),
    ]
    for key, purpose, results, tools, hint in cap_text:
        op.execute(
            sa.text(
                "UPDATE capability_catalog SET plain_purpose = :p, plain_results = :r, plan_hint = :h "
                "WHERE capability_key = :k"
            ).bindparams(p=purpose, r=results, h=hint, k=key)
        )

    # ---------- 5. 新增 4 条真实探针能力 + 把端口面升级为真实探针 ----------
    probe_caps = [
        ("recon.dns_profile", "域名解析体检", "network", "recon", "static_check", "low", "dns_profile",
         "查这个域名解析到哪些地址、有没有反向解析记录",
         "A/AAAA 地址列表、反向解析主机名、解析失败原因",
         "先把域名落到具体 IP 上"),
        ("recon.tls_certificate", "证书与加密配置检查", "web", "recon", "static_check", "low", "tls_certificate",
         "和目标 443 端口握手一次，看证书签发者、有效期与覆盖域名",
         "证书主体、签发者、有效期、SAN 域名、TLS 版本",
         "证书信息能暴露真实资产与过期风险"),
        ("web.http_security_headers", "网页安全响应头体检", "web", "recon", "static_check", "low", "http_security_headers",
         "看网页响应头里有没有基础安全设置",
         "缺失的安全响应头清单、已设置的值、服务器指纹",
         "低风险只读，适合日常巡检"),
        ("web.policy_files", "公开策略文件检查", "web", "recon", "static_check", "low", "policy_files",
         "看站点有没有公开的 robots.txt 与 security.txt",
         "两个文件是否存在、大小、前几行内容",
         "只读两个公开文件，用于判断资产规范程度"),
    ]
    for key, name, cat, stage, kind, risk, probe, purpose, results, hint in probe_caps:
        op.execute(
            sa.text(
                "INSERT INTO capability_catalog "
                "(id, capability_key, name, category, attack_stage, kind, risk_level, runner_key, status, description, "
                " requires_authorization, plain_purpose, plain_results, plan_hint, probe_key, created_at) "
                "SELECT :id, :key, :name, :cat, :stage, :kind, :risk, NULL, 'available', :desc, 1, :p, :r, :h, :probe, CURRENT_TIMESTAMP "
                "WHERE NOT EXISTS (SELECT 1 FROM capability_catalog WHERE capability_key = :key)"
            ).bindparams(
                id=f"cap-{key}", key=key, name=name, cat=cat, stage=stage, kind=kind, risk=risk,
                desc=purpose, p=purpose, r=results, h=hint, probe=probe,
            )
        )

    op.execute(
        sa.text(
            "UPDATE capability_catalog SET status = 'available', probe_key = 'port_surface', "
            "plain_purpose = :p, plain_results = :r, plan_hint = :h WHERE capability_key = 'network.port_surface'"
        ).bindparams(
            p="对授权目标做一次轻量 TCP 探测，看哪些常见端口是开着的",
            r="开放端口列表、每个端口的连接耗时、关闭端口的失败原因；不等同于 Nmap 全端口扫描",
            h="先看服务面（仅单个 IP，网段级需要 Nmap）",
        )
    )

    # ---------- 6. 工具台账种子（真实探测状态由服务刷新，初始一律 not_installed） ----------
    tools = _tool_seed()
    for item in tools:
        candidates = _BINARIES.get(item["key"], [item["key"]])
        op.execute(
            sa.text(
                "INSERT INTO attack_tools "
                "(id, tool_key, name, group_key, phase, plain_purpose, plain_results, binary_candidates, exec_mode, "
                " status, safety_note, doc_source, created_at) "
                "SELECT :id, :key, :name, :group, :phase, :purpose, :results, :bins, :mode, 'not_installed', :note, :src, CURRENT_TIMESTAMP "
                "WHERE NOT EXISTS (SELECT 1 FROM attack_tools WHERE tool_key = :key)"
            ).bindparams(
                id=f"tool-{item['key']}", key=item["key"], name=item["name"], group=item["group"],
                phase=item["phase"], purpose=item["purpose"], results=item["results"],
                bins=json.dumps(candidates, ensure_ascii=False), mode=item["mode"],
                note=item["note"], src=item["source"],
            )
        )


# 可执行文件候选名（Windows/Linux 都可能出现）；探测时逐个 `shutil.which`
_BINARIES = {
    "nmap": ["nmap"],
    "masscan": ["masscan"],
    "naabu": ["naabu"],
    "httpx": ["httpx"],
    "subfinder": ["subfinder"],
    "gobuster": ["gobuster"],
    "ffuf": ["ffuf"],
    "zaproxy": ["zaproxy", "zap.sh", "zap.bat", "zap"],
    "nuclei": ["nuclei"],
    "sqlmap": ["sqlmap", "sqlmap.py"],
    "hydra": ["hydra"],
    "netexec": ["netexec", "nxc", "crackmapexec", "cme"],
    "impacket": ["impacket-smbserver", "impacket-psexec"],
    "metasploit": ["msfconsole"],
    "sliver": ["sliver-server", "sliver-client"],
    "caldera": ["caldera"],
    "atomic_red_team": ["Invoke-AtomicRedTeam", "atomic-red-team"],
    "bloodhound": ["bloodhound"],
    "linpeas": ["linpeas.sh", "winPEASx64.exe"],
    "mimikatz": ["mimikatz.exe"],
    "ghidra": ["analyzeHeadless", "ghidraRun"],
    "jadx": ["jadx", "jadx.bat"],
    "frida": ["frida"],
    "wazuh": ["wazuh-agent", "wazuh-agentd"],
    "zeek": ["zeek"],
    "wireshark": ["tshark", "wireshark"],
    "docker": ["docker"],
    "juice_shop": ["docker"],
    "webgoat": ["docker"],
    "python": ["python", "python3", "py"],
    "nodejs": ["node", "nodejs"],
    "git": ["git"],
}


def _tool_seed():
    """工具台账种子：内容取自 docs/工具 的四份文档，按五组归类，全部中文自然语言描述。"""
    return [
        # 攻方：侦察
        dict(key="nmap", name="Nmap", group="offense", phase="侦察", mode="cli",
             purpose="扫一遍目标网段或主机，看哪些端口开着、跑的是什么服务",
             results="开放端口、服务与版本、操作系统猜测、扫描耗时",
             note="仅限已登记的授权网段；不做隐蔽扫描与规避检测", source="红方工具1.md"),
        dict(key="masscan", name="Masscan", group="offense", phase="侦察", mode="cli",
             purpose="大范围内快速找开放端口（比 Nmap 快，细节少）",
             results="IP:端口列表、速率统计",
             note="高发包率会冲击网络，只在隔离靶场使用", source="红方工具1.md"),
        dict(key="naabu", name="Naabu", group="offense", phase="侦察", mode="cli",
             purpose="快速端口探测，常与 httpx 串起来做资产测绘",
             results="开放端口清单（JSON）",
             note="仅授权目标", source="红方工具1.md"),
        dict(key="httpx", name="Httpx", group="offense", phase="侦察", mode="cli",
             purpose="确认哪些端口真的是网站，并识别技术栈",
             results="URL、状态码、标题、中间件与框架指纹",
             note="只读请求", source="红方工具1.md"),
        dict(key="subfinder", name="Subfinder", group="offense", phase="侦察", mode="cli",
             purpose="从公开来源收集某个根域名下的子域名",
             results="子域名列表与来源",
             note="只做公开来源聚合，不爆破", source="红方工具1.md"),
        dict(key="gobuster", name="Gobuster", group="offense", phase="侦察", mode="cli",
             purpose="按字典猜站点上的目录与文件（如后台路径、备份文件）",
             results="存在的路径、状态码、长度",
             note="会产生大量请求，只在靶场或明确授权窗口内使用", source="红方工具1.md"),
        dict(key="ffuf", name="FFuf", group="offense", phase="侦察", mode="cli",
             purpose="高速目录/参数枚举，找隐藏接口",
             results="命中路径、状态码、响应长度",
             note="必须限速，避免把目标打挂", source="红方工具1.md"),
        dict(key="zaproxy", name="OWASP ZAP", group="offense", phase="突破", mode="api",
             purpose="对网站做自动化安全检查（配置、常见 Web 问题）",
             results="告警列表、风险等级、请求响应证据、扫描报告",
             note="仅授权站点；默认被动模式", source="红方工具1.md"),
        # 攻方：突破
        dict(key="nuclei", name="Nuclei", group="offense", phase="突破", mode="cli",
             purpose="按模板逐条验证已知漏洞是否存在（只验证、不利用）",
             results="命中的模板 ID、严重级别、匹配位置",
             note="只跑验证型模板，不跑利用链", source="红方工具1.md"),
        dict(key="sqlmap", name="SQLmap", group="offense", phase="突破", mode="cli",
             purpose="检测注入点是否可被利用（默认只做检测）",
             results="注入点、数据库类型、可读表结构（受控）",
             note="禁止 dump 真实业务数据；仅靶场", source="红方工具1.md"),
        dict(key="hydra", name="Hydra", group="offense", phase="突破", mode="cli",
             purpose="用字典试登录，检查弱口令风险",
             results="命中账号、尝试次数、锁定告警",
             note="仅在隔离靶场与专用测试账号上；平台不采集真实凭据", source="红方工具1.md"),
        dict(key="netexec", name="NetExec (CrackMapExec)", group="offense", phase="纵深", mode="cli",
             purpose="在测试域环境里枚举共享、会话与可达主机",
             results="可达主机、共享列表、协议握手结果",
             note="仅测试域与测试账号", source="红方工具1.md"),
        dict(key="impacket", name="Impacket", group="offense", phase="纵深", mode="cli",
             purpose="用 Python 模拟 SMB/WMI 等协议交互，验证横向移动是否被拦住",
             results="协议交互结果、被拦截位置、耗时",
             note="只在隔离网络；不搬运真实凭据", source="红方工具1.md"),
        dict(key="metasploit", name="Metasploit Framework", group="offense", phase="控制", mode="rpc",
             purpose="在靶场里验证漏洞可利用性（受控 exploit）",
             results="会话状态、利用是否成功、回连地址",
             note="仅隔离靶场；禁止外网真实目标", source="红方工具1.md"),
        dict(key="sliver", name="Sliver", group="offense", phase="控制", mode="rpc",
             purpose="模拟 C2 通信，验证出口检测与阻断是否生效",
             results="心跳间隔、连接是否被拦、被哪一跳拦下",
             note="仅隔离靶场，implant 不落生产", source="红方工具1.md"),
        dict(key="caldera", name="MITRE CALDERA", group="offense", phase="BAS", mode="api",
             purpose="按 ATT&CK 战术自动编排一组无害动作，测防御能不能看见",
             results="每个动作的检测/拦截/未知状态、防御侧事件关联",
             note="需配套 Agent；只在实验室", source="红方工具1.md"),
        dict(key="atomic_red_team", name="Atomic Red Team", group="offense", phase="BAS", mode="agent",
             purpose="执行原子级测试动作（如改启动项），验证终端防护是否告警",
             results="动作是否执行、是否被拦截、防御侧是否产生事件",
             note="动作必须可回滚；仅测试机", source="红方工具1.md"),
        dict(key="bloodhound", name="BloodHound", group="offense", phase="纵深", mode="manual",
             purpose="把测试域里的账号与权限关系画成图，找最短攻击路径",
             results="权限关系图、可达路径",
             note="仅测试域数据", source="红方工具1.md"),
        dict(key="linpeas", name="LinPEAS / WinPEAS", group="offense", phase="纵深", mode="agent",
             purpose="在测试主机上枚举可能被提权的配置问题",
             results="可疑配置清单、可能提权路径",
             note="只读枚举；不上传任何数据", source="红方工具1.md"),
        dict(key="mimikatz", name="Mimikatz", group="offense", phase="纵深", mode="manual",
             purpose="演示凭据窃取的风险原理（仅演示，不采集真实凭据）",
             results="演示结论（不保存任何凭据值）",
             note="平台禁止在本机执行；只能在一次性靶场演示且不落任何凭据", source="红方工具1.md"),
        # 逆向
        dict(key="ghidra", name="Ghidra", group="reverse", phase="逆向", mode="cli",
             purpose="把二进制反编译成可读的伪代码，看它到底做了什么",
             results="函数列表、伪代码、字符串与导入表",
             note="离线分析样本", source="红方真实工具.md"),
        dict(key="jadx", name="JADX", group="reverse", phase="逆向", mode="cli",
             purpose="把 Android 安装包还原成 Java 源码",
             results="源码目录、硬编码密钥、危险 API 调用",
             note="仅分析自有或授权样本", source="红方真实工具.md"),
        dict(key="frida", name="Frida", group="reverse", phase="逆向", mode="cli",
             purpose="在运行时 Hook 关键函数，看加密与签名怎么算出来的",
             results="调用栈、入参出参、密钥派生过程",
             note="仅在测试设备", source="红方真实工具.md"),
        # 防御
        dict(key="wazuh", name="Wazuh", group="defense", phase="防御", mode="api",
             purpose="接收主机与文件完整性告警，用来判断我们的测试动作有没有被看见",
             results="告警列表、规则 ID、时间线、与攻方任务的关联结果",
             note="只做检测与记录，不主动阻断生产", source="红方工具3.md"),
        dict(key="zeek", name="Zeek", group="defense", phase="防御", mode="cli",
             purpose="记录网络会话，事后看有没有异常连接",
             results="连接日志、DNS/HTTP 会话摘要",
             note="旁路流量分析", source="红方工具3.md"),
        dict(key="wireshark", name="Wireshark / tshark", group="defense", phase="防御", mode="cli",
             purpose="抓包看测试流量的真实样貌",
             results="pcap 文件、会话摘要",
             note="仅在实验网络抓包", source="红方真实工具.md"),
        # 靶场
        dict(key="docker", name="Docker Desktop / Engine", group="lab", phase="靶场", mode="cli",
             purpose="起一次性靶场容器，用完即销毁，作为 L3 超限模式的可销毁后端",
             results="容器状态、快照与恢复验证结果",
             note="靶场必须独立网络，不与办公网互通", source="红方工具3.md"),
        dict(key="juice_shop", name="OWASP Juice Shop", group="lab", phase="靶场", mode="cli",
             purpose="一个故意留洞的网站，用来验证我们的检测能力",
             results="靶场可访问性、可复现的漏洞场景",
             note="仅容器内", source="红方工具3.md"),
        dict(key="webgoat", name="OWASP WebGoat", group="lab", phase="靶场", mode="cli",
             purpose="另一套教学靶场，覆盖更多 Web 漏洞类型",
             results="课程场景列表、可执行验证项",
             note="仅容器内", source="红方工具3.md"),
        # 基础
        dict(key="python", name="Python", group="base", phase="基础", mode="cli",
             purpose="后端、探针与适配器的运行环境",
             results="版本号",
             note="项目自带虚拟环境", source="工具链盘点"),
        dict(key="nodejs", name="Node.js", group="base", phase="基础", mode="cli",
             purpose="前端构建与开发服务器",
             results="版本号",
             note="", source="工具链盘点"),
        dict(key="git", name="Git", group="base", phase="基础", mode="cli",
             purpose="版本管理与回滚",
             results="版本号、仓库状态",
             note="仓库尚未初始化 git", source="工具链盘点"),
    ]


def downgrade() -> None:
    existing = _tables()
    for name, table, _cols in reversed(NEW_INDEXES):
        if table in existing and name in {i["name"] for i in sa.inspect(op.get_bind()).get_indexes(table)}:
            op.drop_index(name, table_name=table)
    if "analysis_runs" in existing:
        op.drop_table("analysis_runs")
    if "attack_tools" in existing:
        op.drop_table("attack_tools")
    if "capability_catalog" in existing:
        have = _columns("capability_catalog")
        for name, _type, _nullable in reversed(CAPABILITY_NEW_COLUMNS):
            if name in have:
                op.drop_column("capability_catalog", name)
