"""壓測後檢查資料一致性（NFR-03、04）：在長時間、多人同時寫入之後，業務規則仍然成立。

用法：docker compose exec backend python -m stress.check_integrity
全部通過時結束碼為 0；任何一項不為 0 時印出並以結束碼 1 結束。

這是測試工具，和 tests/ 一樣直接查表核對，不屬於任何模組的正式程式。
"""
import sys

from sqlalchemy import text

from app.database import SessionLocal

# (說明, SQL)；每一項查出的數量都應該是 0
CHECKS = [
    (
        "同一時段有兩筆以上未取消的預約（NFR-03）",
        """SELECT count(*) FROM (
             SELECT slot_id FROM reservations WHERE status <> 'cancelled'
             GROUP BY slot_id HAVING count(*) > 1) t""",
    ),
    (
        "時段為 booked 卻沒有未取消的預約",
        """SELECT count(*) FROM time_slots s
           WHERE s.status = 'booked' AND NOT EXISTS (
             SELECT 1 FROM reservations r WHERE r.slot_id = s.id AND r.status <> 'cancelled')""",
    ),
    (
        "有未取消的預約，時段卻不是 booked",
        """SELECT count(*) FROM reservations r JOIN time_slots s ON s.id = r.slot_id
           WHERE r.status <> 'cancelled' AND s.status <> 'booked'""",
    ),
    (
        "邀約單參加人數超過上限（NFR-03）",
        """SELECT count(*) FROM invitations i
           WHERE (SELECT count(*) FROM participations p WHERE p.invitation_id = i.id) > i.max_players""",
    ),
    (
        "開放中的邀約單沒有發起人的參加紀錄",
        """SELECT count(*) FROM invitations i JOIN reservations r ON r.id = i.reservation_id
           WHERE i.status = 'open' AND NOT EXISTS (
             SELECT 1 FROM participations p WHERE p.invitation_id = i.id AND p.user_id = r.user_id)""",
    ),
    (
        "同一人在同一張邀約單有兩筆參加紀錄",
        """SELECT count(*) FROM (
             SELECT invitation_id, user_id FROM participations
             GROUP BY invitation_id, user_id HAVING count(*) > 1) t""",
    ),
    (
        "壓測帳號被扣分（壓測只在 24 小時前取消，不應該有扣分）",
        """SELECT count(*) FROM penalties p JOIN users u ON u.id = p.user_id
           WHERE u.account LIKE 'stress\\_%'""",
    ),
    (
        "壓測帳號信譽不是 100",
        """SELECT count(*) FROM users WHERE account LIKE 'stress\\_%' AND credit_score <> 100""",
    ),
]

SUMMARY = """
SELECT
  (SELECT count(*) FROM reservations r JOIN users u ON u.id = r.user_id WHERE u.account LIKE 'stress\\_%'),
  (SELECT count(*) FROM reservations r JOIN users u ON u.id = r.user_id
     WHERE u.account LIKE 'stress\\_%' AND r.status = 'cancelled'),
  (SELECT count(*) FROM participations p JOIN users u ON u.id = p.user_id WHERE u.account LIKE 'stress\\_%')
"""


def main() -> int:
    failed = 0
    with SessionLocal() as db:
        for label, sql in CHECKS:
            n = db.scalar(text(sql))
            print(f"{'通過' if n == 0 else '失敗'}  {label}：{n}")
            failed += n != 0
        total, cancelled, participations = db.execute(text(SUMMARY)).one()
    print(f"壓測帳號的預約 {total} 筆（其中取消 {cancelled} 筆），參加紀錄 {participations} 筆")
    print("全部通過" if not failed else f"{failed} 項失敗")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
