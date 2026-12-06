import logging
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import declarative_base, sessionmaker
from app.core.config import settings

logger = logging.getLogger(__name__)

# Use DATABASE_URL or fallback to local SQLite for zero-config deployments
db_url = settings.DATABASE_URL
connect_args = {"timeout": 2} if db_url.startswith("postgresql") else {}
try:
    engine = create_async_engine(db_url, echo=False, connect_args=connect_args)
except Exception as e:
    logger.warning(f"Could not initialize primary database engine ({db_url}): {e}. Using SQLite fallback.")
    db_url = "sqlite+aiosqlite:///./signx.db"
    engine = create_async_engine(db_url, echo=False)

SessionLocal = sessionmaker(
    bind=engine, class_=AsyncSession, expire_on_commit=False
)
Base = declarative_base()


async def init_db():
    """Ensure SQLAlchemy tables exist when running with local SQLite or unmigrated DB."""
    global engine, SessionLocal, db_url
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
    except Exception as e:
        if not db_url.startswith("sqlite"):
            logger.warning(f"Primary DB unreachable ({e}); switching to local SQLite fallback.")
            db_url = "sqlite+aiosqlite:///./signx.db"
            engine = create_async_engine(db_url, echo=False)
            SessionLocal = sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
        else:
            logger.warning(f"Database initialization skipped: {e}")


async def get_db():
    async with SessionLocal() as session:
        yield session
