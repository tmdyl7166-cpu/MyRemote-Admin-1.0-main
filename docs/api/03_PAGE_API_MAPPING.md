# 03 · 前端页面 ↔ API 映射（由代码生成）

> 数据来源：`frontend/src/pages/*.tsx` 的 `import { … } from '../services/…'` 与 `frontend/src/services/*.ts` 里的请求路径。
> 只记录**真实被前端调用的接口**；页面里写死 URL 的情况不会出现在表中，如有请在 Review 时指出。
> 页面（有服务调用）50 个；被前端引用的接口 170 个；后端注册 236 个操作（归一化后 235 个键，`/health` 与 `/api/v1/health` 归一为同一键）。

## 一致性核对

- 前端调用了但后端没有注册：**0 个**
- 后端注册但前端服务层没有引用：**42 个**（多是管理/观测类接口，或仅 CLI/测试使用；不代表缺陷）

## 页面映射

### AccessControlPage

| 服务函数 | 方法 | 路径 | 后端是否注册 |
| --- | --- | --- | --- |
| `admin.createAdminUser` | POST | `/admin/users` | 是 |
| `admin.listAdminUsers` | GET | `/admin/users` | 是 |
| `admin.listLimits` | GET | `/admin/limits` | 是 |
| `admin.listPermissionCatalog` | GET | `/admin/permissions` | 是 |
| `admin.resetLimits` | POST | `/admin/limits/reset` | 是 |
| `admin.updateAdminUser` | PATCH | `/admin/users/${encodeURIComponent(username)}` | **否** |
| `admin.updateLimits` | PATCH | `/admin/limits` | 是 |

### AttackSimulationPage

| 服务函数 | 方法 | 路径 | 后端是否注册 |
| --- | --- | --- | --- |
| `scenarios.createScenario` | POST | `/scenarios` | 是 |
| `scenarios.listScenarios` | GET | `/scenarios${text` | **否** |
| `scenarios.updateScenario` | PUT | `/scenarios/${encodeURIComponent(scenarioRef)}` | **否** |
| `tools.listTools` | GET | `/tools${text` | **否** |

### BlueTeamAreaPage

| 服务函数 | 方法 | 路径 | 后端是否注册 |
| --- | --- | --- | --- |
| `redteamLedger.getActivityLedger` | GET | `/redteam/activity-ledger${qs` | **否** |

### BlueTeamCorrelationPage

| 服务函数 | 方法 | 路径 | 后端是否注册 |
| --- | --- | --- | --- |
| `range.getRangeOverview` | GET | `/range/overview` | 是 |
| `redteamLedger.getActivityLedger` | GET | `/redteam/activity-ledger${qs` | **否** |

### BlueTeamLogsPage

| 服务函数 | 方法 | 路径 | 后端是否注册 |
| --- | --- | --- | --- |
| `range.getRangeOverview` | GET | `/range/overview` | 是 |

### BlueTeamPage

| 服务函数 | 方法 | 路径 | 后端是否注册 |
| --- | --- | --- | --- |
| `range.getRangeOverview` | GET | `/range/overview` | 是 |
| `platform.getPlatformCatalog` | GET | `/platform/catalog` | 是 |

### CapabilityCenterPage

| 服务函数 | 方法 | 路径 | 后端是否注册 |
| --- | --- | --- | --- |
| `environments.listEnvironments` | GET | `/environments${buildQuery({` | **否** |
| `capabilities.getCapabilityInventory` | GET | `/capabilities/inventory` | 是 |
| `capabilities.healthCheckToolImport` | POST | `/tools/imports/${encodeURIComponent(importId)}/health-check` | **否** |
| `capabilities.importToolText` | POST | `/tools/imports` | 是 |
| `capabilities.invokeCapability` | POST | `/capabilities/${encodeURIComponent(key)}/invoke` | **否** |
| `capabilities.listCapabilities` | GET | `/capabilities` | 是 |
| `capabilities.listToolImports` | GET | `/tools/imports` | 是 |
| `capabilities.reviewToolImport` | POST | `/tools/imports/${encodeURIComponent(importId)}/review` | **否** |
| `attackTools.detectAttackTools` | POST | `/attack-tools/detect${suffix}` | **否** |
| `attackTools.getAttackToolSummary` | GET | `/attack-tools/summary` | 是 |
| `attackTools.listAttackTools` | GET | `/attack-tools${suffix}` | **否** |

