import { InboxOutlined } from '@ant-design/icons'
import { Alert, Empty, Spin, theme } from 'antd'
import type { ReactNode } from 'react'
import { errorMessage } from '../api/errors'

interface Props {
  loading: boolean
  error: unknown
  empty?: boolean
  emptyText?: string
  emptyAction?: ReactNode // 空清單時下一步要做什麼，例如「去找球場」按鈕
  children: ReactNode
}

/** 統一處理載入中、錯誤、空清單三種狀態，畫面不可空白。 */
export function PageState({ loading, error, empty, emptyText = '目前沒有資料', emptyAction, children }: Props) {
  const { token } = theme.useToken()
  if (loading) return <Spin style={{ display: 'block', margin: '48px auto' }} />
  if (error) return <Alert type="error" showIcon message={errorMessage(error)} />
  if (empty) {
    return (
      <Empty
        image={<InboxOutlined style={{ fontSize: 56, color: token.colorTextQuaternary }} />}
        imageStyle={{ height: 64 }}
        description={emptyText}
        style={{ margin: '40px 0' }}
      >
        {emptyAction}
      </Empty>
    )
  }
  return <>{children}</>
}
