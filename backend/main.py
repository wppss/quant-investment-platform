"""
QuantVision 量化投资平台 - FastAPI 入口
"""
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from core.config import settings
from core.database import init_db
from core.redis_client import init_redis
from api import market, auth, strategy, backtest, ai_analysis, trading, invest_analysis
from core.websocket_manager import ws_manager


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用启动/关闭生命周期管理"""
    await init_db()
    await init_redis()
    print("✅ QuantVision 后端启动完成")
    yield
    print("👋 QuantVision 后端正在关闭...")


app = FastAPI(
    title="QuantVision API",
    description="AI 驱动的量化投资平台 - 支持 A股 + 美股",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)

# ===== 中间件 =====
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(GZipMiddleware, minimum_size=1000)

# ===== 路由注册 =====
app.include_router(auth.router, prefix="/api/v1/auth", tags=["认证"])
app.include_router(market.router, prefix="/api/v1/market", tags=["行情"])
app.include_router(strategy.router, prefix="/api/v1/strategy", tags=["策略"])
app.include_router(backtest.router, prefix="/api/v1/backtest", tags=["回测"])
app.include_router(ai_analysis.router, prefix="/api/v1/ai", tags=["AI分析"])
app.include_router(trading.router, prefix="/api/v1/trading", tags=["交易"])
app.include_router(invest_analysis.router, prefix="/api/v1/ai", tags=["投资分析助手"])


# ===== 健康检查 =====
@app.get("/health", tags=["系统"])
async def health_check():
    from core.database import is_db_available
    from core.redis_client import is_redis_available
    return {
        "status": "healthy",
        "service": "QuantVision API",
        "version": "1.0.0",
        "db": "connected" if is_db_available() else "unavailable (no-db mode)",
        "redis": "connected" if is_redis_available() else "memory-cache mode",
    }


@app.get("/", tags=["系统"])
async def root():
    return {
        "message": "Welcome to QuantVision API",
        "docs": "/docs",
        "health": "/health",
    }