### CarrierCenterPage

| 服务函数 | 方法 | 路径 | 后端是否注册 |
| --- | --- | --- | --- |
| `projects.listProjects` | GET | `/projects${query}` | **否** |
| `range.listRangeTargets` | GET | `/range/targets${query` | **否** |
| `infoCapability.getInfoCapabilities` | GET | `/redteam/info/capabilities` | 是 |
| `capabilities.listCapabilities` | GET | `/capabilities` | 是 |
| `attackTools.listAttackTools` | GET | `/attack-tools${suffix}` | **否** |

### ContentMatchPage

| 服务函数 | 方法 | 路径 | 后端是否注册 |
| --- | --- | --- | --- |
| `environments.listEnvironments` | GET | `/environments${buildQuery({` | **否** |
| `contentMatch.createContentJob` | POST | `/content/jobs` | 是 |
| `contentMatch.getContentJob` | GET | `/content/jobs/${encodeURIComponent(ref)}` | **否** |
| `contentMatch.getContentJobInterpretation` | GET | `/content/jobs/${encodeURIComponent(ref)}/interpretation` | **否** |
| `contentMatch.listContentJobs` | GET | `/content/jobs` | 是 |
| `contentMatch.listContentModes` | GET | `/content/modes` | 是 |
| `contentMatch.previewContentJob` | POST | `/content/preview` | 是 |

### ControlOverviewPage

| 服务函数 | 方法 | 路径 | 后端是否注册 |
| --- | --- | --- | --- |
| `projects.listProjects` | GET | `/projects${query}` | **否** |
| `tasks.listTasks` | GET | `/tasks${buildQuery({` | **否** |
| `evidence.listEvidence` | GET | `/evidence${text` | **否** |
| `range.getRangeOverview` | GET | `/range/overview` | 是 |
| `infoCapability.getInfoCapabilities` | GET | `/redteam/info/capabilities` | 是 |
| `redteamLedger.getActivityLedger` | GET | `/redteam/activity-ledger${qs` | **否** |
| `redteam.listLabDevices` | GET | `/redteam/devices` | 是 |

### CrawlerPage

| 服务函数 | 方法 | 路径 | 后端是否注册 |
| --- | --- | --- | --- |
| `environments.listEnvironments` | GET | `/environments${buildQuery({` | **否** |
| `crawler.createCrawlRun` | POST | `/crawler/runs` | 是 |
| `crawler.getCrawlRun` | GET | `/crawler/runs/${encodeURIComponent(ref)}` | **否** |
| `crawler.getCrawlRunInterpretation` | GET | `/crawler/runs/${encodeURIComponent(ref)}/interpretation` | **否** |
| `crawler.getCrawlerGuide` | GET | `/crawler/guide` | 是 |
| `crawler.listCrawlRuns` | GET | `/crawler/runs` | 是 |
| `crawler.previewCrawlRun` | POST | `/crawler/preview` | 是 |

### DashboardPage

| 服务函数 | 方法 | 路径 | 后端是否注册 |
| --- | --- | --- | --- |
| `admin.getAdminDashboard` | GET | `/admin/dashboard` | 是 |
| `projects.listProjects` | GET | `/projects${query}` | **否** |
| `tasks.listTasks` | GET | `/tasks${buildQuery({` | **否** |
| `evidence.listEvidence` | GET | `/evidence${text` | **否** |
| `events.listEvents` | GET | `/events${text` | **否** |

### DeveloperCenterPage

| 服务函数 | 方法 | 路径 | 后端是否注册 |
| --- | --- | --- | --- |
| `developerCenter.getDeveloperCenterOverview` | GET | `/developer-center/overview` | 是 |
| `developerCenter.getDeveloperEndpoint` | GET | `/developer-center/endpoints/${encodeURIComponent(identity)}` | **否** |
| `developerCenter.listDeveloperAudit` | GET | `/developer-center/audit${qs({` | **否** |
| `developerCenter.listDeveloperCalls` | GET | `/developer-center/calls${qs({` | **否** |
| `developerCenter.listDeveloperEndpoints` | GET | `/developer-center/endpoints${qs({` | **否** |
| `developerCenter.listDeveloperModules` | GET | `/developer-center/modules${qs({` | **否** |
| `developerCenter.scanDeveloperEndpoints` | POST | `/developer-center/endpoints/scan` | 是 |
| `platform.getPlatformCatalog` | GET | `/platform/catalog` | 是 |

