"""
订单执行器 - 统一处理模拟/实盘下单
"""
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text


class OrderExecutor:
    """订单执行器，根据 mode 路由到不同的 Broker"""

    def __init__(self, mode: str = "paper"):
        self.mode = mode

    async def submit_order(self, user_id: str, order, db: AsyncSession) -> dict:
        """提交订单"""
        from datetime import datetime

        # 风控检查
        risk_ok, risk_msg = await self._risk_check(user_id, order, db)
        if not risk_ok:
            raise ValueError(f"风控检查未通过: {risk_msg}")

        # 选择 Broker
        broker = self._get_broker()

        if broker is None:
            # Paper Trading 本地模拟
            return await self._paper_execute(user_id, order, db)
        else:
            return await self._live_execute(user_id, order, broker, db)

    def _get_broker(self):
        """根据 mode 获取 Broker"""
        if self.mode == "paper":
            return None  # 本地模拟
        elif self.mode == "live":
            from core.config import settings
            if settings.ALPACA_API_KEY:
                from trading.brokers.alpaca_broker import AlpacaBroker
                return AlpacaBroker(
                    api_key=settings.ALPACA_API_KEY,
                    api_secret=settings.ALPACA_API_SECRET,
                    paper=settings.ALPACA_PAPER,
                )
        return None

    async def _risk_check(self, user_id: str, order, db: AsyncSession) -> tuple[bool, str]:
        """简单风控检查"""
        # 检查订单参数合法性
        if order.quantity <= 0:
            return False, "数量必须大于 0"
        if order.order_type == "limit" and not order.price:
            return False, "限价单必须指定价格"
        # 更多风控规则可在此扩展
        return True, "OK"

    async def _paper_execute(self, user_id: str, order, db: AsyncSession) -> dict:
        """模拟单执行：立即以当前价成交"""
        from datetime import datetime
        from data.market_service import MarketService

        svc = MarketService()
        quote = await svc.get_realtime_quote(order.symbol)
        fill_price = order.price if order.order_type == "limit" else (quote.get("price") if quote else 100.0)

        # 记录订单
        result = await db.execute(
            text("""
                INSERT INTO orders
                (user_id, strategy_id, symbol, market, mode, side, order_type, quantity,
                 price, filled_quantity, filled_price, status, broker, created_at, filled_at)
                VALUES
                (:user_id, :strategy_id, :symbol, :market, :mode, :side, :order_type, :quantity,
                 :price, :quantity, :fill_price, 'filled', 'paper', NOW(), NOW())
                RETURNING id
            """),
            {
                "user_id": user_id,
                "strategy_id": order.strategy_id,
                "symbol": order.symbol,
                "market": order.market,
                "mode": "paper",
                "side": order.side,
                "order_type": order.order_type,
                "quantity": order.quantity,
                "price": order.price,
                "fill_price": fill_price,
            },
        )
        order_id = str(result.fetchone().id)

        # 更新持仓
        await self._update_position(user_id, order, fill_price, db)

        return {
            "order_id": order_id,
            "status": "filled",
            "filled_price": fill_price,
            "filled_quantity": order.quantity,
            "mode": "paper",
        }

    async def _live_execute(self, user_id: str, order, broker, db: AsyncSession) -> dict:
        """实盘单执行"""
        from trading.brokers.base import Order as BrokerOrder, OrderSide, OrderType

        broker_order = BrokerOrder(
            symbol=order.symbol,
            side=OrderSide.BUY if order.side == "buy" else OrderSide.SELL,
            order_type=OrderType.MARKET if order.order_type == "market" else OrderType.LIMIT,
            quantity=order.quantity,
            price=order.price,
        )
        result = broker.submit_order(broker_order)

        # 记录订单
        await db.execute(
            text("""
                INSERT INTO orders
                (user_id, strategy_id, symbol, market, mode, side, order_type, quantity,
                 price, broker_order_id, status, broker, created_at)
                VALUES
                (:user_id, :strategy_id, :symbol, :market, 'live', :side, :order_type, :quantity,
                 :price, :broker_order_id, :status, :broker, NOW())
            """),
            {
                "user_id": user_id,
                "strategy_id": order.strategy_id,
                "symbol": order.symbol,
                "market": order.market,
                "side": order.side,
                "order_type": order.order_type,
                "quantity": order.quantity,
                "price": order.price,
                "broker_order_id": result.broker_order_id,
                "status": result.status.value,
                "broker": "alpaca",
            },
        )
        return {"order_id": result.broker_order_id, "status": result.status.value, "mode": "live"}

    async def cancel_order(self, broker_order_id: str, broker_name: str) -> bool:
        """撤单"""
        if broker_name == "paper":
            return True  # 模拟单直接成功
        broker = self._get_broker()
        if broker:
            return broker.cancel_order(broker_order_id)
        return False

    async def _update_position(self, user_id: str, order, fill_price: float, db: AsyncSession):
        """更新持仓记录（模拟单）"""
        if order.side == "buy":
            await db.execute(
                text("""
                    INSERT INTO positions (user_id, strategy_id, mode, symbol, market, quantity, avg_cost, current_price)
                    VALUES (:user_id, :strategy_id, 'paper', :symbol, :market, :qty, :price, :price)
                    ON CONFLICT (user_id, strategy_id, mode, symbol)
                    DO UPDATE SET
                        quantity = positions.quantity + :qty,
                        avg_cost = (positions.avg_cost * positions.quantity + :price * :qty) / (positions.quantity + :qty),
                        current_price = :price,
                        updated_at = NOW()
                """),
                {
                    "user_id": user_id,
                    "strategy_id": order.strategy_id,
                    "symbol": order.symbol,
                    "market": order.market,
                    "qty": order.quantity,
                    "price": fill_price,
                },
            )
        else:
            await db.execute(
                text("""
                    UPDATE positions SET quantity = quantity - :qty, updated_at = NOW()
                    WHERE user_id = :user_id AND symbol = :symbol AND mode = 'paper'
                      AND COALESCE(strategy_id::text, '') = COALESCE(:strategy_id, '')
                """),
                {
                    "user_id": user_id,
                    "symbol": order.symbol,
                    "qty": order.quantity,
                    "strategy_id": order.strategy_id,
                },
            )
