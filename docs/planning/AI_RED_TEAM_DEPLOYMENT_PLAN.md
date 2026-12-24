# AI Red Team Automation Platform - 部署实施计划

## 项目概述
基于您的架构设计，部署AI Red Team Automation Platform，一个用于安全攻防验证的AI驱动平台。本计划侧重于先行部署攻击方核心能力，确保权限边界安全独立。

## 1. 目录结构初始化

### 1.1 创建项目根目录结构
- AI-RedTeam-Platform/
  - frontend/
  - backend/
  - ai-engine/
  - tool-engine/
  - evidence-engine/
  - sandbox/
  - database/
  - docker/
  - config/

### 1.2 快速启动目录创建
```bash
mkdir -p AI-RedTeam-Platform/{frontend/{dashboard,agent-center,intelligence,tool-registry,campaigns,evidence,reports}, \
           backend/{api,device-manager,license-manager,intelligence-service,campaign-manager,audit-service}, \
           ai-engine/{agents/{defense-analyst,test-planner,validation-optimizer},workflows,memory,model-provider}, \
           tool-engine/{registry,mcp-connectors,android-adapter,ios-adapter,windows-adapter}, \
           evidence-engine/{event-collector,hash-verifier,network-auditor,report-generator}, \
           sandbox/{android,ios,windows}, \
           database/, docker/, config/
```
---
## 2. 核心模块基础部署

### 2.1 数据库服务配置 (PostgreSQL)
- 创建数据库: `ai_red_team`
- 启动服务: `service postgresql start`

### 2.2 Redis 任务队列配置
- 启动 Redis: `redis-server --daemonize yes`
- 配置内存: `redis-cli CONFIG SET maxmemory 512mb`

### 2.3 Docker 环境隔离基础
- 构建基础沙箱镜像
- 创建非root用户运行环境

## 3. AI Agent 实施方案

### 3.1 三角色分工

#### AI 1：防御分析员
- 分析防御软件版本更新
- 阅读更新日志和检测规则变化
- 对比不同版本检测能力差异
- 读取历史安全告警
- 识别测试行为覆盖缺口
- 生成优化建议

#### AI 2：测试规划员
- 发现测试覆盖缺口
- 选择经过审核的测试场景
- 生成新的测试计划
- 匹配对应的测试工具
- 检查设备授权和测试范围

#### AI 3：验证优化员
- 分析漏报、误报情况
- 检查证据完整度
- 版本变化分析
- 生成测试用例改进建议
- 优化验证流程

### 3.2 LangGraph 工作流实现

