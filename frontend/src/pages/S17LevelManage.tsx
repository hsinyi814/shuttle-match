import { Button, Card, Form, Input, InputNumber, List, Space, Tag, Typography, message } from 'antd'
import { useCallback, useEffect, useRef, useState } from 'react'
import { createLevel, deleteLevel, updateLevel } from '../api/admin'
import { getLevels } from '../api/auth'
import { ApiError, errorMessage } from '../api/errors'
import type { Level } from '../api/types'
import { ConfirmButton } from '../components/ConfirmButton'
import { PageState } from '../components/PageState'
import { PageTitle } from '../components/PageTitle'

interface LevelValues {
  name: string
  description?: string
  sort_order: number
}

const LEVEL_FIELDS = ['name', 'description', 'sort_order'] as const

// VALIDATION_ERROR 的 details.fields（[{ field, message }]）中，屬於分級表單的欄位
const fieldErrors = (e: unknown) => {
  if (!(e instanceof ApiError) || e.code !== 'VALIDATION_ERROR' || !Array.isArray(e.details.fields)) return []
  return (e.details.fields as { field?: unknown; message?: unknown }[]).flatMap((f) =>
    LEVEL_FIELDS.includes(f.field as (typeof LEVEL_FIELDS)[number]) && typeof f.message === 'string'
      ? [{ name: f.field as (typeof LEVEL_FIELDS)[number], errors: [f.message] }]
      : [],
  )
}

