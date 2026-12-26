import { useEffect, useState } from 'react'
import { Alert, Form, Input, InputNumber, Modal, Select, Tag } from 'antd'
import { isAdminUser, useAuth } from '../../contexts/AuthContext'
import { useProjectContext } from '../../contexts/ProjectContext'
import { errorMessage } from '../../services/http'
import { registerModel, type ModelArtifact } from '../../services/models'

export const CAPABILITY_OPTIONS = [
  { value: 'chat', label: 'chat（对话）' },
  { value: 'completion', label: 'completion（文本补全）' },
  { value: 'embedding', label: 'embedding（向量）' },
  { value: 'rerank', label: 'rerank（重排）' },
  { value: 'tool_call', label: 'tool_call（工具调用）' },
  { value: 'vision', label: 'vision（视觉）' },
  { value: 'reasoning', label: 'reasoning（推理）' },
  { value: 'code', label: 'code（代码）' },
] as const

export const CAPABILITY_LABELS: Record<string, string> = Object.fromEntries(
  CAPABILITY_OPTIONS.map((item) => [item.value, item.label]),
)

const STATUS_COLOR: Record<string, string> = {
  READY: 'green',
  AVAILABLE: 'green',
  REGISTERED: 'green',
  SUCCEEDED: 'green',
  RUNNING: 'processing',
  LOADING: 'processing',
  STOPPING: 'processing',
  STOPPED: 'default',
  FAILED: 'red',
  ERROR: 'red',
  UNAVAILABLE: 'red',
  CORRUPT: 'red',
  MISSING: 'red',
  UNHEALTHY: 'orange',
  DEGRADED: 'orange',
}

export function statusTagColor(status: string | null | undefined): string {
  if (!status) return 'default'
  return STATUS_COLOR[status] ?? 'default'
}

export function ModelStatusTag({ status, label }: { status: string | null | undefined; label?: string }) {
  const value = status ?? 'UNKNOWN'
  return (
    <Tag color={statusTagColor(value)} data-status={value} className="unified-status-tag">
      {label ?? value}
    </Tag>
  )
}

export function formatBytes(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '—'
  if (value < 1024) return `${value} B`
  const units = ['KB', 'MB', 'GB', 'TB']
  let current = value / 1024
  let idx = 0
  while (current >= 1024 && idx < units.length - 1) {
    current /= 1024
    idx += 1
  }
  return `${current.toFixed(current >= 10 ? 1 : 2)} ${units[idx]}`
}

export function formatTime(value: string | null | undefined): string {
  if (!value) return '—'
  return String(value).replace('T', ' ').slice(0, 19)
}

export function formatNumber(value: number | null | undefined, digits = 2): string {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return '—'
  return Number(value).toFixed(digits)
}

export function shortHash(value: string | null | undefined): string {
  if (!value) return '—'
  return value.length > 16 ? `${value.slice(0, 12)}…${value.slice(-4)}` : value
}

export function summarizeValue(value: unknown): string {
  if (value === null || value === undefined) return '—'
  try {
    const text = JSON.stringify(value)
    return text.length > 180 ? `${text.slice(0, 177)}…` : text
  } catch {
    return String(value)
  }
}

export function capabilityLabel(key: string): string {
  return CAPABILITY_LABELS[key] ?? key
}

/** 仅用于前端体验层隐藏管理入口；后端仍执行权威 RBAC 校验 */
export function useModelViewer() {
  const { session } = useAuth()
  const user = session?.user
  const canManage = isAdminUser(user)
  const readOnlyRole = user?.role === 'observer' && !canManage
  return { user, canManage, readOnlyRole }
}

function isFormValidationError(err: unknown): boolean {
  return typeof err === 'object' && err !== null && 'errorFields' in err
}