```python
from langgraph.graph import StateGraph, END
import json

# 工作流状态定义
workflow_state = {
    "defense_intelligence": None,
    "coverage_analysis": None,
    "test_plan": None,
    "execution_results": None,
    "optimization_analysis": None,
    "current_phase": "initial",
    "target_platform": None,
    "current_version": None,
    "new_version": None
}

def defense_analysis_node(state):
    """AI 1：防御分析节点"""
    # 获取防御方更新信息
    api_client = state.get("api_client")
    if api_client and state["current_version"] and state["new_version"]:
        updates = api_client.get_version_diff(
            state["current_version"], 
            state["new_version"]
        )
        state["defense_intelligence"] = updates
    state["current_phase"] = "defense_analysis_complete"
    return state

def gap_identification_node(state):
    """AI 2：覆盖缺口识别节点"""
    analyzer = state.get("defense_analyst")
    if analyzer and state["defense_intelligence"]:
        gaps = analyzer.identify_coverage_gaps(
            state["defense_intelligence"].get("added_rules", []),
            state["defense_intelligence"].get("removed_rules", [])
        )
        state["coverage_analysis"] = {
            "coverage_gaps": gaps,
            "priority_scores": analyzer.calculate_priority(gaps),
            "suggestions": analyzer.generate_suggestions(gaps)
        }
    state["current_phase"] = "gaps_identified"
    return state

def test_planning_node(state):
    """AI 2：测试计划生成节点"""
    planner = state.get("test_planner")
    coverage = state.get("coverage_analysis")
    platform = state.get("target_platform")
    
    if planner and coverage and platform:
        plan = planner.generate_test_plan(coverage, platform)
        state["test_plan"] = plan
        # 按优先级排序
        plan.sort(key=lambda x: x.get("priority", 0), reverse=True)
    state["current_phase"] = "test_plan_generated"
    return state

def task_execution_node(state):
    """执行测试任务节点"""
    orchestrator = state.get("task_orchestrator")
    test_plan = state.get("test_plan")
    
    if orchestrator and test_plan:
        # 取第一个高优先级任务执行
        next_task = test_plan[0] if test_plan else None
        if next_task:
            results = orchestrator.execute_single_task(next_task)
            state["execution_results"] = {
                "completed_task": next_task["task_id"],
                "results": results,
                "remaining_plan": test_plan[1:]
            }
        else:
            state["execution_results"] = {"status": "no_tasks"}
    state["current_phase"] = "execution_complete"
    return state

def result_optimization_node(state):
    """AI 3：结果分析优化节点"""
    optimizer = state.get("validation_optimizer")
    results = state.get("execution_results", {})
    
    if optimizer and results:
        analysis = optimizer.analyze_results(results)
        state["optimization_analysis"] = analysis
        # 生成下一轮建议
        state["test_plan"] = optimizer.generate_next_plan(analysis)
    state["current_phase"] = "optimization_complete"
    return state

# 构建LangGraph工作流
workflow = StateGraph(workflow_state)

# 添加节点
workflow.add_node("defense_analysis", defense_analysis_node)
workflow.add_node("gap_identification", gap_identification_node)
workflow.add_node("test_planning", test_planning_node)
workflow.add_node("task_execution", task_execution_node)
workflow.add_node("result_optimization", result_optimization_node)

# 设置入口和流转
workflow.set_entry_point("defense_analysis")
workflow.add_edge("defense_analysis", "gap_identification")
workflow.add_edge("gap_identification", "test_planning")
workflow.add_edge("test_planning", "task_execution")
workflow.add_edge("task_execution", "result_optimization")
workflow.add_edge("result_optimization", END)

app = workflow.compile()
```
```

### 3.3 AI调用逻辑流程图

```
[开始] → [防御分析] → [识别缺口] → [生成计划] → [执行任务] → [分析结果] → [生成建议] → [结束]
     ↑                                                                     |
     └──────────────────────────────────────────────────────────────────────┘
                   (可在任何阶段人工介入审批)
```### 3.3 AI调用逻辑流程图

```json
[开始] → [防御分析] → [识别缺口] → [生成计划] → [执行任务] → [分析结果] → [生成建议] → [结束]
     ↑                                                                     |
     └──────────────────────────────────────────────────────────────────────┘
                    (可在任何阶段人工介入审批)
```
---
## 4. Tool Registry概览

工具注册中心管理可调用的测试工具，每个工具都有明确的用途、权限、平台和允许执行的测试范围。

**核心原则**：AI任意执行系统命令或自行下载程序。工具注册中心提供统一接口。

**推荐工具分类**：
- 移动安全分析 (MobSF, Frida)
- 系统审计 (Sysmon, Process Monitor)
- 网络分析 (Wireshark)
- 攻击模拟 (Atomic Red Team)
- 漏洞练习 (OWASP Goat)
---
## 5. Test Orchestrator（测试任务调度器）

### 5.1 任务生命周期管理

**创建任务**：接收测试目标 → 检查设备授权 → 检查测试范围 → 读取工具注册表 → 选择已审核工具 → 生成测试任务 → 执行测试 → 收集证据 → 分析结果 → 生成优化建议

**受限任务**：涉及系统配置修改、敏感数据访问或远程控制的任务必须经过人工批准。

### 5.2 运行模式配置

| 模式 | AI功能 | 是否需要人工批准 |
|------|--------|----------------|
| 分析模式 | 读取更新、分析日志、生成建议 | 不需要 |
| 自动验证模式 | 调用审核过的无害测试工具、执行回归测试 | 预先授权后可自动执行 |
| 优化建议模式 | 生成新测试用例、修改测试计划草案 | 发布前需要人工批准 |

**默认模式**：自动验证模式，仅允许执行预先审核、范围明确、可回滚的测试。

### 5.3 自动化运行流程

```text
[接收测试目标]
    ↓
