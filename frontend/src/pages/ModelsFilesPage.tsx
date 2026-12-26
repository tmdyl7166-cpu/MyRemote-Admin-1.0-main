import { useMemo, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { Alert, App, Button, Space, Table, Tag, type TableColumnsType } from 'antd'
import { PlusOutlined, ScanOutlined } from '@ant-design/icons'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import StatCard from '../components/StatCard'
import { FeatureStatusTag } from '../components/UnifiedStatusTag'
import { PageEmpty } from '../components/PageStates'
import {
  ModelRegisterModal,
  ModelStatusTag,
  formatBytes,
  formatTime,
  shortHash,
  useModelViewer,
} from '../components/models/ModelsShared'
import { findPageCapability } from '../config/pageCapabilities'
import { errorMessage } from '../services/http'
import { scanModels, type ModelScanItem, type ModelScanResult } from '../services/models'

export default function ModelsFilesPage() {
  const location = useLocation()
  const page = findPageCapability(location.pathname)
  const { message } = App.useApp()
  const { canManage } = useModelViewer()

  const [scanResult, setScanResult] = useState<ModelScanResult | null>(null)
  const [scanning, setScanning] = useState(false)
  const [scanError, setScanError] = useState<string | null>(null)
  const [registerOpen, setRegisterOpen] = useState(false)
  const [prefill, setPrefill] = useState<{ storageRef?: string; sha256?: string }>({})

  const runScan = async () => {
    setScanning(true)
    setScanError(null)
    try {
      const result = await scanModels()
      setScanResult(result)
    } catch (err) {
      setScanError(errorMessage(err))
    } finally {
      setScanning(false)
    }
  }

  const summary = useMemo(() => {
    const items = scanResult?.items ?? []
    return {
      total: items.length,
      valid: items.filter((item) => item.valid).length,
      registered: items.filter((item) => item.registered).length,
      duplicate: items.filter((item) => item.duplicate).length,
      invalid: items.filter((item) => !item.valid).length,
    }
  }, [scanResult])

  const openRegister = (item?: ModelScanItem) => {
    setPrefill(item ? { storageRef: item.storage_ref, sha256: item.sha256 ?? undefined } : {})
    setRegisterOpen(true)
  }

  const columns: TableColumnsType<ModelScanItem> = [
    {
      title: '文件（相对存储路径）',
      key: 'file',
      render: (_: unknown, row) => (
        <div>
          <div><b>{row.file_name}</b></div>
          <div className="mono muted">{row.storage_ref}</div>
        </div>
      ),
    },
    { title: '大小', dataIndex: 'file_size', width: 110, render: (value: number | null) => formatBytes(value) },
    {
      title: '格式',
      key: 'format',
      width: 120,
      render: (_: unknown, row) => `${row.format || '—'}${row.format_version !== null && row.format_version !== undefined ? ` v${row.format_version}` : ''}`,
    },
    {
      title: 'SHA-256',
      dataIndex: 'sha256',
      width: 160,
      render: (value: string | null) => (value ? <span className="mono" title={value}>{shortHash(value)}</span> : '—'),
    },
    {
      title: '文件校验',
      key: 'valid',
      width: 120,
      render: (_: unknown, row) => (
        <ModelStatusTag status={row.valid ? 'AVAILABLE' : 'ERROR'} label={row.valid ? '校验通过' : '不可用'} />
      ),
    },
    {
      title: '登记状态',
      key: 'registration',
      width: 180,
      render: (_: unknown, row) => {
        if (row.registered) return <Tag color="green" data-status="REGISTERED">已登记</Tag>
        if (row.duplicate) {
          const target = row.duplicate_of?.artifact_ref || row.duplicate_of?.version_ref || '已存在相同哈希'
          return <Tag color="gold" data-status="DUPLICATE">重复：{target}</Tag>
        }
        return <Tag data-status="UNREGISTERED">未登记</Tag>
      },
    },
    {
      title: '问题说明',
      key: 'error',
      width: 220,
      render: (_: unknown, row) =>
        row.error_code ? (
          <span>
            <span className="mono">{row.error_code}</span>
            {row.error_message ? `：${row.error_message}` : ''}
          </span>
        ) : (
          '—'
        ),
    },
    {
      title: '操作',
      key: 'actions',
      width: 130,
      fixed: 'right',
      render: (_: unknown, row) => {
        if (!canManage) return <span className="muted">仅管理员可登记</span>
        const blocked = row.registered || !row.valid || !row.supported
        const label = row.registered ? '已登记' : !row.valid || !row.supported ? '不可登记' : '登记此文件'
        return (
          <Button size="small" type={blocked ? 'default' : 'primary'} disabled={blocked} onClick={() => openRegister(row)}>
            {label}
          </Button>
        )
      },
    },
  ]

  return (
    <div className="page-wrap models-files-page" data-page-id={page?.id ?? 'models-files'}>
      <PageHeader
        title="模型文件管理"
        subtitle="扫描受控模型存储目录、校验 GGUF 文件并登记（不提供任意路径传入、不上传大文件）"
        extra={
          <Space wrap>
            {page ? <FeatureStatusTag status={page.featureStatus} /> : null}
            {canManage ? (
              <>
                <Button icon={<PlusOutlined />} onClick={() => openRegister()}>
                  手动登记
                </Button>
                <Button type="primary" icon={<ScanOutlined />} loading={scanning} onClick={() => void runScan()}>
                  扫描受控存储目录
                </Button>
              </>
            ) : null}
          </Space>
        }
      />

      <Alert
        type="info"
        showIcon
        style={{ marginBottom: 16 }}
        message="模型文件只从后端配置的受控存储根目录读取"
        description="扫描接口不接收客户端传入的路径，只返回相对 storage_ref、大小与哈希，不返回服务器绝对路径。首次扫描可能创建空的存储目录（若不存在），不会下载或创建任何模型文件。.gguf 文件已被 .gitignore 排除。"
      />

      {!canManage ? (
        <Alert
          type="info"
          showIcon
          style={{ marginBottom: 16 }}
          message="扫描与登记仅向具备 model.manage 权限的管理员开放"
          description="只读角色可查看列表与详情页面；文件扫描和登记由后端 RBAC 校验并拒绝未授权请求。"
        />
      ) : null}

      {scanError ? (
        <Alert
          type="error"
          showIcon
          style={{ marginBottom: 16 }}
          message="扫描模型存储目录失败"
          description={scanError}
          action={<Button size="small" onClick={() => void runScan()}>重试</Button>}
        />
      ) : null}

      {!scanResult && !scanning && canManage ? (
        <PanelCard title="尚未扫描模型存储目录">
          <PageEmpty description="点击「扫描受控存储目录」读取真实目录结果；本页面不会自动触发扫描或伪造文件列表。">
            <Button type="primary" icon={<ScanOutlined />} onClick={() => void runScan()}>
              扫描受控存储目录
            </Button>
          </PageEmpty>
        </PanelCard>
      ) : null}

      {!scanResult && !scanning && !canManage ? (
        <PanelCard title="模型文件扫描结果">
          <PageEmpty description="当前账号没有扫描权限；如需登记模型，请联系管理员在模型文件管理页操作。">
            <Link to="/models">返回模型总览</Link>
          </PageEmpty>
        </PanelCard>
      ) : null}

      {scanResult ? (
        <>
          {!scanResult.storage_available ? (
            <Alert
              type="error"
              showIcon
              style={{ marginBottom: 16 }}
              message="模型存储目录不可用"
              description={`${scanResult.error_code ?? 'MODEL_STORAGE_UNAVAILABLE'}：${scanResult.detail ?? '请检查后端 MODEL_STORAGE_ROOT 配置'}`}
            />
          ) : (
            <Alert
              type="success"
              showIcon
              style={{ marginBottom: 16 }}
              message={`扫描完成 · ${formatTime(scanResult.scanned_at)}`}
              description={scanResult.detail || '受控存储目录可读；校验结果来自真实文件头与 SHA-256。'}
            />
          )}

          <div className="stat-grid p2-stat-grid">
            <StatCard title="扫描到的文件" value={summary.total} />
            <StatCard title="校验通过" value={summary.valid} color="#16a34a" />
            <StatCard title="已登记" value={summary.registered} color="#2563eb" />
            <StatCard title="无效 / 重复" value={`${summary.invalid} / ${summary.duplicate}`} color={summary.invalid > 0 ? '#dc2626' : '#64748b'} />
          </div>

          {(scanResult.truncated || scanResult.skipped_symlinks > 0) ? (
            <Alert
              type="warning"
              showIcon
              style={{ marginBottom: 16 }}
              message="扫描结果存在限制提示"
              description={
                <>
                  {scanResult.truncated ? '文件数量超过扫描上限，结果已截断，仅展示部分文件。 ' : ''}
                  {scanResult.skipped_symlinks > 0 ? `检测到并跳过 ${scanResult.skipped_symlinks} 个符号链接，防止越界读取。` : ''}
                </>
              }
            />
          ) : null}

          <PanelCard
            title="扫描结果"
            hint={`共 ${summary.total} 个 .gguf 文件`}
            extra={
              canManage ? (
                <Button size="small" icon={<ScanOutlined />} loading={scanning} onClick={() => void runScan()}>
                  重新扫描
                </Button>
              ) : undefined
            }
          >
            {scanResult.items.length === 0 ? (
              <PageEmpty description="受控存储目录中暂无 .gguf 模型文件；不会自动下载模型，请管理员手动放置合法 GGUF 文件后重新扫描。" />
            ) : (
              <Table<ModelScanItem>
                rowKey="storage_ref"
                size="small"
                loading={scanning}
                columns={columns}
                dataSource={scanResult.items}
                pagination={{ pageSize: 20, showSizeChanger: false }}
                scroll={{ x: 1080 }}
              />
            )}
          </PanelCard>
        </>
      ) : null}

      {scanning && !scanResult ? (
        <PanelCard title="正在扫描">
          <div className="page-state" role="status" aria-live="polite">
            <span>正在扫描受控存储目录并校验文件哈希…</span>
          </div>
        </PanelCard>
      ) : null}

      <ModelRegisterModal
        open={registerOpen}
        initialStorageRef={prefill.storageRef}
        initialSha256={prefill.sha256}
        onCancel={() => setRegisterOpen(false)}
        onSuccess={(created) => {
          setRegisterOpen(false)
          message.success(`模型 ${created.name} 已登记（${created.model_ref}）`)
          // 登记成功后重新扫描，让 registered / duplicate 状态来自真实后端
          void runScan()
        }}
      />
    </div>
  )
}