import { useEffect, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { Alert, App, Button, Checkbox, Form, Input, Space, Tag, Typography } from 'antd'
import {
  ApiOutlined,
  AuditOutlined,
  BugOutlined,
  ExperimentOutlined,
  LockOutlined,
  SafetyCertificateOutlined,
  ThunderboltOutlined,
  WalletOutlined,
} from '@ant-design/icons'
import { useAuth } from '../contexts/AuthContext'
import { useBackend } from '../contexts/BackendContext'
import { errorMessage } from '../services/http'
import BrandPromo from '../components/BrandPromo'

const FEATURES = [
  { icon: <ThunderboltOutlined />, text: 'Attack Simulation 攻击模拟中心' },
  { icon: <ApiOutlined />, text: 'Defense Intelligence 防御情报中心' },
  { icon: <BugOutlined />, text: 'Vulnerability Analysis 漏洞分析' },
  { icon: <AuditOutlined />, text: 'Evidence Center 证据与审计' },
  { icon: <WalletOutlined />, text: 'Blockchain & Wallet Security' },
  { icon: <SafetyCertificateOutlined />, text: 'Policy Engine 策略与审批' },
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
  const redirectTo = from && from !== '/login' ? from : '/control/overview'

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
              ART
            </span>
            <div>
              <div style={{ fontSize: 18, fontWeight: 700 }}>夜灵 AI 全球攻防</div>
              <div style={{ fontSize: 12, color: 'rgba(255,255,255,0.6)' }}>
                安全攻防模拟与防御验证平台
              </div>
            </div>
          </Space>
          <h1>安全测试管理控制台</h1>
          <p>
            独立运行的安全攻防模拟与防御验证平台。在明确授权的测试环境中组织安全测试任务，
            模拟授权测试场景，检验目标防御系统的识别、检测、拦截、记录与追踪能力，并保留完整测试证据与审计记录。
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
            认证与项目管理已接入真实后端 API · 独立运行，不依赖 UDA-Manager 防御项目
          </div>
        </div>
      </div>

      <div className="login-panel">
        <div className="login-card">
          <Typography.Title level={3} style={{ marginTop: 0, marginBottom: 4 }}>
            登录管理后台
          </Typography.Title>
          <Typography.Paragraph type="secondary" style={{ marginBottom: 16, fontSize: 13 }}>
            使用管理员账号进入 AI Red Team 安全测试控制台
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
              <Input size="large" prefix={<ExperimentOutlined />} placeholder="例如：admin" autoComplete="username" />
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
              登录控制台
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
