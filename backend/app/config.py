from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """可調參數放這裡，不寫死在程式裡（docs/03 第 5 章）。"""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://badminton:badminton@localhost:5432/badminton"
    jwt_secret: str = "dev-only-secret-change-me"
    jwt_expire_minutes: int = 720
    settle_hours: int = 2
    credit_initial: int = 100
    credit_min_to_book: int = 60
    penalty_participant: int = 10
    penalty_host: int = 20
    penalty_late_cancel: int = 10
    cancel_deadline_hours: int = 24
    timezone: str = "Asia/Taipei"
    scheduler_enabled: bool = True  # 每分鐘結算排程；後端只開一個 worker


settings = Settings()