### EgressPage

| 服务函数 | 方法 | 路径 | 后端是否注册 |
| --- | --- | --- | --- |
| `egress.activateEgressProfile` | POST | `/egress/profiles/${encodeURIComponent(ref)}/activate` | **否** |
| `egress.createEgressProfile` | POST | `/egress/profiles` | 是 |
| `egress.deactivateEgressProfile` | POST | `/egress/profiles/${encodeURIComponent(ref)}/deactivate` | **否** |
| `egress.deleteEgressProfile` | DELETE | `/egress/profiles/${encodeURIComponent(ref)}` | **否** |
| `egress.getExitIp` | GET | `/egress/exit-ip` | 是 |
| `egress.listEgressProfiles` | GET | `/egress/profiles` | 是 |
| `egress.testEgressProfile` | POST | `/egress/profiles/${encodeURIComponent(ref)}/test` | **否** |

### EnvironmentsPage

| 服务函数 | 方法 | 路径 | 后端是否注册 |
| --- | --- | --- | --- |
| `environments.checkEnvironment` | POST | `/environments/${encodeURIComponent(envRef)}/check` | **否** |
| `environments.createEnvironment` | POST | `/environments` | 是 |
| `environments.disableEnvironment` | POST | `/environments/${encodeURIComponent(envRef)}/disable` | **否** |
| `environments.enableEnvironment` | POST | `/environments/${encodeURIComponent(envRef)}/enable` | **否** |
| `environments.getEnvironment` | GET | `/environments/${encodeURIComponent(envRef)}` | **否** |
| `environments.listEnvironments` | GET | `/environments${buildQuery({` | **否** |
| `environments.recognizeEnvironment` | POST | `/environments/${encodeURIComponent(envRef)}/recognize` | **否** |
| `environments.registerTarget` | POST | `/environments/${encodeURIComponent(envRef)}/targets` | **否** |
| `environments.updateTarget` | PUT | `/environments/${encodeURIComponent(envRef)}/targets/${encodeURIComponent(targetRef)}` | **否** |
| `projects.listProjects` | GET | `/projects${query}` | **否** |

### EvidenceCenterPage

| 服务函数 | 方法 | 路径 | 后端是否注册 |
| --- | --- | --- | --- |
| `evidence.listEvidence` | GET | `/evidence${text` | **否** |
| `evidence.verifyEvidence` | GET | `/evidence/${encodeURIComponent(evidenceRef)}/verify` | **否** |

### FindingsPage

| 服务函数 | 方法 | 路径 | 后端是否注册 |
| --- | --- | --- | --- |
| `findings.getFinding` | GET | `/findings/${encodeURIComponent(ref)}` | **否** |
| `findings.listFindings` | GET | `/findings${text` | **否** |
| `findings.updateFinding` | PATCH | `/findings/${encodeURIComponent(ref)}` | **否** |

### ObserverPage

| 服务函数 | 方法 | 路径 | 后端是否注册 |
| --- | --- | --- | --- |
| `range.getObserverSummary` | GET | `/range/observer-summary` | 是 |
| `range.getRangeOverview` | GET | `/range/overview` | 是 |
| `redteamLedger.getActivityLedger` | GET | `/redteam/activity-ledger${qs` | **否** |
| `infoCapability.getInfoCapabilities` | GET | `/redteam/info/capabilities` | 是 |
| `evidence.listEvidence` | GET | `/evidence${text` | **否** |
| `redteam.listLabDevices` | GET | `/redteam/devices` | 是 |

### OperationModesPage

