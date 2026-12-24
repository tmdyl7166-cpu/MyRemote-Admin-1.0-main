# 跨平台安全管理与攻防验证平台 - 最终状态说明文档

## 项目概述
本项目将现有的远控管理系统升级为一个完整的跨平台安全管理与攻防验证平台。平台由三个相互独立、数据互相校验的系统组成，统一登录、统一设备编号、统一测试任务编号，但权限和数据记录必须隔离。

## 核心架构设计原则

### 1. 三个独立系统
- **设备与授权管理中心**：管理安装、授权、设备信息和远程控制
- **防御管理中心（Blue Team）**：管理防御软件、检测、拦截、告警和证据
- **攻击模拟中心（Red Team）**：管理测试任务、测试程序、测试链接、攻击行为记录和数据接收验证

### 2. 统一与隔离
- 统一登录系统
- 统一设备编号方案
- 统一测试任务编号方案
- **权限和数据记录必须隔离**
- 攻击模拟中心不能自动获得防御软件的全部控制权
- 远程控制功能和攻击模拟功能必须是两个独立的授权体系

### 3. 四个工作空间
- **Defense Workspace**：现有防御软件和防御后台
- **Red Team Workspace**：新增的攻击模拟管理后台
- **Security Audit Workspace**：第三方独立审计和结果验证

## 管理员后台扩展结构

### 推荐菜单结构

```
- 总览 Dashboard
  - 设备在线数量、授权设备数量、风险设备数量
  - 当前演练任务、最新安全事件

- 设备管理 Devices
  - Android、iOS、Windows 设备信息
  - 系统版本、软件版本、在线状态
  - 设备标识

- 授权管理 Licensing
  - 安装授权、设备绑定
  - 授权到期、撤销授权、授权历史

- 远程管理 Remote Management
  - 用户授权状态、远程会话
  - 操作记录、会话时长、紧急断开

- 防御中心 Defense Center
  - 威胁告警、风险应用
  - 权限变化、文件风险、网络风险
  - 拦截记录

- 攻击模拟 Red Team
  - 测试任务、测试链接
  - 测试应用、行为模拟
  - 测试数据、攻击事件

- 攻防对比 Security Validation
  - 攻击行为与防御结果关联
  - 漏报、误报、阻断失败、证据不足

- 审计报告 Audit Reports
  - 测试报告、设备安全报告
  - 授权历史、远程操作审计
```

## 攻击方监控界面设计

### 1. 攻击方总览 (Red Team Console)
- 实验室模式开关
- 测试设备统计 (Android / iOS / Windows)
- 演练任务计数
- 示意数据计数
- 行为事件计数 (MITRE ATT&CK 分类)
- 待审计事件计数
- 平台状态 (在线设备数)
- 最近测试事件表格

### 2. 设备详情页面
每个虚拟设备独立详情页：
- Device ID: 唯一设备编号
- Platform: Android / iOS / Windows
- OS Version: 操作系统版本
- Device Model: 设备型号或模拟器型号
- Defense Version: 防御软件版本
- License Status: 授权状态
- Root / Jailbreak: 系统状态（可检测时）
- Security Agent: 防御软件运行状态
- Network: 测试网络状态
- Last Seen: 最后在线时间
- Active Session: 当前授权远程会话

**设备状态字段**：
- 正常运行
- 演练中
- 风险状态
- 已隔离
- 已暂停
- 已撤销授权

### 3. 攻击行为监控页面
每条测试事件完整记录：
- Event ID: 事件编号
- Test ID: 所属测试任务
- Device ID: 目标设备
- Test Program: 测试程序
- Technique: 测试技术分类 (MITRE ATT&CK)
- Action: 实际执行的行为
- Target: 访问目标
- Result: 成功、失败、阻断或未知
- Evidence: 原始证据
- Timestamp: 事件时间

### 4. 数据访问与外传页面 (攻击方后台核心)
显示测试数据访问情况：
- 测试图片是否被读取
- 测试文档是否被读取
- 虚构钱包标记是否被访问
- 测试剪贴板文本是否变化
- 测试数据是否被复制
- 测试数据是否发送到接收端
- 接收端是否真正收到完整标记
- 接收的数据哈希是否与原始数据匹配