export function ModelRegisterModal({
  open,
  initialStorageRef,
  initialSha256,
  onCancel,
  onSuccess,
}: {
  open: boolean
  initialStorageRef?: string
  initialSha256?: string
  onCancel: () => void
  onSuccess: (created: ModelArtifact) => void
}) {
  const [form] = Form.useForm()
  const { projects } = useProjectContext()
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!open) return
    setError(null)
    form.resetFields()
    form.setFieldsValue({
      version: '1.0',
      storage_ref: initialStorageRef ?? '',
      expected_sha256: initialSha256 ?? '',
      capabilities: [],
    })
  }, [open, initialStorageRef, initialSha256, form])

  const submit = async () => {
    try {
      const values = await form.validateFields()
      setSubmitting(true)
      setError(null)
      const payload = {
        name: String(values.name).trim(),
        version: String(values.version).trim(),
        storage_ref: String(values.storage_ref).trim(),
        capabilities: (values.capabilities ?? []) as string[],
        ...(values.description ? { description: String(values.description).trim() } : {}),
        ...(values.family ? { family: String(values.family).trim() } : {}),
        ...(values.source ? { source: String(values.source).trim() } : {}),
        ...(values.architecture ? { architecture: String(values.architecture).trim() } : {}),
        ...(values.quantization ? { quantization: String(values.quantization).trim() } : {}),
        ...(values.context_length ? { context_length: Number(values.context_length) } : {}),
        ...(values.expected_sha256 ? { expected_sha256: String(values.expected_sha256).trim().toLowerCase() } : {}),
        ...(values.project_ref ? { project_ref: values.project_ref as string } : {}),
      }
      const created = await registerModel(payload)
      setSubmitting(false)
      onSuccess(created)
    } catch (err) {
      if (isFormValidationError(err)) return
      setSubmitting(false)
      setError(errorMessage(err))
    }
  }

  return (
    <Modal
      open={open}
      title="登记本地模型（GGUF）"
      okText="确认登记"
      cancelText="取消"
      confirmLoading={submitting}
      onOk={() => void submit()}
      onCancel={onCancel}
      width={660}
      destroyOnHidden
    >
      <Alert
        type="info"
        showIcon
        style={{ marginBottom: 12 }}
        message="只登记受控存储目录中已经存在的 GGUF 文件"
        description="storage_ref 必须是模型存储根目录内的相对路径；不会上传/下载权重，也不会将绝对路径写入数据库。登记只校验文件格式与哈希，不代表已通过真实推理验证。"
      />
      {error ? <Alert type="error" showIcon style={{ marginBottom: 12 }} message="登记失败" description={error} /> : null}
      <Form form={form} layout="vertical" preserve={false}>
        <Form.Item name="name" label="模型名称" rules={[{ required: true, whitespace: true, message: '请输入模型名称' }]}>
          <Input placeholder="例如 Qwen3-8B-GGUF" maxLength={200} />
        </Form.Item>
        <Form.Item
          name="storage_ref"
          label="存储相对路径（storage_ref）"
          rules={[{ required: true, whitespace: true, message: '请输入模型文件相对路径' }]}
          extra="仅填写相对于配置目录 MODEL_STORAGE_ROOT 的路径，例如 qwen/model.gguf；禁止绝对路径、盘符、反斜杠与 .."
        >
          <Input placeholder="models/qwen3-8b-q4_k_m.gguf" maxLength={512} />
        </Form.Item>
        <div className="form-row-2">
          <Form.Item name="version" label="版本" rules={[{ required: true, whitespace: true, message: '请输入版本' }]}>
            <Input placeholder="1.0" maxLength={64} />
          </Form.Item>
          <Form.Item name="source" label="来源说明">
            <Input placeholder="例如 本地导入 / 团队共享" maxLength={200} />
          </Form.Item>
        </div>
        <div className="form-row-2">
          <Form.Item name="family" label="模型家族">
            <Input placeholder="例如 qwen3" maxLength={120} />
          </Form.Item>
          <Form.Item name="architecture" label="架构">
            <Input placeholder="例如 llama / qwen2" maxLength={120} />
          </Form.Item>
        </div>
        <div className="form-row-2">
          <Form.Item name="quantization" label="量化">
            <Input placeholder="例如 Q4_K_M" maxLength={64} />
          </Form.Item>
          <Form.Item name="context_length" label="上下文长度">
            <InputNumber min={128} max={131072} style={{ width: '100%' }} placeholder="例如 4096" />
          </Form.Item>
        </div>
        <Form.Item
          name="expected_sha256"
          label="期望 SHA-256（可选）"
          rules={[{ pattern: /^[0-9a-fA-F]{64}$/, message: 'SHA-256 必须为 64 位十六进制' }]}
        >
          <Input placeholder="留空则登记时计算实际哈希" maxLength={64} />
        </Form.Item>
        <Form.Item name="capabilities" label="声明能力（仅声明，尚未核验）">
          <Select mode="multiple" allowClear placeholder="选择该模型声明支持的能力" options={CAPABILITY_OPTIONS.map((item) => ({ value: item.value, label: item.label }))} />
        </Form.Item>
        <Form.Item name="project_ref" label="归属项目（留空 = 全局模型）" extra="项目私有模型仅所属项目成员可读可执行；全局模型登记通常仅全局管理员可操作。">
          <Select
            allowClear
            placeholder="留空表示 GLOBAL 全局模型"
            options={projects.map((project) => ({ value: project.campaign_id, label: `${project.name}（${project.campaign_id}）` }))}
          />
        </Form.Item>
        <Form.Item name="description" label="描述">
          <Input.TextArea rows={2} maxLength={1000} placeholder="可选说明" />
        </Form.Item>
      </Form>
    </Modal>
  )
}