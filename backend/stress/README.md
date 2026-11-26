# 壓力與併發測試（任務 8）

對應 NFR-01（一般 API 在本機環境 95% 的請求在 500 ms 內完成）與 NFR-03（同一時段只成功一筆、報名不超過上限）。
結果與分析寫在 [docs/06-stress-test.md](../../docs/06-stress-test.md)。

| 檔案 | 用途 |
|---|---|
| `seed_stress.py` | 建壓測資料：球友 50 位、球場方 1 位、球場 5 個（共 20 個場地、1960 個時段）、開放中的邀約單 300 張 |
| `locustfile.py` | 壓測情境：球友 9 成、球場方 1 成；讀取為主，加上「預約後取消」與「報名後退出」；結束時檢查 NFR-01 |
| `check_integrity.py` | 壓測後檢查資料一致性：一個時段一筆預約、人數不超過上限、時段狀態與預約一致、沒有誤扣分 |
| `results/` | 執行輸出（CSV、HTML、log），不提交 |

## 執行步驟

在專案根目錄、`docker compose up -d` 之後：

```bash
# 1. 建壓測資料（帳號 stress_p001 到 stress_p050、stress_owner，密碼都是 stress1234；已經建過會略過）
docker compose exec backend python -m stress.seed_stress

# 2. 執行 locust：50 人、每秒加 5 人、跑 5 分鐘，不開網頁介面
#    locust 不裝進後端映像檔，用官方映像接到 compose 的網路
mkdir -p backend/stress/results
docker run --rm --network badminton-matching_default \
  -v "$PWD/backend/stress:/mnt/locust" locustio/locust:2.32.4 \
  -f /mnt/locust/locustfile.py --host http://backend:8000 \
  --headless -u 50 -r 5 -t 5m --only-summary \
  --csv /mnt/locust/results/u50 --html /mnt/locust/results/u50.html

# 3. 檢查資料一致性（全部為 0 才通過）
docker compose exec backend python -m stress.check_integrity
```

- 網路名稱是「資料夾名稱_default」；資料夾不叫 badminton-matching 時，用 `docker network ls` 查。
- 結束時會印出 `[NFR-01]` 開頭的摘要；整體 p95 超過 500 ms 或錯誤率超過 1%，locust 的結束碼為 1。
- 想看即時圖表：拿掉 `--headless` 與後面的參數，加上 `-p 8089:8089`，再打開 http://localhost:8089 。
- 壓測資料寫在開發資料庫；要清掉時執行 `docker compose down -v`（會清掉全部本機資料，下次啟動重建種子資料）。
- 業務上預期的拒絕（`SLOT_TAKEN`、`INVITATION_FULL`、`LEVEL_NOT_ALLOWED` 等）算成功，因為那是正確的回應。
