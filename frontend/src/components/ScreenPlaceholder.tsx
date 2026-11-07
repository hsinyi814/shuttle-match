import { Card, Tag, Typography } from 'antd'

interface Props {
  code: string // 畫面編號，例如 S-04
  title: string
  apis: string[] // 對應的 API，見 docs/04
}

/** 尚未實作的畫面佔位。實作時整個換掉，但保留畫面編號與 API 對照。 */
export function ScreenPlaceholder({ code, title, apis }: Props) {
  return (
    <Card>
      <Typography.Title level={4} style={{ marginTop: 0 }}>
        <Tag color="blue">{code}</Tag>
        {title}
      </Typography.Title>
      <Typography.Paragraph type="secondary">
        尚未實作。需求見 docs/02 第 3 章，API 見 docs/04。
      </Typography.Paragraph>
      {apis.map((a) => (
        <div key={a}>
          <code>{a}</code>
        </div>
      ))}
    </Card>
  )
}
