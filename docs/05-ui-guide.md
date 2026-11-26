# 前端 UI 約定

給兩位前端用，目的是讓不同人做的畫面看起來一致。畫面清單見 [02 需求規格與畫面清單](02-requirements.md) 第 3 章，欄位與錯誤碼見 [04 API 規格書](04-api.md)。

## 1. 共用元件與格式（一定要用）

| 要顯示的東西 | 用這個，不要自己寫 | 範例輸出 |
|---|---|---|
| 金額 | `<Money value={1200} />` | 1,200 元 |
| 日期與時段 | `<SlotTime date start_time end_time />` | 11/20（五）19:00–21:00 |
| 時間戳（結算時間等） | `formatDateTime(iso)`，來自 `utils/format.ts` | 11/20 17:00 |
| 畫面標題 | `<PageTitle code="S-04" title="…" />` | 預設不顯示畫面編號；要對照 docs/02 時，在 `frontend/.env` 設 `VITE_SHOW_SCREEN_CODE=true`（參考 `.env.example`），demo 不要開 |
| 預約卡片 | `<ReservationCard reservation actions />` | S-06、S-14 共用 |
| 分級選擇 | `<LevelCards levels value onChange />`（放在 `Form.Item` 裡） | 每一級是一張可以整張點的卡片，選中的有橘色邊框與打勾；S-02 使用 |
| 邀約卡片 | `<InvitationCard invitation />` | S-08、S-09 共用；含人數進度條（綠色，只剩 1 到 2 位變橘色，額滿變灰色）。標題旁的標籤用 `invitationDisplayStatus`：開放報名（綠）、已額滿（橘，畫面算出來的，資料庫狀態仍是 open）、已結算、已完成、已取消（灰） |
| 載入中、錯誤、空清單 | `<PageState loading error empty emptyText emptyAction>` | 畫面不可空白；空清單用輕鬆的一句話，`emptyAction` 放「下一步」按鈕（例如「找球場」） |
| 危險操作 | `<ConfirmButton confirmTitle onConfirm>` | 取消預約、取消邀約 |
| 狀態文字（有效、已取消…） | `utils/format.ts` 裡的 `*_STATUS_LABEL` | 不要直接顯示 `active` |

時間一律以 Asia/Taipei 顯示。需要的元件還沒有時，先做成共用元件放 `src/components/`，不要寫在單一畫面裡，並在 PR 說明提一下。

### 外觀（主題）

- 主色、圓角、背景、字級都在 `src/theme.ts`，畫面裡不要自己寫顏色（例如 `style={{ color: '#1677ff' }}`），要強調用元件本身的 `type`、`danger`、`Tag` 的語意顏色。
- 三種顏色各司其職：**橘色**（`#ea580c`）是行動，包含主要按鈕、連結、選中的分頁與導覽；**球場綠**是狀態與價格，包含「開放報名」「已付款」標籤，以及強調的金額；**奶油色**是背景，白色卡片浮在上面。
- 金額要強調時用 `<Money value strong />`，會自動用球場綠，不要自己設顏色。
- 按鈕分三級：主要操作（`type="primary"`，實心橘色）、次要操作（預設樣式，淡橘底橘字）、危險操作（`danger`，紅色，要搭配 `ConfirmButton`）。一個畫面只放一個主要操作。
- 下方導覽列是 `BottomNav`（由 `AppLayout` 使用），新增導覽項目到 `AppLayout.tsx` 的 `MENU`，並選一個圖示（`@ant-design/icons`）。頂欄與導覽列的顏色寫在 `AppLayout.tsx` 與 `index.css`，改主色時要一起改。

## 2. 按鈕

- 一個畫面只有一個主要操作，用 `type="primary"`（例如「確認預約」「報名」）。
- 會造成不可逆結果的操作（取消預約、取消邀約、退出）用 `ConfirmButton`，不要直接執行。
- 手機上主要按鈕用 `block`，寬度撐滿。
- 送出中要設 `loading`，避免重複點擊造成重複預約或重複報名。

## 3. 提示訊息

- 成功：`message.success('已預約')`，文字簡短，不加句點。
- 失敗：`message.error(errorMessage(err))`。**不要**直接顯示後端的 `code` 或英文訊息；對照表在 `src/api/errors.ts`，新增提示文字要同步更新 docs/02 第 3 章。
- 整頁載入失敗用 `PageState`，不要用 `message`。
- 表單驗證文字用「請輸入…」「請選擇…」。

## 4. 版面

- 內容寬度由 `AppLayout` 控制（最寬 720 px），畫面不要自己設定外層寬度。
- 清單用 `Card size="small"`、間距 12；表單用 `Form layout="vertical"`。
- 360 px 寬要能用：不要用固定寬度的表格，窄螢幕改成卡片清單。

## 5. 欄位與資料

- 欄位名稱與 API 一致（snake_case），型別在 `src/api/types.ts`，不要在畫面裡改名成 camelCase。
- API 一律走 `src/api/` 的封裝，不在畫面裡直接 `fetch`。
- 其他參加者只顯示暱稱與分級，不顯示帳號或聯絡方式（NFR-06）。

## 6. 開 PR 前自我檢查

- [ ] 金額、日期、時段都用了共用元件
- [ ] 載入中、空清單、錯誤三種狀態都有畫面
- [ ] 錯誤碼已轉成中文提示
- [ ] 360 px 寬度沒有跑版
- [ ] 手動點過一次主流程
