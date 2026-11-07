# 羽球零打預約平台

## 專案
- monorepo：backend（FastAPI、SQLAlchemy、Alembic、PostgreSQL）、frontend（React、Vite）、docs。
- 規格都在 docs/：01 總計畫、02 需求規格與畫面清單、03 資料庫與規則、04 API 規格。
  動手前先讀對應文件，不要自己發明欄位或端點。

## 規則重點（細節見 docs/02、03）
- 每人應付 = ceil(場地總費用 ÷ 人數)；人數含發起人；上限 2 到 20。
- 結算時間為開打前 2 小時；鎖定後不可報名、退出、取消。
- 同一時段只能有一筆有效預約：交易內 select for update，並有部分唯一索引。
- 信譽初始 100，低於 60 不可預約與報名；同一事件只扣一次分（資料庫唯一約束）。
- 時間一律 Asia/Taipei；金額為整數元；使用者表叫 users。

## 後端
- 每個模組有 router.py、service.py、models.py、schemas.py 與 tests。
- 模組之間只呼叫對方的 service，不直接讀對方的資料表。
- 業務規則與交易放 service；router 只處理 HTTP 與權限。
- 錯誤統一回傳 code、message、details，錯誤碼見 docs/04。
- 改資料表一定要寫 Alembic migration。

## 前端
- React、Vite、Ant Design；先用 docs/04 的範例當 mock。
- 欄位名稱必須與 API 一致；要處理載入中、空清單與錯誤碼提示。

## 工作方式
- 不直接 push main；分支命名 feat/<模組>-<簡述>，開 PR 並填 PR 範本。
- 不提交 .env，只放 .env.example。
- 動手前先列出計畫與要改的檔案，等我確認。