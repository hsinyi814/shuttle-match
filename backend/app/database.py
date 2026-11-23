from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings

# create_engine 不會立刻連線；骨架階段 API 還沒接資料庫。
engine = create_engine(settings.database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def transaction(db: Session) -> Iterator[None]:
    """service 的寫入流程用：成功就 commit，任何例外都 rollback 後往外丟。

    給其他模組在交易內呼叫的函式（例如 venues.lock_slot、penalties.apply_penalty）不要用它，
    由呼叫端決定提交或回滾。
    """
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback()
        raise
