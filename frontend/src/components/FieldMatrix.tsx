import { Table, Tag, Typography } from 'antd'

export interface FieldMatrixColumn {
  /** 字段名（未来接口里的字段） */
  key: string
  /** 展示名称 */
  label: string
  /** 数据类型或控件 */
  type: string
  /** 这个字段回答什么问题 */
  note?: string
  /** 是否敏感字段（只展示掩码） */
  sensitive?: boolean
}

interface FieldMatrixProps {
  columns: FieldMatrixColumn[]
  /** 无数据时必须写清楚为什么是 0 条，而不是"暂无数据" */
  emptyReason: string
  title?: string
}

/**
 * 统一字段矩阵：把一个页面未来要展示的每一个字段列全。
 * 现在没有任何行——因为后端还没有对应的业务表/接口，不是加载失败。
 */
export default function FieldMatrix({ columns, emptyReason }: FieldMatrixProps) {
  return (
    <Table
      rowKey="key"
      size="small"
      pagination={false}
      dataSource={columns.map((column, index) => ({ ...column, order: index + 1 }))}
      locale={{ emptyText: emptyReason }}
      columns={[
        { title: '#', dataIndex: 'order', width: 56 },
        {
          title: '字段',
          dataIndex: 'key',
          width: 190,
          render: (value: string) => <span className="mono">{value}</span>,
        },
        {
          title: '展示名称',
          dataIndex: 'label',
          width: 190,
          render: (value: string, row: FieldMatrixColumn) => (
            <span>
              {value}
              {row.sensitive ? <Tag color="red" style={{ marginLeft: 6 }}>敏感</Tag> : null}
            </span>
          ),
        },
        { title: '类型 / 控件', dataIndex: 'type', width: 130 },
        {
          title: '这个字段回答什么',
          dataIndex: 'note',
          render: (value?: string) => value ?? <Typography.Text type="secondary">—</Typography.Text>,
        },
      ]}
      footer={() => (
        <Typography.Text type="secondary" style={{ fontSize: 12 }}>
          共 {columns.length} 个字段位 · 数据行：{emptyReason}
        </Typography.Text>
      )}
    />
  )
}
