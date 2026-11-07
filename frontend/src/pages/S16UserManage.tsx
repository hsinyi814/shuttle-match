import { ScreenPlaceholder } from '../components/ScreenPlaceholder'

export function S16UserManage() {
  return <ScreenPlaceholder code="S-16" title="使用者與信譽管理" apis={['GET /admin/users', 'POST /admin/users/{id}/credit-adjust', 'PUT /admin/users/{id}/status']} />
}
