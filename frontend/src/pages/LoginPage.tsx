import { useEffect, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { Alert, App, Button, Checkbox, Form, Input, Space, Tag, Typography } from 'antd'
import {
  ApiOutlined,
  AppstoreOutlined,
  DatabaseOutlined,
  ExperimentOutlined,
  LockOutlined,
  PartitionOutlined,
  SafetyCertificateOutlined,
  ThunderboltOutlined,
  ToolOutlined,
} from '@ant-design/icons'
import { useAuth } from '../contexts/AuthContext'
import { useBackend } from '../contexts/BackendContext'
import { errorMessage } from '../services/http'
import BrandPromo from '../components/BrandPromo'

const FEATURES = [
  { icon: <AppstoreOutlined />, text: '本地模型 · Provider · Agent 统一管理' },
  { icon: <PartitionOutlined />, text: 'DAG 工作流与工具能力中心' },
  { icon: <DatabaseOutlined />, text: '知识库与能力评估体系' },
  { icon: <ExperimentOutlined />, text: '专业研究能力与执行实验环境' },
  { icon: <ThunderboltOutlined />, text: '任务队列 · Worker · Execution Control' },
  { icon: <SafetyCertificateOutlined />, text: 'RBAC · 审核 · 证据 · 报告与审计' },
]

interface LoginFormValues {
  username: string
  password: string
  remember?: boolean
}

export default function LoginPage() {
  const navigate = useNavigate()
  const location = useLocation()
  const { session, initializing, login } = useAuth()
  const { state: backend } = useBackend()
  const { message } = App.useApp()
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const from = (location.state as { from?: string } | null)?.from
  const redirectTo = from && from !== '/login' ? from : '/ai-overview'

  useEffect(() => {
    if (!initializing && session) navigate(redirectTo, { replace: true })
  }, [session, initializing, navigate, redirectTo])

  const onFinish = async (values: LoginFormValues) => {
    setSubmitting(true)
    setError(null)
    try {
      await login(values.username.trim(), values.password, values.remember !== false)
      message.success('登录成功')
      navigate(redirectTo, { replace: true })
    } catch (err) {
      const detail = errorMessage(err)
      setError(detail)
      message.error(`登录失败：${detail}`)
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="login-page">
      <div className="login-brand">
        <div>
          <Space align="center" size={12}>
            <span className="art-logo-mark" style={{ width: 44, height: 44, fontSize: 18 }}>
              AI
            </span>
            <div>
              <div style={{ fontSize: 18, fontWeight: 700 }}>Local AI Development &amp; Research Platform</div>
              <div style={{ fontSize: 12, color: 'rgba(255,255,255,0.6)' }}>
                本地 AI 开发与专业研究平台
              </div>
            </div>
          </Space>
          <h1>统一本地 AI 开发与研究平台</h1>
          <p>
            面向本地 AI 模型、Provider、Agent、工具能力、知识库、DAG 工作流、执行任务、
            专业研究项目与评估体系的综合开发与研究平台。复用现有真实后端认证、RBAC、项目权限、
            Tool Registry、任务队列与执行控制、工作流引擎、Developer Center、证据、报告与审计能力。
          </p>
          <div className="login-feature-list">
            {FEATURES.map((f) => (
              <div className="login-feature" key={f.text}>
                {f.icon} {f.text}
              </div>
            ))}
          </div>
        </div>
        <div>
          <BrandPromo dark />
          <div style={{ fontSize: 12, color: 'rgba(255,255,255,0.45)', marginTop: 10 }}>
            认证、项目、RBAC、任务队列与执行控制均复用现有真实后端 API
          </div>
        </div>
      </div>

      <div className="login-panel">
        <div className="login-card">
          <Typography.Title level={3} style={{ marginTop: 0, marginBottom: 4 }}>
            登录平台
          </Typography.Title>
          <Typography.Paragraph type="secondary" style={{ marginBottom: 16, fontSize: 13 }}>
            使用平台账号进入 Local AI Development &amp; Research Platform
          </Typography.Paragraph>

          {backend.connected ? (
            <Alert
              type="info"
              showIcon
              icon={<SafetyCertificateOutlined />}
              style={{ marginBottom: 16 }}
              message="真实身份认证"
              description="登录请求将提交至后端 POST /api/v1/auth/login，成功后保存 JWT 并通过 GET /api/v1/auth/me 校验身份。"
            />
          ) : (
            <Alert
              type="warning"
              showIcon
              icon={<ExperimentOutlined />}
              style={{ marginBottom: 16 }}
              message="后端 API 未连接"
              description={`${backend.message}。当前无法进行真实登录，请先启动后端服务。`}
            />
          )}

          {error && (
            <Alert
              type="error"
              showIcon
              style={{ marginBottom: 16 }}
              message="登录失败"
              description={error}
            />
          )}

          <Form
            layout="vertical"
            onFinish={(values) => void onFinish(values)}
            initialValues={{ username: 'admin', remember: true }}
            requiredMark={false}
          >
            <Form.Item
              label="用户名"
              name="username"
              rules={[
                { required: true, message: '请输入用户名' },
                { min: 3, message: '用户名至少 3 个字符' },
              ]}
            >
              <Input size="large" prefix={<ApiOutlined />} placeholder="请输入平台账号" autoComplete="username" />
            </Form.Item>
            <Form.Item
              label="密码"
              name="password"
              rules={[{ required: true, message: '请输入密码' }]}
            >
              <Input.Password size="large" prefix={<LockOutlined />} placeholder="请输入密码" autoComplete="current-password" />
            </Form.Item>
            <Form.Item name="remember" valuePropName="checked" style={{ marginBottom: 12 }}>
              <Checkbox>记住登录状态（保存在浏览器本地）</Checkbox>
            </Form.Item>
            <Button type="primary" htmlType="submit" size="large" block loading={submitting}>
              登录平台
            </Button>
          </Form>

          <div style={{ marginTop: 16, display: 'flex', flexDirection: 'column', gap: 8 }}>
            <div style={{ fontSize: 12, color: '#6b7280', display: 'flex', justifyContent: 'space-between' }}>
              <span>后端 API 状态</span>
              <Tag color={backend.connected ? 'success' : 'warning'} style={{ marginInlineEnd: 0 }}>
                {backend.connected ? '已连接' : '未连接'}
              </Tag>
            </div>
            <div style={{ fontSize: 12, color: '#6b7280' }}>
              登录状态保存在浏览器本地存储，Token 失效后将自动返回登录页。
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}