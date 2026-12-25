import { Button, Space, Tag, Typography } from 'antd'
import { DownloadOutlined, FileZipOutlined, InboxOutlined } from '@ant-design/icons'

export interface ArtifactPlatformProfile {
  platform: string
  label: string
  package_types: string[]
  status: string
  status_label: string
  fields: { key: string; label: string }[]
  note?: string
}

interface ArtifactCardProps {
  profile: ArtifactPlatformProfile
  /** 已存在的文件数：没有构建能力时恒为 0 */
  artifacts?: number
}

const PLATFORM_COLOR: Record<string, string> = {
  Android: 'green',
  iOS: 'geekblue',
  Windows: 'blue',
  Browser: 'purple',
}

/**
 * 跨平台载体/软件文件卡片：HTML、APK/AAB、IPA、EXE/DLL/MSI/MSIX 共用一张卡片，
 * 不为三个平台各写一套组件。文件数为 0 时明确写「未构建」。
 */
export default function ArtifactCard({ profile, artifacts = 0 }: ArtifactCardProps) {
  const built = artifacts > 0
  return (
    <div className="artifact-card">
      <div className="artifact-card-head">
        <Space size={8}>
          <FileZipOutlined style={{ fontSize: 18, color: '#2563eb' }} />
          <Typography.Text strong>{profile.label}</Typography.Text>
          <Tag color={PLATFORM_COLOR[profile.platform] ?? 'default'}>{profile.platform}</Tag>
        </Space>
        <Tag color={built ? 'green' : 'default'}>{built ? `已构建 ${artifacts} 个` : profile.status_label}</Tag>
      </div>
      <div className="artifact-card-types">
        {profile.package_types.map((type) => (
          <Tag key={type} className="mono">
            {type}
          </Tag>
        ))}
      </div>
      <ul className="artifact-card-fields">
        {profile.fields.map((field) => (
          <li key={field.key}>
            <span>{field.label}</span>
            <Typography.Text type="secondary" className="mono" style={{ fontSize: 11 }}>
              {field.key}
            </Typography.Text>
          </li>
        ))}
      </ul>
      {profile.note && (
        <Typography.Text type="secondary" style={{ fontSize: 12 }}>
          {profile.note}
        </Typography.Text>
      )}
      <div className="artifact-card-foot">
        <Space>
          <Button size="small" icon={<DownloadOutlined />} disabled>
            下载文件
          </Button>
          <Button size="small" icon={<InboxOutlined />} disabled>
            查看档案
          </Button>
        </Space>
        <Typography.Text type="secondary" style={{ fontSize: 11 }}>
          {built ? '' : '没有文件可下载：构建能力未实现'}
        </Typography.Text>
      </div>
    </div>
  )
}
