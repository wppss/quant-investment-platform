"""
策略 API - 策略 CRUD（支持无DB内存模式）
"""
import uuid
from typing import Optional, List
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text

from core.database import get_db
from core.security import get_current_user
from core.response import ApiResponse

router = APIRouter()

# 内存策略存储（无DB降级）
_mem_strategies: dict = {}

# 内置策略模板代码
STRATEGY_TEMPLATES = {
    "ma_cross": {
        "name": "双均线交叉策略",
        "description": "短期均线上穿长期均线买入，下穿卖出",
        "market": "A_SHARE",
        "code": """import backtrader as bt

class MACrossStrategy(bt.Strategy):
    params = (
        ('fast_period', 5),
        ('slow_period', 20),
    )

    def __init__(self):
        self.fast_ma = bt.indicators.SMA(period=self.params.fast_period)
        self.slow_ma = bt.indicators.SMA(period=self.params.slow_period)
        self.crossover = bt.indicators.CrossOver(self.fast_ma, self.slow_ma)

    def next(self):
        if self.crossover > 0:  # 金叉买入
            if not self.position:
                self.buy()
        elif self.crossover < 0:  # 死叉卖出
            if self.position:
                self.sell()
""",
    },
    "rsi_reversal": {
        "name": "RSI 超买超卖策略",
        "description": "RSI<30 超卖买入，RSI>70 超买卖出",
        "market": "A_SHARE",
        "code": """import backtrader as bt

class RSIStrategy(bt.Strategy):
    params = (
        ('rsi_period', 14),
        ('rsi_low', 30),
        ('rsi_high', 70),
    )

    def __init__(self):
        self.rsi = bt.indicators.RSI(period=self.params.rsi_period)

    def next(self):
        if self.rsi < self.params.rsi_low:
            if not self.position:
                self.buy()
        elif self.rsi > self.params.rsi_high:
            if self.position:
                self.sell()
""",
    },
    "macd_cross": {
        "name": "MACD 金叉死叉策略",
        "description": "MACD DIF上穿SIGNAL金叉买入，死叉卖出",
        "market": "A_SHARE",
        "code": """import backtrader as bt

class MACDStrategy(bt.Strategy):
    def __init__(self):
        self.macd = bt.indicators.MACD()
        self.crossover = bt.indicators.CrossOver(
            self.macd.macd, self.macd.signal
        )

    def next(self):
        if self.crossover > 0:
            if not self.position:
                self.buy()
        elif self.crossover < 0:
            if self.position:
                self.sell()
""",
    },
}


class StrategyCreate(BaseModel):
    name: str
    description: Optional[str] = None
    market: str = "A_SHARE"
    code: str = ""
    tags: Optional[List[str]] = []


class StrategyUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    code: Optional[str] = None
    tags: Optional[List[str]] = None


class TemplateRequest(BaseModel):
    template_id: str


def _get_user_strategies(user_id: str) -> List[dict]:
    return [s for s in _mem_strategies.values() if s["user_id"] == user_id]


