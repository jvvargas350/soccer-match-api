from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.pool import Pool
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import DATABASE_ENGINE_URL, check_postgres_environment


def _check_postgres_connection(*_args: object) -> None:
    check_postgres_environment()


def create_database_engine(*, poolclass: type[Pool] | None = None) -> Engine:
    engine = create_engine(DATABASE_ENGINE_URL, poolclass=poolclass)
    if DATABASE_ENGINE_URL.drivername == "postgresql+psycopg":
        event.listen(engine, "do_connect", _check_postgres_connection)
    return engine


engine = create_database_engine()

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False
)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()

    try:
        yield db
    finally:
        db.close()