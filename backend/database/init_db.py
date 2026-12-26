"""Database auto-initialization (Alembic-ready schema creation + seed)."""

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect

from backend.config import PROJECT_ROOT, get_settings
from backend.database.base import Base
from backend.database.seed import seed_defaults
from backend.database.session import get_engine, get_session_factory
import backend.models  # noqa: F401  (register all ORM tables)


def run_migrations() -> None:
    """Apply Alembic migrations to head if alembic.ini is present."""
    ini_path = PROJECT_ROOT / "alembic.ini"
    if not ini_path.exists():
        Base.metadata.create_all(bind=get_engine())
        return
    cfg = Config(str(ini_path))
    cfg.set_main_option("sqlalchemy.url", get_settings().database_url)
    command.upgrade(cfg, "head")


def init_database(use_migrations: bool = True) -> None:
    """Initialize schema and idempotently seed default settings/providers/voices."""
    engine = get_engine()
    if use_migrations and (PROJECT_ROOT / "alembic.ini").exists():
        run_migrations()
    else:
        Base.metadata.create_all(bind=engine)

    # Safety check for in-memory or custom test DBs where alembic might skip
    inspector = inspect(engine)
    if not inspector.has_table("projects"):
        Base.metadata.create_all(bind=engine)

    with get_session_factory()() as session:
        seed_defaults(session)
