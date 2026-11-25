import type { ThemeConfig } from 'antd'

// 全站的外觀集中在這裡（主色、圓角、背景、字級）。畫面不要自己寫顏色，改這個檔案就會一起變。
// 主色用橘色 #ea580c：比 #f97316 深一點，白色按鈕文字比較看得清楚。
const PRIMARY = '#ea580c'

export const theme: ThemeConfig = {
  token: {
    colorPrimary: PRIMARY,
    colorLink: PRIMARY, // 連結跟主色一致（預設是藍色，跟橘色放在一起會不搭）
    colorBgLayout: '#f5f7fa', // 淡灰藍底，白色卡片才會浮起來
    borderRadius: 12,
    controlHeight: 40, // 手機好點：輸入框與按鈕高一點
    fontSize: 15,
  },
  components: {
    Layout: { headerBg: PRIMARY, headerHeight: 52, headerPadding: '0 16px' },
    Menu: { itemHeight: 52, horizontalLineHeight: '52px' },
  },
}
