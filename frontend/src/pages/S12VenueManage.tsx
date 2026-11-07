import { ScreenPlaceholder } from '../components/ScreenPlaceholder'

export function S12VenueManage() {
  return <ScreenPlaceholder code="S-12" title="球場與場地管理" apis={['GET /me/venues', 'POST·PUT /venues', 'POST /venues/{id}/courts', 'PUT /courts/{id}']} />
}
