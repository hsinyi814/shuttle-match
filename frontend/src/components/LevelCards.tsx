import { CheckCircleFilled } from '@ant-design/icons'
import { Typography, theme } from 'antd'
import type { Level } from '../api/types'

interface Props {
  levels: Level[]
  value?: number // 目前選的分級 id
  onChange?: (id: number) => void
}

/**
 * 分級選擇：每一級是一張可以整張點的卡片，選中的有主色邊框、淡色底與打勾。
 * 給 antd Form.Item 用（有 value 與 onChange），所以可以直接放在 Form.Item 裡。
 */
export function LevelCards({ levels, value, onChange }: Props) {
  const { token } = theme.useToken()

  return (
    <div role="radiogroup" style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
      {levels.map((l) => {
        const selected = l.id === value
        return (
          <div
            key={l.id}
            role="radio"
            aria-checked={selected}
            tabIndex={0}
            onClick={() => onChange?.(l.id)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault()
                onChange?.(l.id)
              }
            }}
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              gap: 12,
              padding: '10px 14px',
              cursor: 'pointer',
              borderRadius: token.borderRadiusLG,
              background: selected ? token.colorPrimaryBg : token.colorBgContainer,
              border: `1.5px solid ${selected ? token.colorPrimary : token.colorBorderSecondary}`,
              transition: 'border-color 0.15s, background 0.15s',
            }}
          >
            <div style={{ minWidth: 0 }}>
              <Typography.Text strong>{l.name}</Typography.Text>
              {l.description && (
                <div>
                  <Typography.Text type="secondary" style={{ fontSize: 13 }}>
                    {l.description}
                  </Typography.Text>
                </div>
              )}
            </div>
            {selected && <CheckCircleFilled style={{ color: token.colorPrimary, fontSize: 20 }} />}
          </div>
        )
      })}
    </div>
  )
}
