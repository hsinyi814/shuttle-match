import { ScreenPlaceholder } from '../components/ScreenPlaceholder'

export function S08InvitationList() {
  return <ScreenPlaceholder code="S-08" title="邀約列表" apis={['GET /invitations']} />
}
