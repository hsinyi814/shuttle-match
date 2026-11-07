import { ScreenPlaceholder } from '../components/ScreenPlaceholder'

export function S04VenueDetail() {
  return <ScreenPlaceholder code="S-04" title="球場詳情與時段選擇" apis={['GET /venues/{id}', 'GET /venues/{id}/slots']} />
}