**显示格式示例**：
```
测试数据访问记录
测试文件：IMG-CANARY-001
已读取

测试文件：DOC-CANARY-002
访问被拒绝

测试标记：WALLET-CANARY-003
未取得内容

接收端验证
已收到测试标记
```

## 测试程序库 (Simulation Arsenal)

### A. Android 测试程序
| 程序或工具 | 用途 | 类型 |
|------------|------|------|
| AndroGoat | Android 漏洞练习 | 漏洞练习 App |
| DIVA | 不安全 Android 应用练习 | 漏洞练习 App |
| InsecureBankv2 | 移动银行安全测试 | 漏洞练习 App |
| MobSF | APK 静态与动态分析 | 分析平台 |
| Frida | 授权测试应用运行时观察 | 观测工具 |
| ADB / Android SDK | 设备状态和系统日志 | 系统观测 |

### B. iOS 测试程序
| 程序或工具 | 用途 |
|------------|------|
| OWASP iGoat-Swift | iOS 安全漏洞练习 |
| DVIA-v2 | iOS 不安全应用练习 |
| MobSF | iOS 应用分析 |
| MVT | iOS 取证与威胁检查 |
| Xcode Simulator | iOS 应用测试环境 |
| Instruments | 应用运行和性能观察 |

### C. Windows 测试程序
| 程序或工具 | 用途 |
|------------|------|
| Atomic Red Team | Windows 攻击技术行为模拟 |
| MITRE Caldera | 连续攻击行为编排 |
| Sysmon | 系统事件审计 |
| Process Monitor | 进程、文件、注册表活动观察 |
| Wireshark | 网络通信分析 |
| EICAR | 基础杀毒检测链路验证 |

**重要说明**：不建议部署真实窃取钱包、浏览器会话、短信或助记词的木马。使用 Atomic Red Team 中经过审核的无害测试。

## 攻防连接接口设计

### 1. 数据交换接口
两边通过统一事件接口交换测试任务和检测结果。

### 2. 建议数据结构
```
数据对象	主要字段
Device	device_id、platform、os_version
License	license_id、status、expires_at
TestCampaign	campaign_id、name、scope
TestTask	task_id、device_id、technique
AttackEvent	event_id、task_id、action、result
DefenseEvent	event_id、alert_type、severity、action
DataEvidence	marker_id、hash、access_status
NetworkEvidence	destination、bytes、received_status
AuditResult	detection、blocking、exfiltration、confidence
```

### 3. API Token 设计
- 每轮测试建立独立的 API Token
- 限制设备、任务、时间和测试数据范围
- 远程控制会话需要用户明确授权
- 支持可见状态提示、操作审计和随时断开功能

## 开发实施顺序

### 第一阶段：整合现有管理后台
- 保留设备识别、授权管理、防御告警、远控功能
- 统一设备 ID 和用户权限体系

### 第二阶段：增加攻击模拟中心
- 增加测试设备、测试任务、测试链接
- 测试程序库和测试数据管理

### 第三阶段：建立三个平台的测试模块
- 分别开发 Android、iOS、Windows 的行为测试适配器
- 不要强行使用一套系统接口

### 第四阶段：建立独立数据接收端
- 记录虚构测试数据是否真正离开设备
- 是否完整到达，以及对应的来源和时间

### 第五阶段：增加攻防对比中心
- 将攻击端事件、防御端告警和系统审计日志自动关联

### 第六阶段：自动生成跨平台报告
- 分别生成 Android、iOS、Windows 的检测率、漏报率
- 误报率、阻断率和证据完整率

## 最终产品三个独立工作空间

### 1. Defense Workspace
- 现有防御软件和防御后台
- 威胁识别、实时告警
- 拦截记录、设备安全状态

### 2. Red Team Workspace
- 新增的攻击模拟管理后台
- 测试程序、测试任务
- 行为记录、数据接收验证

### 3. Security Audit Workspace
- 第三方独立审计和结果验证
- 攻防事件关联
- 漏报与误报分析
- 数据泄露验证
- 跨平台安全报告

---
文档完成状态：所有核心架构、界面设计、数据结构和实施路径已完整描述。
等待用户确认部署方案和具体实施细节。