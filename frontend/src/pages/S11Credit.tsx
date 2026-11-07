import { ScreenPlaceholder } from '../components/ScreenPlaceholder'

export function S11Credit() {
  return <ScreenPlaceholder code="S-11" title="信譽紀錄" apis={['GET /me/credit']} />
}
