import { Button, Card, List, Pagination, Space, Typography, message } from 'antd'
import { useCallback, useEffect, useRef, useState } from 'react'
import { listUsers, setUserStatus } from '../api/admin'
import { errorMessage } from '../api/errors'
import type { User } from '../api/types'
import { PageState } from '../components/PageState'
import { PageTitle } from '../components/PageTitle'

// S-15 球場方審核：列出待審核的球場方並核准（pending 改 active，UC-14、BR-13）。
// docs/02：不通過則不操作，帳號維持待審核，所以沒有退回按鈕。
export function S15OwnerApproval() {
  const [items, setItems] = useState<User[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [pageSize, setPageSize] = useState(20)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<unknown>(null)
  const [approvingId, setApprovingId] = useState<number | null>(null)
  const loadSeq = useRef(0)

  // replace：換頁或第一次載入，失敗顯示整頁錯誤；refresh：核准後重新載入，失敗只提示
  const load = useCallback(async (p: number, mode: 'replace' | 'refresh') => {
    const seq = ++loadSeq.current
    if (mode === 'replace') {
      setLoading(true)
      setError(null)
    }
    try {
      const res = await listUsers({ role: 'venue_owner', status: 'pending', page: p })
      if (seq !== loadSeq.current) return
      // 核准完這頁已經空了，改看最後一頁
      const lastPage = Math.max(1, Math.ceil(res.total / res.page_size))
      if (res.items.length === 0 && p > lastPage) {
        setPage(lastPage)
        return
      }
      setItems(res.items)
      setTotal(res.total)
      setPageSize(res.page_size)
      setError(null)
    } catch (e) {
      if (seq !== loadSeq.current) return
      if (mode === 'replace') setError(e)
      else message.error(errorMessage(e))
    } finally {
      if (seq === loadSeq.current) setLoading(false)
    }
  }, [])

  useEffect(() => {
    load(page, 'replace')
  }, [page, load])

  const approve = async (u: User) => {
    setApprovingId(u.id)
    try {
      await setUserStatus(u.id, 'active')
      message.success(`已核准 ${u.nickname}`)
      // 先從畫面移除，重新載入失敗時也不會留下已核准的帳號
      setItems((prev) => prev.filter((x) => x.id !== u.id))
      setTotal((t) => Math.max(0, t - 1))
    } catch (e) {
      message.error(errorMessage(e))
    }
    await load(page, 'refresh')
    setApprovingId(null)
  }

  return (
    <>
      <PageTitle code="S-15" title="球場方審核" />
      <Typography.Paragraph type="secondary">
        球場方帳號核准後才能上架場地；不核准就不用操作，帳號會維持待審核。
      </Typography.Paragraph>
      <PageState loading={loading} error={error} empty={items.length === 0} emptyText="目前沒有待審核的球場方">
        <Card size="small">
          <List
            dataSource={items}
            renderItem={(u) => (
              <List.Item
                actions={[
                  <Button
                    key="approve"
                    type="primary"
                    loading={approvingId === u.id}
                    disabled={approvingId !== null}
                    onClick={() => approve(u)}
                  >
                    核准
                  </Button>,
                ]}
              >
                <Space direction="vertical" size={0}>
                  <Typography.Text strong>{u.nickname}</Typography.Text>
                  <Typography.Text type="secondary">帳號 {u.account}</Typography.Text>
                </Space>
              </List.Item>
            )}
          />
        </Card>
        {total > pageSize && (
          <Space direction="vertical" align="center" style={{ width: '100%', marginTop: 12 }}>
            <Pagination simple current={page} pageSize={pageSize} total={total} showSizeChanger={false} onChange={setPage} />
            <Typography.Text type="secondary">共 {total} 筆</Typography.Text>
          </Space>
        )}
      </PageState>
    </>
  )
}
