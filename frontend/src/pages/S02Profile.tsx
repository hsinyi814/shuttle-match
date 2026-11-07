import { ScreenPlaceholder } from '../components/ScreenPlaceholder'

export function S02Profile() {
  return <ScreenPlaceholder code="S-02" title="個人資料與分級" apis={['GET /levels', 'GET /me', 'PUT /me']} />
}