| 服务函数 | 方法 | 路径 | 后端是否注册 |
| --- | --- | --- | --- |
| `operationModes.createLaboratory` | POST | `/laboratories` | 是 |
| `operationModes.listModeHistory` | GET | `/operation-modes/history` | 是 |
| `operationModes.listOperationModes` | GET | `/operation-modes` | 是 |
| `operationModes.restoreTest` | POST | `/laboratories/${encodeURIComponent(labRef)}/restore-test` | **否** |
| `operationModes.switchOperationMode` | POST | `/operation-modes/switch` | 是 |
| `environments.listEnvironments` | GET | `/environments${buildQuery({` | **否** |

### PlatformApiMatrixPage

| 服务函数 | 方法 | 路径 | 后端是否注册 |
| --- | --- | --- | --- |
| `platform.getPlatformApiMatrix` | GET | `/platform/api-matrix` | 是 |

### PlatformHubPage

| 服务函数 | 方法 | 路径 | 后端是否注册 |
| --- | --- | --- | --- |
| `platform.getPlatformCatalog` | GET | `/platform/catalog` | 是 |

### PolicyPage

| 服务函数 | 方法 | 路径 | 后端是否注册 |
| --- | --- | --- | --- |
| `tasks.approveTask` | POST | `/tasks/${encodeURIComponent(taskRef)}/approve` | **否** |
| `tasks.listTaskPolicyEvaluations` | GET | `/tasks/${encodeURIComponent(taskRef)}/policy-evaluations` | **否** |
| `tasks.listTasks` | GET | `/tasks${buildQuery({` | **否** |
| `tasks.rejectTask` | POST | `/tasks/${encodeURIComponent(taskRef)}/reject` | **否** |

### ProjectMembersPage

| 服务函数 | 方法 | 路径 | 后端是否注册 |
| --- | --- | --- | --- |
| `admin.assignProjectMember` | POST | `/admin/members` | 是 |
| `admin.assignScopeOwner` | POST | `/admin/project-scope/assign` | 是 |
| `admin.getProjectScopeHandover` | GET | `/admin/project-scope/handover` | 是 |
| `admin.listAdminRoles` | GET | `/admin/roles` | 是 |
| `admin.listProjectMembers` | GET | `/admin/members${query}` | **否** |
| `admin.listUnassignedScope` | GET | `/admin/project-scope/unassigned` | 是 |
| `admin.removeProjectMember` | DELETE | `/admin/members/${encodeURIComponent(membershipId)}` | **否** |
| `admin.setProjectMemberActive` | PATCH | `/admin/members/${encodeURIComponent(membershipId)}` | **否** |

### ProjectProfilePage

| 服务函数 | 方法 | 路径 | 后端是否注册 |
| --- | --- | --- | --- |
| `projectProfile.createProjectSourceScan` | POST | `/projects/${encodeURIComponent(projectId)}/source-scans` | **否** |
| `projectProfile.getProjectProfile` | GET | `/projects/${encodeURIComponent(projectId)}/profile` | **否** |
| `projectProfile.getProjectSourceScan` | GET | `/projects/${encodeURIComponent(projectId)}/source-scans/${encodeURIComponent(scanId)}` | **否** |
| `projectProfile.listProjectSourceScans` | GET | `/projects/${encodeURIComponent(projectId)}/source-scans` | **否** |
| `projectProfile.saveProjectProfile` | PUT | `/projects/${encodeURIComponent(projectId)}/profile` | **否** |
| `admin.listProjectMembers` | GET | `/admin/members${query}` | **否** |
| `developerCenter.getDeveloperProjectOverview` | GET | `/developer-center/project/overview` | 是 |

### ProjectsPage

| 服务函数 | 方法 | 路径 | 后端是否注册 |
| --- | --- | --- | --- |
| `projects.createProject` | POST | `/projects` | 是 |
| `projects.deleteProject` | DELETE | `/projects/${encodeURIComponent(id)}` | **否** |
| `projects.getProject` | GET | `/projects/${encodeURIComponent(id)}` | **否** |
| `projects.listProjects` | GET | `/projects${query}` | **否** |
| `projects.updateProject` | PUT | `/projects/${encodeURIComponent(id)}` | **否** |

### RangeAuthorizationPage

| 服务函数 | 方法 | 路径 | 后端是否注册 |
| --- | --- | --- | --- |
| `range.authorizeRangeTarget` | POST | `/range/targets/${targetRef}/authorize` | **否** |
| `range.getRangeOverview` | GET | `/range/overview` | 是 |

