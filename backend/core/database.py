"""
数据库连接管理 - 支持有/无数据库两种模式
"""
from typing import AsyncGenerator, Optional
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase

from core.config import settings


class Base(DeclarativeBase):
    pass


# 全局引擎/会话工厂（可能为 None，表示无数据库模式）
_engine = None
_session_factory = None
_db_available = False


async def init_db():
    """初始化数据库连接池，失败时降级到无DB模式"""
    global _engine, _session_factory, _db_available
    try:
        _engine = create_async_engine(
            settings.DATABASE_URL,
            pool_size=settings.DB_POOL_SIZE,
            max_overflow=settings.DB_MAX_OVERFLOW,
            echo=settings.DEBUG,
            connect_args={"command_timeout": 5},
        )
        _session_factory = async_sessionmaker(
            _engine, class_=AsyncSession, expire_on_commit=False
        )
        # 测试连接
        async with _engine.connect() as conn:
            from sqlalchemy import text
            await conn.execute(text("SELECT 1"))
        _db_available = True
        print("✅ 数据库连接成功")
    except Exception as e:
        print(f"⚠️  数据库连接失败（{e}），以无DB模式运行（仅行情数据可用）")
        _engine = None
        _session_factory = None
        _db_available = False


def is_db_available() -> bool:
    return _db_available


async def get_db() -> AsyncGenerator[Optional[AsyncSession], None]:
    """FastAPI 依赖注入 - 获取数据库会话（无DB模式返回 None）"""
    if not _db_available or _session_factory is None:
        yield None
        return
    async with _session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()