@router.get("/", response_model=ApiResponse)
async def list_strategies(
    market: Optional[str] = None,
    page: int = 1,
    page_size: int = 20,
    db: Optional[AsyncSession] = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """获取当前用户的策略列表"""
    if db:
        try:
            params = {"user_id": current_user["user_id"], "limit": page_size, "offset": (page - 1) * page_size}
            conditions = ["user_id = :user_id", "status != 'archived'"]
            if market:
                conditions.append("market = :market")
                params["market"] = market
            where = " AND ".join(conditions)
            count = await db.execute(text(f"SELECT COUNT(*) FROM strategies WHERE {where}"), params)
            total = count.scalar()
            result = await db.execute(
                text(f"""SELECT id as strategy_id, name, description, market, status, tags, created_at
                    FROM strategies WHERE {where} ORDER BY updated_at DESC LIMIT :limit OFFSET :offset"""),
                params,
            )
            strategies = [dict(r._mapping) for r in result.fetchall()]
            return ApiResponse.ok({"total": total, "items": strategies, "page": page})
        except Exception:
            pass

    # 内存模式
    strategies = _get_user_strategies(current_user["user_id"])
    if market:
        strategies = [s for s in strategies if s["market"] == market]
    return ApiResponse.ok({"total": len(strategies), "items": strategies, "page": 1})


@router.post("/", response_model=ApiResponse)
async def create_strategy(
    req: StrategyCreate,
    db: Optional[AsyncSession] = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """创建策略"""
    if db:
        try:
            import json
            result = await db.execute(
                text("""INSERT INTO strategies (user_id, name, description, market, code, tags)
                    VALUES (:user_id, :name, :description, :market, :code, :tags)
                    RETURNING id, name, market, created_at"""),
                {"user_id": current_user["user_id"], "name": req.name,
                 "description": req.description, "market": req.market,
                 "code": req.code, "tags": json.dumps(req.tags or [])},
            )
            row = result.fetchone()
            return ApiResponse.ok(dict(row._mapping), "策略创建成功")
        except Exception:
            pass

    # 内存模式
    strategy_id = str(uuid.uuid4())
    strategy = {
        "strategy_id": strategy_id,
        "user_id": current_user["user_id"],
        "name": req.name,
        "description": req.description,
        "market": req.market,
        "code": req.code,
        "tags": req.tags or [],
        "status": "inactive",
        "created_at": datetime.utcnow().isoformat(),
    }
    _mem_strategies[strategy_id] = strategy
    return ApiResponse.ok(strategy, "策略创建成功")


@router.post("/from-template", response_model=ApiResponse)
async def create_from_template(
    req: TemplateRequest,
    db: Optional[AsyncSession] = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """从内置模板创建策略"""
    tpl = STRATEGY_TEMPLATES.get(req.template_id)
    if not tpl:
        raise HTTPException(status_code=404, detail=f"模板 {req.template_id} 不存在")

    strategy_id = str(uuid.uuid4())
    strategy = {
        "strategy_id": strategy_id,
        "user_id": current_user["user_id"],
        "name": tpl["name"],
        "description": tpl["description"],
        "market": tpl["market"],
        "code": tpl["code"],
        "tags": [],
        "status": "inactive",
        "created_at": datetime.utcnow().isoformat(),
    }
    _mem_strategies[strategy_id] = strategy
    return ApiResponse.ok(strategy, "策略创建成功")


@router.get("/templates", response_model=ApiResponse)
async def list_templates():
    """获取所有策略模板"""
    templates = [
        {"id": k, "name": v["name"], "description": v["description"], "market": v["market"]}
        for k, v in STRATEGY_TEMPLATES.items()
    ]
    return ApiResponse.ok(templates)


@router.get("/{strategy_id}", response_model=ApiResponse)
async def get_strategy(
    strategy_id: str,
    db: Optional[AsyncSession] = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """获取策略详情"""
    strategy = _mem_strategies.get(strategy_id)
    if not strategy:
        raise HTTPException(status_code=404, detail="策略不存在")
    return ApiResponse.ok(strategy)


@router.put("/{strategy_id}", response_model=ApiResponse)
async def update_strategy(
    strategy_id: str,
    req: StrategyUpdate,
    db: Optional[AsyncSession] = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """更新策略"""
    strategy = _mem_strategies.get(strategy_id)
    if not strategy or strategy["user_id"] != current_user["user_id"]:
        raise HTTPException(status_code=404, detail="策略不存在")
    if req.name: strategy["name"] = req.name
    if req.description: strategy["description"] = req.description
    if req.code: strategy["code"] = req.code
    if req.tags is not None: strategy["tags"] = req.tags
    return ApiResponse.ok(strategy, "更新成功")


@router.delete("/{strategy_id}", response_model=ApiResponse)
async def delete_strategy(
    strategy_id: str,
    db: Optional[AsyncSession] = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """删除策略"""
    strategy = _mem_strategies.pop(strategy_id, None)
    if not strategy:
        raise HTTPException(status_code=404, detail="策略不存在")
    return ApiResponse.ok(None, "删除成功")
