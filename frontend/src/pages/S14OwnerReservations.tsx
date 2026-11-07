import { ScreenPlaceholder } from '../components/ScreenPlaceholder'

export function S14OwnerReservations() {
  return <ScreenPlaceholder code="S-14" title="球場方預約清單" apis={['GET /venue-owner/reservations', 'PATCH /reservations/{id}/attendance', 'PATCH /reservations/{id}/pay-status']} />
}