[检查设备授权]
    ↓
[检查测试范围]
    ↓
[读取工具注册表]
    ↓
[选择已审核工具]
    ↓
[生成测试任务]
    ↓
[执行测试（Docker沙箱）]
    ↓
[收集证据]
    ↓
[分析结果]
    ↓
[生成优化建议]
```
```
---
## 6. Evidence Collector（证据收集器）

### 6.1 证据元数据结构

```json
{
  "marker_id": "唯一标识符(如: IMG-CANARY-001)",
  "original_hash": "原始数据SHA256哈希",
  "access_status": "访问状态(attempted/success/blocked)",
  "transfer_status": "传输状态(not_transferred/transferred/received)",
  "received_hash": "接收端哈希",
  "hash_match": "哈希是否匹配",
  "access_timestamp": "访问时间戳",
  "transfer_timestamp": "传输时间戳",
  "source_platform": "源平台",
  "test_program": "测试程序",
  "technique": "测试技术",
  "event_id": "事件编号"
}
```

### 6.2 哈希验证实现

```python
import hashlib

def calculate_file_hash(filepath):
    sha256 = hashlib.sha256()
    with open(filepath, 'rb') as f:
        for chunk in iter(lambda: f.read(8192), b):
            sha256.update(chunk)
    return sha256.hexdigest()

def verify_hash_integrity(original_path, received_path):
    original_hash = calculate_file_hash(original_path)
    received_hash = calculate_file_hash(received_path)
    
    return {
        "original_hash": original_hash,
        "received_hash": received_hash,
        "hash_match": original_hash == received_hash,
        "integrity_score": 100 if original_hash == received_hash else 0
    }
```
```
---
## 7. Platform Adapters（平台适配器）

### 7.1 Android 测试适配器

**适配器组件**：
- 测试程序部署和管理
- 行为事件监控
- 权限请求观察
- 数据接收验证

**关键测试程序**：
- AndroGoat（漏洞练习）
- DIVA（不安全应用练习）
- InsecureBankv2（移动银行测试）
- MobSF（APK分析）
- Frida（运行时观察）
- ADB/Android SDK（系统观测）

**适配器职责**：
- 环境初始化和设备绑定
- 测试程序安装与启动
- 权限监控和拦截记录
- 测试数据收集和哈希计算
- 结果上报和证据打标

### 7.2 iOS 测试适配器

**特殊说明**：iOS情况与Android不同，不适合直接套用APK模式。

**关键测试程序**：
- OWASP iGoat-Swift（iOS漏洞练习）
- DVIA-v2（iOS不安全应用练习）
- MobSF（iOS应用分析）
- MVT（iOS取证检查）
- Xcode Simulator（测试环境）
- Instruments（运行时观察）

**适配器注意**：
- iOS Simulator不能完整模拟实体设备安全机制
- 真实iPhone测试环境仍需考虑
- 注重沙箱隔离和证据完整性

### 7.3 Windows 测试适配器

**关键测试程序**：
- Atomic Red Team（攻击行为模拟）
- MITRE Caldera（行为编排）
- Sysmon（系统事件审计）
- Process Monitor（进程/注册表观察）
- Wireshark（网络通信分析）
- EICAR（杀毒检测链路验证）

**推荐实践**：
- 先使用Atomic Red Team中经过审核的无害测试
- 选择文件访问、计划任务、注册表、进程创建等项目
- Caldera作为后续编排平台，使用专用实验室能力
- 不部署真实窃密木马（钱包、浏览器、短信等）
```
```
---
## 8. Audit & Optimization（审计与优化）

### 8.1 三AI角色工作流

**AI 1：防御分析员**
- 输入：防御版本、规则变化、告警数据、历史测试结果
- 输出：版本差异报告、检测能力分析、覆盖缺口识别、优化建议

**AI 2：测试规划员**
- 输入：覆盖缺口分析、可用测试工具、设备授权状态
- 输出：测试计划、任务分配、工具选择、执行时间表

**AI 3：验证优化员**
- 输入：测试结果、防御事件、证据完整度、版本变化
- 输出：漏报/误报分析、证据完整率、测试用例改进建议、流程优化建议

### 8.2 优化建议示例

```
平台      发现的问题                          AI生成的优化任务
Android   已有覆盖                            执行回归测试
iOS       缺少测试                              创建授权文件访问测试
Windows   证据不完整                            增加独立审计验证
```

### 8.3 持续优化指标

- 测试覆盖率提升
- 检测漏报率降低
- 误报率控制
- 证据完整度提高
- 版本变化响应及时性
```
```
---
## 9. AI工具调用技术栈

| 技术 | 用途 |
|------|------|
| Python | AI Agent和工具调度 |
| FastAPI | 项目后端 API |
| PostgreSQL | 设备、任务、规则和事件数据 |
| Redis | 任务队列与状态缓存 |
| Celery | 后台任务调度 |
| Docker | 隔离工具运行环境 |
| LangGraph | 多步骤 AI Agent 工作流 |
| MCP | AI 与外部工具标准化连接 |
| React / Next.js | 管理后台 |
| Ollama / 云端模型 API | AI 推理 |

**推荐组合**：
- LangGraph：控制多个 AI 角色之间的工作流程
- MCP：让 AI 以统一接口发现和调用已经注册的工具
- Docker：限制工具运行环境，防止工具影响宿主系统
- PostgreSQL：保存每次任务的状态、证据和审计记录

**重要说明**：MCP 只是工具连接机制，不是权限管理机制。权限检查必须在工具服务端独立执行。
```
---
## 10. 最终项目结构

