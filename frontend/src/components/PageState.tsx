import { Alert, Empty, Spin } from 'antd'
import type { ReactNode } from 'react'
import { errorMessage } from '../api/errors'

interface Props {
  loading: boolean
  error: unknown
  empty?: boolean
  emptyText?: string
  children: ReactNode
}

/** 統一處理載入中、錯誤、空清單三種狀態，畫面不可空白。 */
export function PageState({ loading, error, empty, emptyText = '目前沒有資料', children }: Props) {
  if (loading) return <Spin style={{ display: 'block', margin: '48px auto' }} />
  if (error) return <Alert type="error" showIcon message={errorMessage(error)} />
  if (empty) return <Empty description={emptyText} />
  return <>{children}</>
}
