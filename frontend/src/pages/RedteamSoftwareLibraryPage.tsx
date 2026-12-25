import { useCallback, useEffect, useState } from 'react'
import { Alert, Button, Col, Row, Space, Spin, Table, Tag, Typography } from 'antd'
import { ArrowLeftOutlined, ReloadOutlined } from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import PageHeader from '../components/PageHeader'
import PanelCard from '../components/PanelCard'
import PreviewOnlyBanner from '../components/PreviewOnlyBanner'
import ArtifactCard from '../components/ArtifactCard'
import FieldMatrix from '../components/FieldMatrix'
import { errorMessage } from '../services/http'
import { getInfoCategory, type InfoCategoryDetail } from '../services/infoCapability'

/**
 * 跨平台软件档案（I09 应用信息的子区域）。
 * Android / iOS / Windows 共用同一套档案字段，不建三个软件管理模块。
 * 当前没有任何构建产物：三张卡片都是「未构建」。
 */
export default function RedteamSoftwareLibraryPage() {
  const navigate = useNavigate()
  const [data, setData] = useState<InfoCategoryDetail | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      setData(await getInfoCategory('application'))
      setError(null)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  const profiles = data?.platform_profiles ?? []

  return (
    <div className="page-wrap">
      <PageHeader
        title="跨平台软件档案"
        subtitle="APK / AAB、IPA、EXE / DLL / MSI / MSIX 共用一套软件档案：包名、版本、签名、权限、组件、依赖与静态分析摘要。属于 I09 应用信息的子区域，不另建第二套分类。"
        extra={
          <Space>
            <Button icon={<ArrowLeftOutlined />} onClick={() => navigate('/redteam/info-capabilities/application')}>
              返回 I09 应用信息
            </Button>
            <Button icon={<ReloadOutlined />} loading={loading} onClick={() => void load()}>
              刷新
            </Button>
          </Space>
        }
      />

      <PreviewOnlyBanner
        title="软件文件库只有档案结构，没有任何安装包"
        gaps={[
          '没有构建服务：APK / IPA / EXE 都产不出来，也没有产物存储目录',
          '没有静态分析器：签名、权限、组件、依赖这些字段暂时只能留空',
          '仓库里 clients/windows/agent.py 只是设备代理源码，不是可分发的安装包',
        ]}
      >
        三个平台的卡片都显示「未构建」，下载与查看档案按钮不可用。
        将来接入构建与静态分析后，同一张卡片直接显示真实文件名、签名摘要与哈希。
      </PreviewOnlyBanner>

      {error && <Alert type="error" showIcon message="软件档案结构加载失败" description={error} style={{ marginBottom: 12 }} />}

      <Spin spinning={loading}>
        <Row gutter={[12, 12]} style={{ marginBottom: 12 }}>
          {profiles.map((profile) => (
            <Col xs={24} md={12} xl={8} key={profile.platform}>
              <ArtifactCard profile={profile} artifacts={0} />
            </Col>
          ))}
          {!profiles.length && !loading && (
            <Col span={24}>
              <Alert type="info" showIcon message="后端没有返回平台档案" description="I09 类别应当声明 Android / iOS / Windows 三个平台档案，请核对 /api/v1/redteam/info/capabilities/application。" />
            </Col>
          )}
        </Row>

        <PanelCard title="I09 统一字段" hint="每个平台的专属字段都落在这套统一结构里">
          <FieldMatrix
            columns={(data?.fields ?? []).map((field) => ({
              key: field.key,
              label: field.label,
              type: field.type,
              note: field.note,
            }))}
            emptyReason="0 条：应用信息能力尚未实现，没有任何软件档案记录"
          />
        </PanelCard>

        <PanelCard title="软件包详情将来包含什么" hint="每个平台点开一份档案都能看到这些区块">
          <Table
            rowKey="section"
            size="small"
            pagination={false}
            dataSource={[
              { section: '基础信息', detail: '应用名称、平台、包名 / Bundle ID、版本、文件大小、SHA-256' },
              { section: '文件结构', detail: 'APK/AAB 目录、IPA Payload、EXE 节区与资源' },
              { section: '签名信息', detail: '签名方案、证书指纹、是否自签（只展示指纹，不导出私钥）' },
              { section: '权限与组件', detail: 'APK 权限、Entitlements、Manifest 权限、Activity / Service / Receiver' },
              { section: '依赖信息', detail: '公开依赖清单、SDK 与第三方库版本' },
              { section: '静态分析摘要', detail: '结构、组件、风险项结论（不做动态执行）' },
              { section: '风险提示', detail: '默认配置、明文通信、导出组件等观察到的问题' },
              { section: '分析历史', detail: '每次分析的版本、时间、结论，独立追加不覆盖' },
              { section: '证据关联', detail: '证据编号、哈希校验状态、留存位置与期限' },
            ]}
            columns={[
              { title: '区块', dataIndex: 'section', width: 160 },
              { title: '包含内容', dataIndex: 'detail' },
            ]}
          />
        </PanelCard>

        <PanelCard title="与测试载体中心的关系" hint="软件档案描述软件本身；载体描述这一次测试用什么">
          <Typography.Paragraph style={{ fontSize: 13, marginBottom: 8 }}>
            测试载体生成中心（<span className="mono">/app-factory</span>）负责一次测试的载体选择、授权内容与能力匹配；
            这一页负责被测 / 待测软件的档案本身。两者共用平台与字段定义，但记录对象不同：
            一份软件档案可以被多次测试引用。
          </Typography.Paragraph>
          <Space wrap>
            <Button size="small" onClick={() => navigate('/app-factory')}>打开测试载体生成中心</Button>
            <Button size="small" onClick={() => navigate('/redteam/info-capabilities')}>打开信息获取能力</Button>
          </Space>
        </PanelCard>
      </Spin>
    </div>
  )
}