AI-RedTeam-Platform/
│
├── frontend/
│   ├── dashboard/           # 主控制台概览
│   ├── agent-center/        # AI工作状态和任务规划
│   ├── intelligence/        # 防御情报分析
│   ├── tool-registry/       # 工具清单和权限配置
│   ├── campaigns/           # 测试任务和计划
│   ├── evidence/            # 证据收集和验证
│   └── reports/             # 报告生成
│
├── backend/
│   ├── api/                 # RESTful API接口
│   ├── device-manager/      # 设备和授权管理
│   ├── license-manager/     # 授权策略和策略管理
│   ├── intelligence-service/# 防御情报服务
│   ├── campaign-manager/    # 测试活动管理
│   └── audit-service/       # 审计和合规服务
│
├── ai-engine/
│   ├── agents/
│   │   ├── defense-analyst/       # 阱卫分析员
│   │   ├── test-planner/          # 测试规划员
│   │   └── validation-optimizer/  # 验证优化员
│   ├── workflows/               # LangGraph工作流定义
│   ├── memory/                  # AI上下文和历史记录
│   └── model-provider/          # Ollama/云端模型API接口
│
├── tool-engine/
│   ├── registry/                # 工具注册中心
│   ├── mcp-connectors/          # MCP标准化连接器
│   ├── android-adapter/         # Android测试适配
│   ├── ios-adapter/             # iOS测试适配
│   └── windows-adapter/         # Windows测试适配
│
├── evidence-engine/
│   ├── event-collector/         # 事件收集器
│   ├── hash-verifier/           # 哈希验证模块
│   ├── network-auditor/         # 网络审计模块
│   └── report-generator/        # 报告生成器
│
├── sandbox/
│   ├── android/                 # Android测试沙箱
│   ├── ios/                     # iOS测试沙箱
│   └── windows/                 # Windows测试沙箱
│
├── database/                    # SQLAlchemy模型和迁移
├── docker/                      # Docker Compose和配置
└── config/                      # 环境配置和默认设置
```
```
