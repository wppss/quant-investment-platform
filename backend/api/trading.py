"""
交易 API - 模拟/实盘下单、持仓管理、账户查询（支持无DB内存模式）
"""
import uuid
from typing import Optional, List
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_db
from core.security import get_current_user
from core.response import ApiResponse

router = APIRouter()

# 内存存储（无DB降级）
_mem_orders: dict = {}
_mem_positions: dict = {}  # key: "user_id:symbol:mode"


class OrderRequest(BaseModel):
    symbol: str
    side: str                     # buy / sell
    order_type: str = "market"
    quantity: float
    price: Optional[float] = None
    strategy_id: Optional[str] = None
    mode: str = "paper"


def _sim_fill_price(symbol: str, side: str, price: Optional[float]) -> float:
    """模拟成交价（无行情时用随机价格）"""
    import random
    base_prices = {
        "AAPL": 185.0, "NVDA": 875.0, "MSFT": 415.0, "GOOGL": 175.0,
        "600519.SH": 1680.0, "000858.SZ": 130.0, "601318.SH": 47.0,
    }
    base = base_prices.get(symbol, 100.0)
    if price:
        return price
    slippage = random.uniform(0.999, 1.001)
    return round(base * slippage, 3)


@router.post("/order", response_model=ApiResponse)
async def create_order(
    req: OrderRequest,
    db: Optional[AsyncSession] = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """下单（模拟/实盘）"""
    # 实盘：通过 Alpaca 提交
    if req.mode == "live":
        from core.config import settings
        if not settings.ALPACA_API_KEY:
            raise HTTPException(status_code=400, detail="实盘需先配置 ALPACA_API_KEY")
        from trading.order_executor import OrderExecutor
        executor = OrderExecutor(mode="live")
        result = await executor.submit_order(
            user_id=current_user["user_id"], order=req, db=db
        )
        return ApiResponse.ok(result, "实盘订单已提交")

    # 模拟盘：内存撮合
    order_id = str(uuid.uuid4())
    fill_price = _sim_fill_price(req.symbol, req.side, req.price)
    order = {
        "order_id": order_id,
        "user_id": current_user["user_id"],
        "symbol": req.symbol,
        "side": req.side,
        "order_type": req.order_type,
        "quantity": req.quantity,
        "price": req.price,
        "status": "filled",
        "filled_quantity": req.quantity,
        "filled_price": fill_price,
        "mode": req.mode,
        "created_at": datetime.utcnow().isoformat(),
    }
    _mem_orders[order_id] = order

    # 更新内存持仓
    pos_key = f"{current_user['user_id']}:{req.symbol}:{req.mode}"
    position = _mem_positions.get(pos_key, {
        "symbol": req.symbol,
        "quantity": 0.0,
        "avg_cost": 0.0,
        "current_price": fill_price,
        "mode": req.mode,
    })
    if req.side == "buy":
        total_cost = position["avg_cost"] * position["quantity"] + fill_price * req.quantity
        position["quantity"] += req.quantity
        position["avg_cost"] = round(total_cost / position["quantity"], 3) if position["quantity"] > 0 else 0
    else:
        position["quantity"] = max(0, position["quantity"] - req.quantity)

    position["current_price"] = fill_price
    if position["quantity"] > 0:
        _mem_positions[pos_key] = position
    elif pos_key in _mem_positions:
        del _mem_positions[pos_key]

    return ApiResponse.ok(order, "模拟下单成功，已撮合成交")


@router.delete("/order/{order_id}", response_model=ApiResponse)
async def cancel_order(
    order_id: str,
    db: Optional[AsyncSession] = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """撤单"""
    order = _mem_orders.get(order_id)
    if not order or order["user_id"] != current_user["user_id"]:
        raise HTTPException(status_code=404, detail="订单不存在")
    if order["status"] not in ("pending", "partial"):
        raise HTTPException(status_code=400, detail=f"当前状态 {order['status']} 无法撤单")
    order["status"] = "cancelled"
    return ApiResponse.ok({"order_id": order_id, "status": "cancelled"}, "撤单成功")


@router.get("/orders", response_model=ApiResponse)
async def list_orders(
    mode: str = "paper",
    symbol: Optional[str] = None,
    page: int = 1,
    page_size: int = 20,
    db: Optional[AsyncSession] = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """获取订单列表"""
    orders = [
        o for o in _mem_orders.values()
        if o["user_id"] == current_user["user_id"] and o["mode"] == mode
    ]
    if symbol:
        orders = [o for o in orders if o["symbol"] == symbol]
    orders.sort(key=lambda x: x["created_at"], reverse=True)
    total = len(orders)
    start = (page - 1) * page_size
    return ApiResponse.ok({"total": total, "items": orders[start:start + page_size], "page": page})


@router.get("/positions", response_model=ApiResponse)
async def get_positions(
    mode: str = "paper",
    db: Optional[AsyncSession] = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """获取持仓列表"""
    positions = [
        p for p in _mem_positions.values()
        if p.get("mode") == mode
    ]
    # 补充计算字段
    result = []
    for p in positions:
        market_value = p["quantity"] * p["current_price"]
        unrealized_pnl = (p["current_price"] - p["avg_cost"]) * p["quantity"]
        pnl_pct = ((p["current_price"] - p["avg_cost"]) / p["avg_cost"] * 100) if p["avg_cost"] > 0 else 0
        result.append({
            **p,
            "market_value": round(market_value, 2),
            "unrealized_pnl": round(unrealized_pnl, 2),
            "pnl_percentage": round(pnl_pct, 2),
        })
    return ApiResponse.ok(result)


@router.get("/account", response_model=ApiResponse)
async def get_account(
    mode: str = "paper",
    strategy_id: Optional[str] = None,
    db: Optional[AsyncSession] = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """获取账户资产概览"""
    if mode == "live":
        from core.config import settings
        if not settings.ALPACA_API_KEY:
            raise HTTPException(status_code=400, detail="实盘需配置 ALPACA_API_KEY")
        from trading.account_service import AccountService
        svc = AccountService()
        data = await svc._get_live_account()
        return ApiResponse.ok(data)

    # 模拟账户：从内存持仓汇总
    positions = [p for p in _mem_positions.values() if p.get("mode") == mode]
    market_value = sum(p["quantity"] * p["current_price"] for p in positions)
    unrealized_pnl = sum((p["current_price"] - p["avg_cost"]) * p["quantity"] for p in positions)
    initial_cash = 1_000_000.0
    invested = sum(p["avg_cost"] * p["quantity"] for p in positions)
    cash = initial_cash - invested
    return ApiResponse.ok({
        "total_value": round(market_value + cash, 2),
        "cash": round(cash, 2),
        "market_value": round(market_value, 2),
        "unrealized_pnl": round(unrealized_pnl, 2),
        "position_count": len(positions),
        "mode": mode,
        "initial_cash": initial_cash,
    })
