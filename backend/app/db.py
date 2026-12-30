from collections.abc import Iterator

from sqlalchemy import create_engine, event
from sqlalchemy.engine import URL
from sqlalchemy.orm import Session, sessionmaker

from .config import get_settings

_settings = get_settings()


engine = create_engine(
    URL.create("oracle+oracledb"),
    connect_args={"user": _settings.db_user, "password": _settings.db_password, "dsn": _settings.db_dsn},
    pool_pre_ping=True,
    pool_size=5,
)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


@event.listens_for(engine, "checkin")
def _clear_context(dbapi_conn, _record):
    try:
        with dbapi_conn.cursor() as cur:
            cur.callproc("ctx_pkg.clear")
    except Exception:
        pass


def set_context(db: Session, user_id: str | None, email: str | None, restaurant_id: str | None) -> None:
    db.connection().exec_driver_sql(
        "BEGIN ctx_pkg.set_actor(:1, :2, :3, :4); END;",
        (user_id, email, restaurant_id.upper() if restaurant_id else None, _settings.business_date.isoformat()),
    )


def get_session() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session
