import { Col, DatePicker, Row, Select, Space, Switch, Typography, message } from 'antd'
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { getLevels } from '../api/auth'
import { errorMessage } from '../api/errors'
import { listInvitations } from '../api/invitations'
import type { InvitationSummary, Level } from '../api/types'
import { InvitationCard } from '../components/InvitationCard'
import { PageState } from '../components/PageState'
import { PageTitle } from '../components/PageTitle'

const GEOLOCATION_OPTIONS: PositionOptions = { timeout: 8000, maximumAge: 300000 }

// S-08 邀約列表：依日期、距離、分級篩選。docs/04 沒有半徑參數，距離篩選只負責帶上 lat、lng。
export function S08InvitationList() {
  const [date, setDate] = useState<string>()
  const [levelId, setLevelId] = useState<number>()
  const [coords, setCoords] = useState<{ lat: number; lng: number }>()
  const [locating, setLocating] = useState(false)
  const [locationFailed, setLocationFailed] = useState(false)
  const locateRequest = useRef(0)

  const [levels, setLevels] = useState<Level[]>([])
  const [levelsLoading, setLevelsLoading] = useState(true)
  const [items, setItems] = useState<InvitationSummary[]>([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<unknown>(null)

  useEffect(() => {
    let cancelled = false
    getLevels()
      .then((res) => !cancelled && setLevels([...res].sort((a, b) => a.sort_order - b.sort_order)))
      .catch((e) => !cancelled && message.error(errorMessage(e)))
      .finally(() => !cancelled && setLevelsLoading(false))
    return () => {
      cancelled = true
    }
  }, [])

  const lat = coords?.lat
  const lng = coords?.lng

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    setError(null)
    listInvitations({ date, level_id: levelId, lat, lng })
      .then((res) => {
        if (cancelled) return
        setItems(res.items)
        setTotal(res.total)
      })
      .catch((e) => !cancelled && setError(e))
      .finally(() => !cancelled && setLoading(false))
    return () => {
      cancelled = true
    }
  }, [date, levelId, lat, lng])

  const handleNearbyChange = (checked: boolean) => {
    // 每次切換都換序號，定位途中關掉開關時，晚到的結果會被忽略
    const requestId = ++locateRequest.current
    setLocationFailed(false)
    setLocating(false)
    if (!checked) {
      setCoords(undefined)
      return
    }
    if (!navigator.geolocation) {
      setLocationFailed(true)
      return
    }
    setLocating(true)
    navigator.geolocation.getCurrentPosition(
      ({ coords: position }) => {
        if (requestId !== locateRequest.current) return
        setCoords({ lat: position.latitude, lng: position.longitude })
        setLocating(false)
      },
      () => {
        if (requestId !== locateRequest.current) return
        setLocating(false)
        setLocationFailed(true)
      },
      GEOLOCATION_OPTIONS,
    )
  }

  return (
    <>
      <PageTitle code="S-08" title="邀約列表" />
      <Row gutter={[12, 12]} align="middle" style={{ marginBottom: 16 }}>
        <Col xs={24} sm={8}>
          <DatePicker
            placeholder="全部日期"
            inputReadOnly
            style={{ width: '100%' }}
            onChange={(value) => setDate(value ? value.format('YYYY-MM-DD') : undefined)}
          />
        </Col>
        <Col xs={24} sm={8}>
          <Select
            placeholder="全部分級"
            allowClear
            loading={levelsLoading}
            style={{ width: '100%' }}
            value={levelId}
            onChange={(value?: number) => setLevelId(value)}
            options={levels.map((level) => ({ value: level.id, label: level.name }))}
          />
        </Col>
        <Col xs={24} sm={8}>
          <Space>
            <Switch
              aria-label="離我最近優先"
              checked={coords !== undefined || locating}
              onChange={handleNearbyChange}
            />
            <Typography.Text>離我最近優先</Typography.Text>
          </Space>
          {(locating || locationFailed) && (
            <div>
              <Typography.Text type="secondary">
                {locating ? '定位中…' : '無法取得定位，列表不依距離排序'}
              </Typography.Text>
            </div>
          )}
        </Col>
      </Row>
      <PageState loading={loading} error={error} empty={items.length === 0} emptyText="目前沒有符合條件的邀約">
        {items.map((v) => (
          <Link key={v.id} to={`/invitations/${v.id}`}>
            <InvitationCard invitation={v} />
          </Link>
        ))}
        {total > items.length && (
          <Typography.Text type="secondary">
            共 {total} 筆，目前顯示前 {items.length} 筆，請用篩選縮小範圍
          </Typography.Text>
        )}
      </PageState>
    </>
  )
}