### RangeChecksPage

| 服务函数 | 方法 | 路径 | 后端是否注册 |
| --- | --- | --- | --- |
| `range.checkRangeTarget` | POST | `/range/targets/${targetRef}/check` | **否** |
| `range.getRangeOverview` | GET | `/range/overview` | 是 |

### RangeEvidencePage

| 服务函数 | 方法 | 路径 | 后端是否注册 |
| --- | --- | --- | --- |
| `range.getRangeOverview` | GET | `/range/overview` | 是 |
| `evidence.listEvidence` | GET | `/evidence${text` | **否** |

### RangeNodesPage

| 服务函数 | 方法 | 路径 | 后端是否注册 |
| --- | --- | --- | --- |
| `executionNodes.createExecutionNode` | POST | `/execution-nodes` | 是 |
| `executionNodes.getExecutionNode` | GET | `/execution-nodes/${encodeURIComponent(nodeRef)}` | **否** |
| `executionNodes.listExecutionNodes` | GET | `/execution-nodes${text` | **否** |
| `executionNodes.rotateExecutionNodeToken` | POST | `/execution-nodes/${encodeURIComponent(nodeRef)}/rotate-token` | **否** |
| `executionNodes.updateExecutionNodeStatus` | POST | `/execution-nodes/${encodeURIComponent(nodeRef)}/status` | **否** |

### RangeOverviewPage

| 服务函数 | 方法 | 路径 | 后端是否注册 |
| --- | --- | --- | --- |
| `range.activateRangeTarget` | POST | `/range/targets/${targetRef}/activate` | **否** |
| `range.getRangeOverview` | GET | `/range/overview` | 是 |

### RangeReportsPage

| 服务函数 | 方法 | 路径 | 后端是否注册 |
| --- | --- | --- | --- |
| `range.getRangeOverview` | GET | `/range/overview` | 是 |
| `range.getRangeTarget` | GET | `/range/targets/${targetRef}` | **否** |

### RangeResultsPage

| 服务函数 | 方法 | 路径 | 后端是否注册 |
| --- | --- | --- | --- |
| `range.getRangeOverview` | GET | `/range/overview` | 是 |
| `crawler.listCrawlRuns` | GET | `/crawler/runs` | 是 |
| `analysis.listAnalysisRuns` | GET | `/analysis/runs` | 是 |
| `evidence.listEvidence` | GET | `/evidence${text` | **否** |

### RangeTargetDetailPage

| 服务函数 | 方法 | 路径 | 后端是否注册 |
| --- | --- | --- | --- |
| `range.activateRangeTarget` | POST | `/range/targets/${targetRef}/activate` | **否** |
| `range.authorizeRangeTarget` | POST | `/range/targets/${targetRef}/authorize` | **否** |
| `range.checkRangeTarget` | POST | `/range/targets/${targetRef}/check` | **否** |
| `range.getRangeTarget` | GET | `/range/targets/${targetRef}` | **否** |

### RangeTargetNewPage

| 服务函数 | 方法 | 路径 | 后端是否注册 |
| --- | --- | --- | --- |
| `range.createRangeTarget` | POST | `/range/targets` | 是 |
| `projects.listProjects` | GET | `/projects${query}` | **否** |

### RangeTargetsPage

| 服务函数 | 方法 | 路径 | 后端是否注册 |
| --- | --- | --- | --- |
| `range.activateRangeTarget` | POST | `/range/targets/${targetRef}/activate` | **否** |
| `range.checkRangeTarget` | POST | `/range/targets/${targetRef}/check` | **否** |
| `range.createRangeTarget` | POST | `/range/targets` | 是 |
| `range.listRangeTargets` | GET | `/range/targets${query` | **否** |
| `projects.listProjects` | GET | `/projects${query}` | **否** |

### RangeTasksPage

| 服务函数 | 方法 | 路径 | 后端是否注册 |
| --- | --- | --- | --- |
| `tasks.listTasks` | GET | `/tasks${buildQuery({` | **否** |
| `range.getRangeOverview` | GET | `/range/overview` | 是 |

### RangeTestConfigPage

