import { ScreenPlaceholder } from '../components/ScreenPlaceholder'

export function S05ReserveConfirm() {
  return <ScreenPlaceholder code="S-05" title="預約確認" apis={['POST /reservations']} />
}
