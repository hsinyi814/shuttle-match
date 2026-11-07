import { ScreenPlaceholder } from '../components/ScreenPlaceholder'

export function S15OwnerApproval() {
  return <ScreenPlaceholder code="S-15" title="球場方審核" apis={['GET /admin/users', 'PUT /admin/users/{id}/status']} />
}
