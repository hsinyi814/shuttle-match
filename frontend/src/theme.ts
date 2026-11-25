import type { ThemeConfig } from 'antd'

// 全站的外觀集中在這裡（主色、輔助色、圓角、背景、字級）。畫面不要自己寫顏色，改這個檔案就會一起變。
// 下方導覽列（index.css）與頂欄漸層（AppLayout）的顏色是寫死的，改主色時要一起改，那兩處都有註明。
const PRIMARY = '#ea580c' // 橘色：行動（按鈕、連結、選中的分頁）。比 #f97316 深一點，白字比較清楚
const ACCENT = '#2b8a3e' // 球場綠：狀態（開放報名、已付款、價格強調）。比 #2f9e44 深一點，小字比較清楚
const TEXT_ORANGE = '#c2410c' // 橘色的文字版：連結、選中的分頁，在奶油色上對比比較足夠
const CREAM = '#fff8ef' // 暖色背景，白色卡片浮在上面
const BORDER = '#f1e3d3' // 暖色細線

export const theme: ThemeConfig = {
  token: {
    colorPrimary: PRIMARY,
    colorLink: TEXT_ORANGE, // 連結用橘色（預設是藍色，跟橘色放在一起會不搭）
    colorLinkHover: '#9a3412',
    colorSuccess: ACCENT,
    colorBgLayout: CREAM,
    colorBorderSecondary: BORDER,
    borderRadius: 12,
    borderRadiusLG: 16, // 卡片、彈窗
    controlHeight: 40, // 手機好點：輸入框與按鈕高一點
    fontSize: 15,
  },
  components: {
    Layout: { headerBg: PRIMARY, headerHeight: 52, headerPadding: '0 16px' },
    Tabs: { itemSelectedColor: TEXT_ORANGE, itemHoverColor: TEXT_ORANGE, inkBarColor: PRIMARY },
    Button: {
      // 主要操作：實心橘色加一層淡陰影；次要操作：淡橘底配橘字；危險操作仍是紅色
      primaryShadow: '0 4px 10px rgba(234, 88, 12, 0.28)',
      defaultBg: '#fff7ed',
      defaultColor: '#c2410c',
      defaultBorderColor: '#fed7aa',
      defaultHoverBg: '#ffedd5',
      defaultHoverColor: '#c2410c',
      defaultHoverBorderColor: '#fdba74',
    },
  },
}
