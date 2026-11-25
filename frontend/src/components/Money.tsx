import { Typography } from 'antd'
import { formatMoney } from '../utils/format'

/** 金額顯示，例如「1,200 元」。畫面一律用這個元件，不要自己格式化金額。strong 時用球場綠強調。 */
export function Money({ value, strong }: { value: number; strong?: boolean }) {
  return (
    <Typography.Text strong={strong} type={strong ? 'success' : undefined}>
      {formatMoney(value)}
    </Typography.Text>
  )
}