// S-17 分級定義：分級清單、新增、編輯與刪除（UC-16）。
// 名稱或排序重複回 LEVEL_EXISTS；有使用者或邀約單使用時刪除回 LEVEL_IN_USE（docs/04 4.1）。
export function S17LevelManage() {
  const [levels, setLevels] = useState<Level[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<unknown>(null)
  const [editing, setEditing] = useState<Level | null>(null) // null 表示表單是新增
  const [saving, setSaving] = useState(false)
  const [deletingId, setDeletingId] = useState<number | null>(null)
  const [form] = Form.useForm<LevelValues>()
  const loadSeq = useRef(0)

  // replace：第一次載入，失敗顯示整頁錯誤；refresh：操作後重新載入，失敗只提示並保留清單
  // 回傳載入後的清單（失敗或被較新的請求取代時回傳 undefined）
  const load = useCallback(async (mode: 'replace' | 'refresh'): Promise<Level[] | undefined> => {
    const seq = ++loadSeq.current
    if (mode === 'replace') {
      setLoading(true)
      setError(null)
    }
    try {
      const res = await getLevels()
      if (seq !== loadSeq.current) return undefined
      const sorted = [...res].sort((a, b) => a.sort_order - b.sort_order)
      setLevels(sorted)
      setError(null)
      return sorted
    } catch (e) {
      if (seq !== loadSeq.current) return
      if (mode === 'replace') setError(e)
      else message.error(errorMessage(e))
    } finally {
      if (seq === loadSeq.current) setLoading(false)
    }
  }, [])

  useEffect(() => {
    load('replace')
  }, [load])

  const nextSortOf = (list: Level[]) => (list.length > 0 ? Math.max(...list.map((l) => l.sort_order)) + 1 : 1)
  const nextSortOrder = nextSortOf(levels)

  // 新增模式時，排序預設為目前最大值加 1（使用者改過就不覆蓋）；載入中表單還沒出現，先不設定
  useEffect(() => {
    if (!loading && editing === null && !form.isFieldTouched('sort_order')) form.setFieldValue('sort_order', nextSortOrder)
  }, [loading, editing, nextSortOrder, form])

  const startEdit = (l: Level) => {
    setEditing(l)
    form.setFieldsValue({ name: l.name, description: l.description ?? '', sort_order: l.sort_order })
    window.scrollTo({ top: 0 })
  }

  // 回到新增模式並清空表單。不用 resetFields：rc-field-form 重設後的 meta 會讓 rc-util 誤報 circular references 警告
  const resetForm = (list: Level[] = levels) => {
    setEditing(null)
    form.setFieldsValue({ name: undefined, description: undefined, sort_order: nextSortOf(list) })
  }

  const submit = async (values: LevelValues) => {
    const body = {
      name: values.name.trim(),
      description: values.description?.trim() ? values.description.trim() : null,
      sort_order: values.sort_order,
    }
    setSaving(true)
    try {
      if (editing) {
        await updateLevel(editing.id, body)
        message.success(`已更新分級「${body.name}」`)
      } else {
        await createLevel(body)
        message.success(`已新增分級「${body.name}」`)
      }
      resetForm(await load('refresh'))
    } catch (e) {
      const fields = fieldErrors(e)
      if (fields.length > 0) form.setFields(fields)
      else message.error(errorMessage(e))
    } finally {
      setSaving(false)
    }
  }

  const remove = async (l: Level) => {
    setDeletingId(l.id)
    try {
      await deleteLevel(l.id)
      message.success(`已刪除分級「${l.name}」`)
      if (editing?.id === l.id) resetForm(levels.filter((x) => x.id !== l.id))
    } catch (e) {
      message.error(errorMessage(e))
    }
    await load('refresh')
    setDeletingId(null)
  }

  const busy = saving || deletingId !== null

  return (
    <>
      <PageTitle code="S-17" title="分級定義" />
      <PageState loading={loading} error={error}>
        <Card size="small" title={editing ? `編輯分級「${editing.name}」` : '新增分級'} style={{ marginBottom: 12 }}>
          <Form<LevelValues> form={form} layout="vertical" onFinish={submit}>
            <Form.Item
              label="名稱"
              name="name"
              rules={[
                { required: true, whitespace: true, message: '請輸入名稱' },
                { max: 20, message: '名稱最多 20 字' },
              ]}
            >
              <Input maxLength={20} placeholder="例如：中階" />
            </Form.Item>
            <Form.Item label="說明（選填）" name="description" rules={[{ max: 200, message: '說明最多 200 字' }]}>
              <Input.TextArea autoSize={{ minRows: 2 }} maxLength={200} showCount placeholder="這個分級大概的程度，給球友自評參考" />
            </Form.Item>
            <Form.Item
              label="排序（數字越大程度越高，不能重複）"
              name="sort_order"
              rules={[{ required: true, message: '請輸入排序' }]}
            >
              <InputNumber min={1} precision={0} style={{ width: '100%' }} />
            </Form.Item>
            <Space>
              <Button type="primary" htmlType="submit" loading={saving} disabled={deletingId !== null}>
                {editing ? '儲存' : '新增分級'}
              </Button>
              {editing && (
                <Button onClick={() => resetForm()} disabled={saving}>
                  取消編輯
                </Button>
              )}
            </Space>
          </Form>
        </Card>

        <Card size="small" title="分級清單">
          <List
            dataSource={levels}
            locale={{ emptyText: '還沒有分級' }}
            renderItem={(l) => (
              <List.Item>
                <Space direction="vertical" size={4} style={{ width: '100%' }}>
                  <Space wrap>
                    <Tag>{l.sort_order}</Tag>
                    <Typography.Text strong>{l.name}</Typography.Text>
                    {editing?.id === l.id && <Tag color="blue">編輯中</Tag>}
                  </Space>
                  {l.description && <Typography.Text type="secondary">{l.description}</Typography.Text>}
                  <Space wrap>
                    <Button size="small" disabled={busy} onClick={() => startEdit(l)}>
                      編輯
                    </Button>
                    <ConfirmButton
                      confirmTitle={`確定要刪除分級「${l.name}」嗎？`}
                      loading={deletingId === l.id}
                      // ConfirmButton 沒有 disabled，處理其他操作時在這裡擋掉
                      onConfirm={() => (busy ? undefined : remove(l))}
                    >
                      刪除
                    </ConfirmButton>
                  </Space>
                </Space>
              </List.Item>
            )}
          />
        </Card>
      </PageState>
    </>
  )
}
