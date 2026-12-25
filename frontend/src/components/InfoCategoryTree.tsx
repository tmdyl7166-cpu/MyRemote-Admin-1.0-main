import { Tag, Typography } from 'antd'
import { CAPABILITY_STATUS_COLOR, type InfoCategorySummary } from '../services/infoCapability'

interface InfoCategoryTreeProps {
  categories: InfoCategorySummary[]
  activeKey?: string
  onSelect?: (key: string) => void
}

/**
 * 12 类信息目录树：左侧固定，详情页复用同一份数据，避免每个页面各写一套分类。
 * 状态来自后端现场推导，不在前端补数字。
 */
export default function InfoCategoryTree({ categories, activeKey, onSelect }: InfoCategoryTreeProps) {
  return (
    <div className="info-tree">
      <div className="info-tree-head">
        <span>信息类别</span>
        <Typography.Text type="secondary" style={{ fontSize: 11 }}>
          共 {categories.length} 类
        </Typography.Text>
      </div>
      {categories.map((category) => {
        const active = category.key === activeKey
        return (
          <button
            key={category.key}
            type="button"
            className={`info-tree-item${active ? ' active' : ''}`}
            onClick={() => onSelect?.(category.key)}
            title={category.purpose}
          >
            <span className="info-tree-code mono">{category.code}</span>
            <span className="info-tree-name">
              {category.name}
              {category.high_sensitivity ? <span className="info-tree-flag">高敏</span> : null}
            </span>
            <Tag
              color={CAPABILITY_STATUS_COLOR[category.capability_status] ?? 'default'}
              style={{ marginInlineEnd: 0, fontSize: 11 }}
            >
              {category.capability_status_label}
            </Tag>
          </button>
        )
      })}
    </div>
  )
}
