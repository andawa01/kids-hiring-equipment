import logging
import time

from sqlalchemy import Enum, MetaData, create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.core.config import settings

log = logging.getLogger("partyplay.db")
_is_sqlite = settings.database_url.startswith("sqlite")

if _is_sqlite:
    engine = create_engine(settings.database_url, connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _sqlite_connect(dbapi_connection, connection_record):
        dbapi_connection.isolation_level = None  # take control of BEGIN/COMMIT (SQLAlchemy's documented recipe)
        dbapi_connection.execute("PRAGMA journal_mode=WAL")  # readers and writers do not block each other
        dbapi_connection.execute("PRAGMA busy_timeout=5000")

    @event.listens_for(engine, "begin")
    def _sqlite_begin(conn):
        conn.exec_driver_sql("BEGIN")  # so SAVEPOINTs and ROLLBACK behave like PostgreSQL
else:
    engine = create_engine(
        settings.database_url,
        pool_pre_ping=True,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_timeout=settings.db_pool_timeout,
        pool_recycle=settings.db_pool_recycle,
        # PERF-4: a runaway query is cancelled by PostgreSQL instead of hanging a worker
        connect_args={"options": f"-c statement_timeout={settings.statement_timeout_ms}"},
    )

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


# ---- slow query log (PERF-4) ---------------------------------------------------------
@event.listens_for(engine, "before_cursor_execute")
def _start(conn, cursor, statement, parameters, context, executemany):
    conn.info.setdefault("t0", []).append(time.perf_counter())


@event.listens_for(engine, "after_cursor_execute")
def _stop(conn, cursor, statement, parameters, context, executemany):
    ms = (time.perf_counter() - conn.info["t0"].pop()) * 1000
    if ms >= settings.slow_query_ms:
        log.warning("slow query %.0f ms: %s", ms, " ".join(statement.split())[:300], extra={"sql_ms": round(ms)})


# Deterministic names for every constraint, so migrations can always find and change them.
NAMING = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING)


def enum_col(enum_cls, length: int = 20):
    """Portable enum stored as readable text. The matching CHECK constraint is declared on each table
    (see `enum_check`) so a bad value can never be stored (DB-2)."""
    return Enum(
        enum_cls,
        native_enum=False,
        length=length,
        create_constraint=False,
        values_callable=lambda e: [m.value for m in e],
        validate_strings=True,
    )


def enum_check(column: str, enum_cls, name: str):
    from sqlalchemy import CheckConstraint

    values = ", ".join("'" + m.value + "'" for m in enum_cls)
    return CheckConstraint(f"{column} IN ({values})", name=name)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
