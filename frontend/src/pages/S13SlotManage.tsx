import { ScreenPlaceholder } from '../components/ScreenPlaceholder'

export function S13SlotManage() {
  return <ScreenPlaceholder code="S-13" title="時段與價格管理" apis={['POST /courts/{id}/slots', 'PUT·DELETE /slots/{id}']} />
}
