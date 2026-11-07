import { ScreenPlaceholder } from '../components/ScreenPlaceholder'

export function S06MyReservations() {
  return <ScreenPlaceholder code="S-06" title="我的預約" apis={['GET /me/reservations', 'DELETE /reservations/{id}']} />
}