| 服务函数 | 方法 | 路径 | 后端是否注册 |
| --- | --- | --- | --- |
| `range.getRangeOverview` | GET | `/range/overview` | 是 |
| `projects.listProjects` | GET | `/projects${query}` | **否** |
| `attackTools.listAttackTools` | GET | `/attack-tools${suffix}` | **否** |
| `capabilities.listCapabilities` | GET | `/capabilities` | 是 |

### RangeWorkflowsPage

| 服务函数 | 方法 | 路径 | 后端是否注册 |
| --- | --- | --- | --- |
| `projects.listProjects` | GET | `/projects${query}` | **否** |
| `environments.listEnvironments` | GET | `/environments${buildQuery({` | **否** |
| `workflowEngine.createWorkflow` | POST | `/workflows` | 是 |
| `workflowEngine.decideWorkflowApproval` | POST | `/workflows/runs/${encodeURIComponent(runRef)}/approvals/${encodeURIComponent(approvalRef)}` | **否** |
| `workflowEngine.freezeVersion` | POST | `/workflows/${encodeURIComponent(workflowRef)}/versions/${versionNo}/freeze` | **否** |
| `workflowEngine.getNodeTypes` | GET | `/workflows/node-types` | 是 |
| `workflowEngine.getWorkflow` | GET | `/workflows/${encodeURIComponent(workflowRef)}` | **否** |
| `workflowEngine.getWorkflowRun` | GET | `/workflows/runs/${encodeURIComponent(runRef)}` | **否** |
| `workflowEngine.listWorkflowRuns` | GET | `/workflows/runs${text` | **否** |
| `workflowEngine.listWorkflows` | GET | `/workflows${text` | **否** |
| `workflowEngine.publishWorkflow` | POST | `/workflows/${encodeURIComponent(workflowRef)}/publish${text` | **否** |
| `workflowEngine.startWorkflowRun` | POST | `/workflows/${encodeURIComponent(workflowRef)}/runs` | **否** |

### RedteamActivityLedgerPage

| 服务函数 | 方法 | 路径 | 后端是否注册 |
| --- | --- | --- | --- |
| `redteamLedger.getActivityLedger` | GET | `/redteam/activity-ledger${qs` | **否** |
| `redteamLedger.getApprovalPolicy` | GET | `/platform/approval-policy` | 是 |
| `redteamLedger.previewApproval` | POST | `/platform/approval-policy/preview` | 是 |

### RedteamDevicesPage

| 服务函数 | 方法 | 路径 | 后端是否注册 |
| --- | --- | --- | --- |
| `redteam.createLabTask` | POST | `/redteam/devices/${encodeURIComponent(ref)}/tasks` | **否** |
| `redteam.getLabDevice` | GET | `/redteam/devices/${encodeURIComponent(ref)}` | **否** |
| `redteam.getPortalCatalog` | GET | `/redteam/portal/catalog` | 是 |
| `redteam.getRedteamGuide` | GET | `/redteam/guide` | 是 |
| `redteam.listLabDevices` | GET | `/redteam/devices` | 是 |
| `redteam.listLabEvents` | GET | `/redteam/events` | 是 |
| `redteam.registerLabDevice` | POST | `/redteam/devices` | 是 |
| `redteam.revokeAllConsents` | POST | `/redteam/devices/${encodeURIComponent(ref)}/consents/revoke-all` | **否** |
| `redteam.setLabConsent` | POST | `/redteam/devices/${encodeURIComponent(ref)}/consents` | **否** |

### RedteamInfoCapabilityPage

| 服务函数 | 方法 | 路径 | 后端是否注册 |
| --- | --- | --- | --- |
| `infoCapability.getInfoCapabilities` | GET | `/redteam/info/capabilities` | 是 |

### RedteamInfoCategoryPage

| 服务函数 | 方法 | 路径 | 后端是否注册 |
| --- | --- | --- | --- |
| `infoCapability.getInfoCapabilities` | GET | `/redteam/info/capabilities` | 是 |
| `infoCapability.getInfoCategory` | GET | `/redteam/info/capabilities/${key}` | **否** |

### RedteamOverviewPage

