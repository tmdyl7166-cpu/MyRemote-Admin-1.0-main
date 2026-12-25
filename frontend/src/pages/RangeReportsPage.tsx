import { useCallback, useEffect, useState } from 'react'
import { Alert, Button, Descriptions, Select, Space, Tag, Typography, message } from 'antd'
import { DownloadOutlined, FileDoneOutlined, ReloadOutlined } from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import { NotConnected } from '../components/RangeBits'
import { getRangeOverview, getRangeTarget, type RangeTarget, type RangeTargetDetail } from '../services/range'
import { errorMessage } from '../services/http'

/**
 * 独立测试报告：每次生成一份独立记录，不覆盖历史。
 * 当前报告内容 = 目标档案 + 授权范围 + 全部连通检查记录（真实数据），缺什么就写在「未覆盖项」里。
 */
export default function RangeReportsPage() {
  const navigate = useNavigate()
  const [targets, setTargets] = useState<RangeTarget[]>([])
  const [selected, setSelected] = useState<string | undefined>()
  const [detail, setDetail] = useState<RangeTargetDetail | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const overview = await getRangeOverview()
      setTargets(overview.targets)
      if (!selected && overview.targets.length) setSelected(overview.targets[0].target_ref)
      setError(null)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [selected])

  useEffect(() => {
    void load()
  }, [load])

  useEffect(() => {
    if (!selected) return
    void getRangeTarget(selected)
      .then(setDetail)
      .catch((err) => setError(errorMessage(err)))
  }, [selected])

  const buildReport = () => {
    if (!detail) return null
    return {
      报告类型: '靶场检查记录报告（不覆盖历史，每次独立生成）',
      生成时间: new Date().toISOString(),
      测试编号: detail.target_ref,
      项目: detail.project_id ?? '未挂项目',
      靶场: detail.name,
      目标地址: detail.address,
      目标类型: detail.target_type_label,
      授权范围: detail.authorization_scope,
      目标有效期: detail.expires_at,
      最近连通状态: detail.connection_status,
      防御日志接入: detail.defense_log_status,
      连通检查记录: detail.checks.map((c) => ({
        检查编号: c.check_ref,
        结果: c.status,
        耗时ms: c.duration_ms,
        DNS: c.dns,
        TCP: c.tcp,
        TLS: c.tls,
        HTTP: c.http,
        失败原因: c.error,
        时间: c.created_at,
      })),
      未覆盖项: [
        '页面与公开资源采集结果（RANGE-05 未实现）',
        '安全配置检查与无害验证（RANGE-06 未实现）',
        '蓝方检测结果与红蓝对照（日志未接入）',
        'PDF 导出（当前只提供 JSON 下载）',
      ],
    }
  }

  const download = () => {
    const report = buildReport()
    if (!report) {
      message.warning('先选一个目标')
      return
    }
    const blob = new Blob([JSON.stringify(report, null, 2)], { type: 'application/json;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `range-report-${detail?.target_ref}-${Date.now()}.json`
    a.click()
    URL.revokeObjectURL(url)
    message.success('已导出 JSON 报告（内容全部来自真实记录）')
  }

  return (
    <div className="page-wrap">
      <PageHeader
        title="独立测试报告"
        subtitle="每次生成一份独立记录，不覆盖以前的报告。报告里的每个数字都来自目标档案与检查记录。"
        extra={
          <Space>
            <Button icon={<ReloadOutlined />} onClick={() => void load()} loading={loading}>
              刷新
            </Button>
            <Button type="primary" icon={<DownloadOutlined />} onClick={download} disabled={!detail}>
              导出 JSON
            </Button>
          </Space>
        }
      />

      {error && <Alert type="error" showIcon message="加载失败" description={error} style={{ marginBottom: 12 }} />}

      <PanelCard title="选择报告对象" hint="一个目标一份报告；同一目标多次生成会得到多份独立记录">
        <Space wrap>
          <Select
            style={{ minWidth: 380 }}
            value={selected}
            onChange={setSelected}
            options={targets.map((t) => ({ label: `${t.target_ref} · ${t.name}`, value: t.target_ref }))}
            placeholder="选择靶场目标"
          />
          <Button type="link" onClick={() => navigate('/range/targets')}>
            去目标管理
          </Button>
        </Space>
      </PanelCard>

      <NotConnected title="报告还不是「完整测试报告」">
        现在能放进报告的是：目标档案、授权范围、连通检查的全部阶段结果。缺的是采集成果、配置检查结论、蓝方检测结果与红蓝对照——
        这些能力没做，报告里就明确列在「未覆盖项」，不用占位段落充数。PDF 导出未实现，只提供 JSON。
      </NotConnected>

      {detail && (
        <PanelCard title="报告预览" hint="与导出的 JSON 内容一致">
          <Descriptions size="small" column={3} bordered>
            <Descriptions.Item label="测试编号"><span className="mono">{detail.target_ref}</span></Descriptions.Item>
            <Descriptions.Item label="项目">{detail.project_id ?? '未挂项目'}</Descriptions.Item>
            <Descriptions.Item label="靶场">{detail.name}</Descriptions.Item>
            <Descriptions.Item label="目标地址" span={2}><span className="mono">{detail.address}</span></Descriptions.Item>
            <Descriptions.Item label="目标类型">{detail.target_type_label}</Descriptions.Item>
            <Descriptions.Item label="连通状态">{detail.connection_status}</Descriptions.Item>
            <Descriptions.Item label="防御日志">{detail.defense_log_status}</Descriptions.Item>
            <Descriptions.Item label="检查记录数">{detail.checks.length}</Descriptions.Item>
            <Descriptions.Item label="授权范围" span={3}>
              {detail.authorization_scope?.status ? (
                <Space size={4} wrap>
                  <Tag color="blue">{detail.authorization_scope.status}</Tag>
                  <Tag>{detail.authorization_scope.reference ?? '无编号'}</Tag>
                  {(detail.authorization_scope.targets ?? []).map((t) => (
                    <Tag key={t} className="mono">{t}</Tag>
                  ))}
                </Space>
              ) : (
                <Typography.Text type="warning" style={{ fontSize: 12 }}>未登记范围（判定会转人工审核）</Typography.Text>
              )}
            </Descriptions.Item>
          </Descriptions>

          <div style={{ marginTop: 12 }}>
            <Typography.Text strong style={{ fontSize: 13 }}>
              <FileDoneOutlined /> 未覆盖项
            </Typography.Text>
            <ul style={{ margin: '6px 0 0', paddingLeft: 18, fontSize: 13 }}>
              {(buildReport()?.['未覆盖项'] as string[])?.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          </div>
        </PanelCard>
      )}
    </div>
  )
}
