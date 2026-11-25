import { EnvironmentOutlined } from '@ant-design/icons'
import { Alert, Button, Card, Input, List, Tag, Typography } from 'antd'
import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { searchVenues } from '../api/venues'
import type { VenueListItem } from '../api/types'
import { Money } from '../components/Money'
import { PageState } from '../components/PageState'
import { PageTitle } from '../components/PageTitle'

interface Coords {
  lat: number
  lng: number
}

type GeoState = { status: 'locating' } | { status: 'ok'; coords: Coords } | { status: 'unavailable'; reason: string }

const GEO_TIMEOUT_MS = 8000

const geoFailureReason = (e: GeolocationPositionError) =>
  e.code === e.PERMISSION_DENIED ? '你沒有允許定位' : e.code === e.TIMEOUT ? '定位逾時' : '無法取得目前位置'

// S-03 首頁：附近球場。取得定位後依距離由近到遠排序；沒有定位時退回只用關鍵字搜尋。
export function S03Home() {
  const [q, setQ] = useState('')
  const [geo, setGeo] = useState<GeoState>({ status: 'locating' })
  const [items, setItems] = useState<VenueListItem[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<unknown>(null)

  const locate = useCallback(() => {
    if (!('geolocation' in navigator)) {
      setGeo({ status: 'unavailable', reason: '這個瀏覽器不支援定位' })
      return
    }
    setGeo({ status: 'locating' })
    navigator.geolocation.getCurrentPosition(
      (pos) => setGeo({ status: 'ok', coords: { lat: pos.coords.latitude, lng: pos.coords.longitude } }),
      (e) => setGeo({ status: 'unavailable', reason: geoFailureReason(e) }),
      { timeout: GEO_TIMEOUT_MS, maximumAge: 5 * 60 * 1000 },
    )
  }, [])

  // 進首頁就要定位；不等定位結果，先用關鍵字載入清單，定位到了再重新排序
  useEffect(() => {
    locate()
  }, [locate])

  const coords = geo.status === 'ok' ? geo.coords : undefined
  const lat = coords?.lat
  const lng = coords?.lng

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    setError(null)
    searchVenues({ q, lat, lng })
      .then((res) => !cancelled && setItems(res.items))
      .catch((e) => !cancelled && setError(e))
      .finally(() => !cancelled && setLoading(false))
    return () => {
      cancelled = true
    }
  }, [q, lat, lng])

  return (
    <>
      <PageTitle code="S-03" title="附近球場" />
      {geo.status === 'unavailable' && (
        <Alert
          type="info"
          showIcon
          style={{ marginBottom: 12 }}
          message={`${geo.reason}，球場不會依距離排序`}
          action={<Button size="small" onClick={locate}>重新定位</Button>}
        />
      )}
      {geo.status === 'locating' && (
        <Typography.Text type="secondary" style={{ display: 'block', marginBottom: 12 }}>
          正在取得你的位置⋯⋯
        </Typography.Text>
      )}
      {geo.status === 'ok' && (
        <Typography.Text type="secondary" style={{ display: 'block', marginBottom: 12 }}>
          已依距離排序，最近的在最上面
        </Typography.Text>
      )}
      <Input.Search placeholder="搜尋球場名稱" allowClear onSearch={setQ} style={{ marginBottom: 16 }} />
      <PageState loading={loading} error={error} empty={items.length === 0} emptyText="找不到符合的球場">
        <List
          dataSource={items}
          renderItem={(v) => (
            <Link to={`/venues/${v.id}`} style={{ display: 'block' }}>
              <Card size="small" hoverable style={{ marginBottom: 12 }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12 }}>
                  <div style={{ minWidth: 0 }}>
                    <Typography.Text strong style={{ fontSize: 16 }}>
                      {v.name}
                    </Typography.Text>
                    <div>
                      <Typography.Text type="secondary">
                        <EnvironmentOutlined /> {v.address}
                      </Typography.Text>
                    </div>
                    {typeof v.distance_km === 'number' && <Tag style={{ marginTop: 6 }}>{v.distance_km} 公里</Tag>}
                  </div>
                  {/* 沒有開放時段時是 null；真後端曾經整個欄位不回（undefined），一律不顯示 */}
                  {typeof v.min_price === 'number' && (
                    <div style={{ textAlign: 'right', flexShrink: 0 }}>
                      <div>
                        <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                          最低
                        </Typography.Text>
                      </div>
                      <Money value={v.min_price} strong />
                    </div>
                  )}
                </div>
              </Card>
            </Link>
          )}
        />
      </PageState>
    </>
  )
}
