import { Button, Popconfirm } from 'antd'
import type { ReactNode } from 'react'

interface Props {
  children: ReactNode
  confirmTitle: string // 例如「確定要取消這筆預約嗎？」
  onConfirm: () => void | Promise<void>
  danger?: boolean // 預設 true：取消預約、取消邀約等危險操作
  loading?: boolean
}

/** 危險操作的按鈕，按下後先跳確認視窗。 */
export function ConfirmButton({ children, confirmTitle, onConfirm, danger = true, loading }: Props) {
  return (
    <Popconfirm title={confirmTitle} okText="確定" cancelText="返回" onConfirm={onConfirm}>
      <Button danger={danger} loading={loading}>
        {children}
      </Button>
    </Popconfirm>
  )
}
