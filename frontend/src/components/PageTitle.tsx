import { Tag, Typography } from 'antd'
import type { ReactNode } from 'react'

interface Props {
  title: string
  code?: string // 畫面編號，例如 S-04
  extra?: ReactNode // 右側操作，例如新增按鈕
}

/** 每張畫面的標題，統一字級與間距。 */
export function PageTitle({ title, code, extra }: Props) {
  return (
    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 }}>
      <Typography.Title level={4} style={{ margin: 0 }}>
        {code && <Tag color="blue">{code}</Tag>}
        {title}
      </Typography.Title>
      {extra}
    </div>
  )
}
