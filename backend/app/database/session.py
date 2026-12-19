import os
import logging
from typing import Generator
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import sessionmaker, Session
from app.core.config import settings
from app.database.base import Base

logger = logging.getLogger("docmind.database")

# Ensure storage directory exists if using SQLite
if "sqlite" in settings.DATABASE_URL:
    db_path = settings.DATABASE_URL.replace("sqlite:///", "").replace("sqlite://", "")
    os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
    connect_args = {"check_same_thread": False, "timeout": 30}
else:
    connect_args = {}

engine = create_engine(
    settings.DATABASE_URL,
    connect_args=connect_args,
    pool_pre_ping=True,
)

# Enable SQLite WAL mode, foreign keys, and reasonable cache for concurrent local reads/writes
if "sqlite" in settings.DATABASE_URL:
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragmas(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL;")
        cursor.execute("PRAGMA synchronous=NORMAL;")
        cursor.execute("PRAGMA foreign_keys=ON;")
        cursor.execute("PRAGMA busy_timeout=30000;")
        cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def _apply_non_destructive_migrations() -> None:
    """Safely adds new columns to existing SQLite/PostgreSQL tables without dropping user data."""
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())

    migrations = {
        "documents": [
            ("file_hash", "VARCHAR(64)"),
            ("processing_stage", "VARCHAR(50) DEFAULT 'ready'"),
            ("processed_pages", "INTEGER DEFAULT 0"),
        ],
        "conversations": [
            ("language", "VARCHAR(30) DEFAULT 'hinglish'"),
            ("performance_mode", "VARCHAR(30) DEFAULT 'balanced'"),
        ],
    }

    with engine.begin() as conn:
        for table_name, cols in migrations.items():
            if table_name not in existing_tables:
                continue
            current_cols = {c["name"] for c in inspector.get_columns(table_name)}
            for col_name, col_type in cols:
                if col_name not in current_cols:
                    logger.info("Migrating table '%s': adding column '%s' (%s)", table_name, col_name, col_type)
                    conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_type}"))


def init_db() -> None:
    """Creates all database tables defined in models and applies safe column migrations."""
    import app.models.user  # noqa: F401
    import app.models.workspace  # noqa: F401
    import app.models.document  # noqa: F401
    import app.models.conversation  # noqa: F401

    logger.info("Verifying database tables for %s...", settings.APP_NAME)
    Base.metadata.create_all(bind=engine)
    _apply_non_destructive_migrations()
    logger.info("Database tables initialized successfully.")


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency that provides a transactional database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
