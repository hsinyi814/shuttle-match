import { Card, Input, List, Typography } from 'antd'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { searchVenues } from '../api/venues'
import type { VenueListItem } from '../api/types'
import { Money } from '../components/Money'
import { PageState } from '../components/PageState'
import { PageTitle } from '../components/PageTitle'

// S-03 首頁：附近球場。GPS 排序（lat、lng）尚未接，先做關鍵字搜尋。
export function S03Home() {
  const [q, setQ] = useState('')
  const [items, setItems] = useState<VenueListItem[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<unknown>(null)

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    setError(null)
    searchVenues({ q })
      .then((res) => !cancelled && setItems(res.items))
      .catch((e) => !cancelled && setError(e))
      .finally(() => !cancelled && setLoading(false))
    return () => {
      cancelled = true
    }
  }, [q])

  return (
    <>
      <PageTitle code="S-03" title="附近球場" />
      <Input.Search placeholder="搜尋球場名稱" allowClear onSearch={setQ} style={{ marginBottom: 16 }} />
      <PageState loading={loading} error={error} empty={items.length === 0} emptyText="找不到符合的球場">
        <List
          dataSource={items}
          renderItem={(v) => (
            <Link to={`/venues/${v.id}`}>
              <Card size="small" style={{ marginBottom: 12 }}>
                <Typography.Text strong>{v.name}</Typography.Text>
                <div>{v.address}</div>
                <Typography.Text type="secondary">
                  {v.distance_km !== undefined && `${v.distance_km} 公里 · `}
                  {v.min_price !== null && (
                    <>
                      最低 <Money value={v.min_price} />
                    </>
                  )}
                </Typography.Text>
              </Card>
            </Link>
          )}
        />
      </PageState>
    </>
  )
}
