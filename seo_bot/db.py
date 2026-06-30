from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from .config import settings

_engine = None
_SessionLocal = None


def get_engine():
    """Lazily build the engine so importing the package does not require a DB
    driver / live database (needed for dry-run, tests, and CI)."""
    global _engine, _SessionLocal
    if _engine is None:
        _engine = create_engine(settings.database_url, future=True)
        _SessionLocal = sessionmaker(
            bind=_engine, autoflush=False, autocommit=False, future=True
        )
    return _engine


def get_session():
    if _SessionLocal is None:
        get_engine()
    return _SessionLocal()


def __getattr__(name):
    # Backwards-compatible ``from seo_bot.db import engine`` (built lazily).
    if name == "engine":
        return get_engine()
    raise AttributeError(name)