| 服务函数 | 方法 | 路径 | 后端是否注册 |
| --- | --- | --- | --- |
| `redteamLedger.getActivityLedger` | GET | `/redteam/activity-ledger${qs` | **否** |
| `infoCapability.getInfoCapabilities` | GET | `/redteam/info/capabilities` | 是 |
| `range.getRangeOverview` | GET | `/range/overview` | 是 |
| `redteam.listLabDevices` | GET | `/redteam/devices` | 是 |
| `redteam.listLabEvents` | GET | `/redteam/events` | 是 |
| `capabilities.listCapabilities` | GET | `/capabilities` | 是 |
| `attackTools.listAttackTools` | GET | `/attack-tools${suffix}` | **否** |

### RedteamSoftwareLibraryPage

| 服务函数 | 方法 | 路径 | 后端是否注册 |
| --- | --- | --- | --- |
| `infoCapability.getInfoCategory` | GET | `/redteam/info/capabilities/${key}` | **否** |

### ReportsPage

| 服务函数 | 方法 | 路径 | 后端是否注册 |
| --- | --- | --- | --- |
| `reports.generateTaskReport` | POST | `/tasks/${encodeURIComponent(taskRef)}/reports` | **否** |
| `reports.getReport` | GET | `/reports/${encodeURIComponent(reportRef)}` | **否** |
| `reports.listReports` | GET | `/reports${buildQuery({` | **否** |
| `tasks.listTasks` | GET | `/tasks${buildQuery({` | **否** |
| `projects.listProjects` | GET | `/projects${query}` | **否** |

### TargetAnalysisPage

| 服务函数 | 方法 | 路径 | 后端是否注册 |
| --- | --- | --- | --- |
| `environments.listEnvironments` | GET | `/environments${buildQuery({` | **否** |
| `analysis.createAnalysisPlan` | POST | `/analysis/plans` | 是 |
| `analysis.createAnalysisRun` | POST | `/analysis/runs` | 是 |
| `analysis.getAnalysisRun` | GET | `/analysis/runs/${encodeURIComponent(runRef)}` | **否** |
| `analysis.getAnalysisRunInterpretation` | GET | `/analysis/runs/${encodeURIComponent(runRef)}/interpretation` | **否** |
| `analysis.listAnalysisInputs` | GET | `/analysis/inputs` | 是 |
| `analysis.listAnalysisRuns` | GET | `/analysis/runs` | 是 |

### TaskQueuePage

| 服务函数 | 方法 | 路径 | 后端是否注册 |
| --- | --- | --- | --- |
| `taskQueue.cancelQueueJob` | POST | `/task-queue/jobs/${encodeURIComponent(jobRef)}/cancel` | **否** |
| `taskQueue.getQueueJob` | GET | `/task-queue/jobs/${encodeURIComponent(jobRef)}` | **否** |
| `taskQueue.getWorker` | GET | `/workers/${encodeURIComponent(workerRef)}` | **否** |
| `taskQueue.listQueueJobs` | GET | `/task-queue/jobs${text` | **否** |
| `taskQueue.listWorkers` | GET | `/workers${text` | **否** |
| `taskQueue.registerWorker` | POST | `/workers` | 是 |
| `taskQueue.retryQueueJob` | POST | `/task-queue/jobs/${encodeURIComponent(jobRef)}/retry` | **否** |
| `taskQueue.rotateWorkerToken` | POST | `/workers/${encodeURIComponent(workerRef)}/rotate-token` | **否** |
| `taskQueue.updateWorkerStatus` | POST | `/workers/${encodeURIComponent(workerRef)}/status` | **否** |

### TasksPage

