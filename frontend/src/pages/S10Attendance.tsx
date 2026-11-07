import { ScreenPlaceholder } from '../components/ScreenPlaceholder'

export function S10Attendance() {
  return <ScreenPlaceholder code="S-10" title="出席確認" apis={['POST /invitations/{id}/attendance']} />
}
