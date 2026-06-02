"""
账户资产服务
"""
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text


class AccountService:
    """账户资产汇总服务"""

    async def get_account_summary(
        self,
        user_id: str,
        mode: str = "paper",
        strategy_id: Optional[str] = None,
        db: AsyncSession = None,
    ) -> dict:
        """获取账户资产概览"""
        if mode == "live":
            return await self._get_live_account()

        # 模拟账户：从持仓表汇总
        params = {"user_id": user_id, "mode": mode}
        conditions = ["user_id = :user_id", "mode = :mode", "quantity > 0"]
        if strategy_id:
            conditions.append("strategy_id = :strategy_id")
            params["strategy_id"] = strategy_id

        where = " AND ".join(conditions)

        if db is None:
            return {"total_value": 0, "cash": 0, "market_value": 0, "unrealized_pnl": 0}

        result = await db.execute(
            text(f"""
                SELECT
                    SUM(quantity * current_price) as market_value,
                    SUM(quantity * (current_price - avg_cost)) as unrealized_pnl,
                    COUNT(*) as position_count
                FROM positions
                WHERE {where}
            """),
            params,
        )
        row = result.fetchone()
        market_value = float(row.market_value or 0)
        unrealized_pnl = float(row.unrealized_pnl or 0)

        # 从最新账户快照获取现金（简化）
        cash = 1_000_000 - market_value + unrealized_pnl  # 模拟计算

        return {
            "total_value": round(market_value + cash, 2),
            "cash": round(cash, 2),
            "market_value": round(market_value, 2),
            "unrealized_pnl": round(unrealized_pnl, 2),
            "position_count": int(row.position_count or 0),
            "mode": mode,
        }

    async def _get_live_account(self) -> dict:
        """从实盘 Broker 获取账户信息"""
        from core.config import settings
        if settings.ALPACA_API_KEY:
            from trading.brokers.alpaca_broker import AlpacaBroker
            broker = AlpacaBroker(
                settings.ALPACA_API_KEY,
                settings.ALPACA_API_SECRET,
                settings.ALPACA_PAPER,
            )
            acct = broker.get_account()
            return {
                "total_value": acct.total_value,
                "cash": acct.cash,
                "market_value": acct.market_value,
                "unrealized_pnl": acct.unrealized_pnl,
                "day_pnl": acct.day_pnl,
                "mode": "live",
            }
        raise ValueError("未配置 Alpaca API Key")