| 服务函数 | 方法 | 路径 | 后端是否注册 |
| --- | --- | --- | --- |
| `environments.getEnvironment` | GET | `/environments/${encodeURIComponent(envRef)}` | **否** |
| `environments.listEnvironments` | GET | `/environments${buildQuery({` | **否** |
| `events.listEvents` | GET | `/events${text` | **否** |
| `projects.listProjects` | GET | `/projects${query}` | **否** |
| `scenarios.listScenarios` | GET | `/scenarios${text` | **否** |
| `tools.listTools` | GET | `/tools${text` | **否** |
| `tasks.approveTask` | POST | `/tasks/${encodeURIComponent(taskRef)}/approve` | **否** |
| `tasks.cancelTask` | POST | `/tasks/${encodeURIComponent(taskRef)}/cancel` | **否** |
| `tasks.createTask` | POST | `/tasks` | 是 |
| `tasks.executeTask` | POST | `/tasks/${encodeURIComponent(taskRef)}/execute` | **否** |
| `tasks.listTaskApprovals` | GET | `/tasks/${encodeURIComponent(taskRef)}/approvals` | **否** |
| `tasks.listTaskEvidence` | GET | `/tasks/${encodeURIComponent(taskRef)}/evidence` | **否** |
| `tasks.listTaskEvents` | GET | `/tasks/${encodeURIComponent(taskRef)}/events` | **否** |
| `tasks.listTaskExecutions` | GET | `/tasks/${encodeURIComponent(taskRef)}/executions` | **否** |
| `tasks.listTaskPolicyEvaluations` | GET | `/tasks/${encodeURIComponent(taskRef)}/policy-evaluations` | **否** |
| `tasks.listTasks` | GET | `/tasks${buildQuery({` | **否** |
| `tasks.pauseTask` | POST | `/tasks/${encodeURIComponent(taskRef)}/pause` | **否** |
| `tasks.rejectTask` | POST | `/tasks/${encodeURIComponent(taskRef)}/reject` | **否** |
| `tasks.resumeTask` | POST | `/tasks/${encodeURIComponent(taskRef)}/resume` | **否** |
| `tasks.submitTask` | POST | `/tasks/${encodeURIComponent(taskRef)}/submit` | **否** |
| `tasks.updateTask` | PUT | `/tasks/${encodeURIComponent(taskRef)}` | **否** |

### ToolLifecyclePage

| 服务函数 | 方法 | 路径 | 后端是否注册 |
| --- | --- | --- | --- |
| `toolLifecycle.getToolLifecycle` | GET | `/tools/lifecycle/${encodeURIComponent(toolKey)}${text` | **否** |
| `toolLifecycle.listToolHealthChecks` | GET | `/tools/health-checks${text` | **否** |
| `toolLifecycle.listToolLifecycle` | GET | `/tools/lifecycle` | 是 |
| `toolLifecycle.runToolHealthCheck` | POST | `/tools/health-checks` | 是 |
| `toolState.createToolRun` | POST | `/tools/${encodeURIComponent(toolKey)}/runs` | **否** |
| `toolState.getToolRun` | GET | `/tools/runs/${encodeURIComponent(runRef)}` | **否** |
| `toolState.getToolState` | GET | `/tools/${encodeURIComponent(toolKey)}/state` | **否** |
| `toolState.listToolRuns` | GET | `/tools/runs${text` | **否** |
| `toolState.postToolState` | POST | `/tools/${encodeURIComponent(toolKey)}/state` | **否** |

### ToolRegistryPage

| 服务函数 | 方法 | 路径 | 后端是否注册 |
| --- | --- | --- | --- |
| `tools.listRunners` | GET | `/tools/runners` | 是 |
| `tools.listTools` | GET | `/tools${text` | **否** |
| `tools.updateTool` | PUT | `/tools/${encodeURIComponent(toolRef)}` | **否** |

## 没有服务调用的页面

这些页面不请求任何业务接口：要么是纯结构预览，要么只读全局上下文。

| 页面 | 说明 |
| --- | --- |
| BlockchainWalletPage | 无 services 调用（结构预览 / 静态说明） |
| CarrierHtmlPreviewPage | 无 services 调用（结构预览 / 静态说明） |
| CarrierRecordsPage | 无 services 调用（结构预览 / 静态说明） |
| CarrierSessionsPage | 无 services 调用（结构预览 / 静态说明） |
| DefenseIntelligencePage | 无 services 调用（结构预览 / 静态说明） |
| LinkSimulationPage | 无 services 调用（结构预览 / 静态说明） |
| LoginPage | 无 services 调用（结构预览 / 静态说明） |
| OptimizationCenterPage | 无 services 调用（结构预览 / 静态说明） |
| SettingsPage | 无 services 调用（结构预览 / 静态说明） |
| TestApplicationFactoryPage | 无 services 调用（结构预览 / 静态说明） |
| VulnerabilityAnalysisPage | 无 services 调用（结构预览 / 静态说明） |
