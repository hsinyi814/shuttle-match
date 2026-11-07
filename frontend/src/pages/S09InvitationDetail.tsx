import { ScreenPlaceholder } from '../components/ScreenPlaceholder'

export function S09InvitationDetail() {
  return <ScreenPlaceholder code="S-09" title="邀約詳情" apis={['GET /invitations/{id}', 'POST·DELETE /invitations/{id}/join', 'POST /invitations/{id}/cancel']} />
}
