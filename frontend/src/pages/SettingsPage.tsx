import { Alert, Button, Form, Input, Select, Space, Switch, Tabs, Tag, Typography } from 'antd'
import { ApiOutlined, FolderOpenOutlined, RobotOutlined, SafetyCertificateOutlined, SettingOutlined, SyncOutlined, ThunderboltOutlined } from '@ant-design/icons'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import KvGrid from '../components/KvGrid'
import { useBackend } from '../contexts/BackendContext'
import { API_BASE } from '../services/api'

export default function SettingsPage() {
  const { state: backend, checking, refresh } = useBackend()

  const backendTab = (
    <>
      <PanelCard title="后端 API 连接状态" hint={<Tag color="green">真实健康探测</Tag>}>
        <KvGrid
          items={[
            { label: '连接状态', value: backend.connected ? <Tag color="green">已连接</Tag> : <Tag color="gold">未连接</Tag> },
            { label: '健康检查接口', value: <span className="mono">{backend.endpoint}</span> },
            { label: 'API 基础地址', value: <span className="mono">{API_BASE}</span> },
            { label: '检测结果', value: backend.message },
            { label: '最近检测时间', value: backend.checkedAt || '—' },
            { label: '数据库', value: backend.database === 'ok' ? <Tag color="green">正常</Tag> : <Tag>未知 / 未连接</Tag> },
          ]}
        />
        <Space style={{ marginTop: 14 }}>
          <Button type="primary" icon={<SyncOutlined spin={checking} />} loading={checking} onClick={() => void refresh()}>
            重新检测后端连接
          </Button>
        </Space>
      </PanelCard>
      <PanelCard title="说明" hint={<Tag>当前状态</Tag>}>
        <ul style={{ margin: 0, paddingLeft: 18, lineHeight: 2, fontSize: 13 }}>
          <li>已接入真实后端 API 的模块：认证、项目、测试环境与目标、测试场景、工具注册表、测试任务（审批/执行/事件/策略评估）、证据中心。</li>
          <li>连接检测仅调用真实健康检查接口 <span className="mono">GET {API_BASE}/health</span>，不会伪造“已连接”状态。</li>
          <li>后端未连接时，已接入页面会显示真实加载失败，不会回退为演示数据。</li>
          <li>系统配置、AI 引擎配置与证据存储设置的后端 API 尚未提供（后续开发），本页不提供假保存入口。</li>
        </ul>
      </PanelCard>
    </>
  )

  const aiTab = (
    <PanelCard title="可选 AI 引擎配置（尚未接入）" hint={<Tag color="gold">后续开发</Tag>}>
      <Alert
        type="info"
        showIcon
        style={{ marginBottom: 14 }}
        message="可选 AI 能力未启用"
        description="AI 引擎为可选增强组件，不是系统启动依赖；后端尚未提供 AI 配置与调用接口，当前不保存任何 AI 配置。"
      />
      <Form
        layout="vertical"
        requiredMark={false}
        style={{ maxWidth: 560 }}
        initialValues={{ provider: 'local', endpoint: '', model: '', apiKey: '' }}
      >
        <Space style={{ marginBottom: 14 }}>
          <span style={{ fontWeight: 500 }}>启用 AI 引擎</span>
          <Switch checked={false} disabled checkedChildren="启用" unCheckedChildren="未启用" />
          <Tag>未启用 · 不影响核心功能</Tag>
        </Space>
        <Form.Item label="模型提供方">
          <Select disabled options={[{ label: '本地模型服务（llama.cpp）', value: 'local' }]} />
        </Form.Item>
        <Form.Item label="服务地址">
          <Input disabled placeholder="尚未配置" />
        </Form.Item>
        <Form.Item label="模型名称">
          <Input disabled placeholder="尚未配置" />
        </Form.Item>
        <Button type="primary" disabled>保存 AI 配置（接口尚未提供）</Button>
      </Form>
      <Typography.Text type="secondary" style={{ display: 'block', marginTop: 12 }}>
        安全约束：AI 引擎不得直接获得系统终端、文件系统或网络访问权限，不得自动执行工具调用、自动修改测试场景或自动批准审批。
      </Typography.Text>
    </PanelCard>
  )

  const basicTab = (
    <PanelCard title="基础设置（尚未接入）" hint={<Tag color="gold">后续开发</Tag>}>
      <Alert
        type="warning"
        showIcon
        style={{ marginBottom: 14 }}
        message="系统设置 API 尚未提供"
        description="当前系统名称、默认语言与会话超时由前端构建配置与后端环境变量决定，无法在此页动态修改。"
      />
      <Space wrap size={12}>
        <Tag icon={<SettingOutlined />}>系统名称：Local AI Development &amp; Research Platform（本地 AI 开发与专业研究平台）</Tag>
        <Tag>默认语言：右上角切换</Tag>
        <Tag>令牌有效期：由后端 ACCESS_TOKEN_EXPIRE_MINUTES 决定</Tag>
      </Space>
    </PanelCard>
  )

  const evidenceTab = (
    <PanelCard title="证据存储设置（尚未接入）" hint={<Tag color="gold">后续开发</Tag>}>
      <Alert
        type="warning"
        showIcon
        style={{ marginBottom: 14 }}
        message="证据存储配置 API 尚未提供"
        description="证据根目录与保留策略由后端环境变量 EVIDENCE_STORAGE_PATH 决定，前端无法修改；原始证据始终只读并记录 SHA-256。"
      />
      <div className="demo-banner info" style={{ marginBottom: 0 }}>
        <SafetyCertificateOutlined />
        <div>原始证据独立存储并保留审计记录，AI 与普通用户均不得覆盖、删除或修改原始证据；分析结果与原始证据分开保存。</div>
      </div>
    </PanelCard>
  )

  const independenceTab = (
    <>
      <PanelCard title="系统独立性与组件状态" hint={<Tag>当前状态</Tag>}>
        <KvGrid
          items={[
            { label: 'UDA-Manager（既有系统）', value: <Tag color="blue">独立子系统 · 不修改不接管</Tag> },
            { label: '平台管理端（本系统）', value: <Tag color="green">Vite + React + TypeScript + Ant Design</Tag> },
            { label: '平台后端 API', value: backend.connected ? <Tag color="green">已连接</Tag> : <Tag color="gold">未连接</Tag> },
            { label: 'AI 引擎（可选）', value: <Tag>可选 AI 能力未启用</Tag> },
            { label: 'Policy Engine', value: <Tag color="green">已接入后端（强制策略检查）</Tag> },
            { label: '执行节点', value: <Tag>尚未接入执行节点</Tag> },
          ]}
        />
      </PanelCard>
      <PanelCard title="架构约束说明" hint={<Tag>约束</Tag>}>
        <ul style={{ margin: 0, paddingLeft: 18, lineHeight: 2, fontSize: 13 }}>
          <li><ThunderboltOutlined /> Local AI Development &amp; Research Platform 为本地 AI 开发与专业研究平台，与 UDA-Manager 完全解耦，不修改、不接管 UDA-Manager 的任何代码与数据；安全研究能力作为平台专业研究领域之一保留，并继续受项目授权、权限、工具策略与审批约束。</li>
          <li><ApiOutlined /> AI 引擎属于可选增强组件，关闭或不可用时系统核心功能保持可用，不得成为启动依赖。</li>
          <li><SafetyCertificateOutlined /> 所有高风险操作必须经过 Policy Engine 与人工审批；AI 不得绕过策略自动执行。</li>
          <li><FolderOpenOutlined /> 原始证据只读保存，测试结论必须由证据支撑，检测（DETECTED）与拦截（BLOCKED）严格区分。</li>
          <li><SettingOutlined /> 尚未实现的配置项统一标注“尚未接入/后续开发”，不提供假保存。</li>
        </ul>
      </PanelCard>
    </>
  )

  return (
    <div className="page-wrap">
      <PageHeader
        title="System Settings · 系统设置"
        subtitle="后端 API 连接真实探测、可选 AI 引擎（未启用）与证据存储说明"
        extra={
          <Button icon={<SyncOutlined spin={checking} />} loading={checking} onClick={() => void refresh()}>
            重新检测后端连接
          </Button>
        }
      />

      <Tabs
        defaultActiveKey="backend"
        items={[
          { key: 'backend', label: <span><ApiOutlined /> 后端 API 连接</span>, children: backendTab },
          { key: 'ai', label: <span><RobotOutlined /> AI 引擎（可选）</span>, children: aiTab },
          { key: 'basic', label: <span><SettingOutlined /> 基础设置</span>, children: basicTab },
          { key: 'evidence', label: <span><FolderOpenOutlined /> 证据存储</span>, children: evidenceTab },
          { key: 'independence', label: <span><SafetyCertificateOutlined /> 系统独立性</span>, children: independenceTab },
        ]}
      />
    </div>
  )
}
