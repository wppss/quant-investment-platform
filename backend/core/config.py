"""
全局配置管理 - 基于 pydantic-settings 从环境变量加载
"""
from typing import List, Optional
from pydantic_settings import BaseSettings
from pydantic import field_validator


class Settings(BaseSettings):
    # ===== 应用基础 =====
    APP_NAME: str = "QuantVision"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False
    SECRET_KEY: str = "your_very_long_random_jwt_secret_key_here"

    # ===== 数据库 =====
    DATABASE_URL: str = "postgresql+asyncpg://quantvision:quantvision_secret_2024@localhost:5432/quantvision"
    DATABASE_SYNC_URL: str = "postgresql://quantvision:quantvision_secret_2024@localhost:5432/quantvision"
    DB_POOL_SIZE: int = 20
    DB_MAX_OVERFLOW: int = 40

    # ===== Redis =====
    REDIS_URL: str = "redis://localhost:6379/0"

    # ===== JWT =====
    JWT_SECRET_KEY: str = "quantvision_jwt_secret_change_in_production"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 1440  # 24小时

    # ===== CORS =====
    CORS_ORIGINS: List[str] = [
        "http://localhost:3000",
        "http://localhost:5173",
        "http://127.0.0.1:3000",
    ]

    # ===== 数据源 =====
    TUSHARE_TOKEN: Optional[str] = None
    ALPACA_API_KEY: Optional[str] = None
    ALPACA_API_SECRET: Optional[str] = None
    ALPACA_PAPER: bool = True

    # ===== AI / LLM =====
    OPENAI_API_KEY: Optional[str] = None       # 同时用作 Anthropic API Key
    OPENAI_MODEL: str = "claude-opus-4-6"      # 默认模型（支持 claude / gpt 系列）
    OPENAI_BASE_URL: str = "https://api.openai.com/v1"  # 代理地址
    # Anthropic 直连配置（与 OPENAI_API_KEY 复用同一个 key）
    ANTHROPIC_BASE_URL: Optional[str] = None   # 留空则自动取 OPENAI_BASE_URL

    # ===== MLflow =====
    MLFLOW_TRACKING_URI: str = "http://localhost:5000"

    # ===== MinIO =====
    MINIO_ENDPOINT: str = "localhost:9000"
    MINIO_ACCESS_KEY: str = "quantvision"
    MINIO_SECRET_KEY: str = "quantvision_minio_2024"
    MINIO_SECURE: bool = False

    # ===== Celery =====
    CELERY_BROKER_URL: str = "redis://localhost:6379/1"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/2"

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, v):
        if isinstance(v, str):
            return [i.strip() for i in v.split(",")]
        return v

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = True
        extra = "ignore"


settings = Settings()
