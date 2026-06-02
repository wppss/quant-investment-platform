"""
Alpaca Markets Broker 实现 - 美股实盘/纸交易
"""
from typing import List, Optional
from trading.brokers.base import BaseBroker, Order, OrderResult, Position, Account, OrderStatus


class AlpacaBroker(BaseBroker):
    """
    Alpaca Markets 美股实盘/纸交易 Broker
    - 零佣金
    - 支持 Paper Trading
    - 申请: https://alpaca.markets/
    """

    def __init__(self, api_key: str, api_secret: str, paper: bool = True):
        self.api_key = api_key
        self.api_secret = api_secret
        self.paper = paper
        try:
            from alpaca.trading.client import TradingClient
            self.client = TradingClient(api_key, api_secret, paper=paper)
        except ImportError:
            raise ImportError("请先安装 alpaca-py: pip install alpaca-py")

    def submit_order(self, order: Order) -> OrderResult:
        """提交订单"""
        try:
            from alpaca.trading.requests import MarketOrderRequest, LimitOrderRequest
            from alpaca.trading.enums import OrderSide as AlpacaSide, TimeInForce

            alpaca_side = AlpacaSide.BUY if order.side.value == "buy" else AlpacaSide.SELL

            if order.order_type.value == "market":
                req = MarketOrderRequest(
                    symbol=order.symbol,
                    qty=order.quantity,
                    side=alpaca_side,
                    time_in_force=TimeInForce.DAY,
                )
            else:
                req = LimitOrderRequest(
                    symbol=order.symbol,
                    qty=order.quantity,
                    side=alpaca_side,
                    limit_price=order.price,
                    time_in_force=TimeInForce.GTC,
                )

            result = self.client.submit_order(req)
            return OrderResult(
                broker_order_id=str(result.id),
                status=OrderStatus.PENDING,
                message="Alpaca 订单已提交",
            )
        except Exception as e:
            return OrderResult(
                broker_order_id="",
                status=OrderStatus.REJECTED,
                message=str(e),
            )

    def cancel_order(self, broker_order_id: str) -> bool:
        try:
            self.client.cancel_order_by_id(broker_order_id)
            return True
        except Exception:
            return False

    def get_order_status(self, broker_order_id: str) -> OrderResult:
        try:
            order = self.client.get_order_by_id(broker_order_id)
            status_map = {
                "pending_new": OrderStatus.PENDING,
                "new": OrderStatus.PENDING,
                "partially_filled": OrderStatus.PARTIAL,
                "filled": OrderStatus.FILLED,
                "canceled": OrderStatus.CANCELLED,
                "rejected": OrderStatus.REJECTED,
            }
            status = status_map.get(str(order.status), OrderStatus.PENDING)
            return OrderResult(
                broker_order_id=broker_order_id,
                status=status,
                filled_quantity=float(order.filled_qty or 0),
                filled_price=float(order.filled_avg_price or 0) if order.filled_avg_price else None,
            )
        except Exception as e:
            return OrderResult(broker_order_id=broker_order_id, status=OrderStatus.REJECTED, message=str(e))

    def get_position(self, symbol: str) -> Optional[Position]:
        try:
            pos = self.client.get_open_position(symbol)
            return Position(
                symbol=symbol,
                quantity=float(pos.qty),
                avg_cost=float(pos.avg_entry_price),
                current_price=float(pos.current_price),
                market_value=float(pos.market_value),
                unrealized_pnl=float(pos.unrealized_pl),
                pnl_percentage=float(pos.unrealized_plpc) * 100,
            )
        except Exception:
            return None

    def get_all_positions(self) -> List[Position]:
        try:
            positions = self.client.get_all_positions()
            return [
                Position(
                    symbol=p.symbol,
                    quantity=float(p.qty),
                    avg_cost=float(p.avg_entry_price),
                    current_price=float(p.current_price),
                    market_value=float(p.market_value),
                    unrealized_pnl=float(p.unrealized_pl),
                    pnl_percentage=float(p.unrealized_plpc) * 100,
                )
                for p in positions
            ]
        except Exception:
            return []

    def get_account(self) -> Account:
        try:
            acct = self.client.get_account()
            return Account(
                total_value=float(acct.portfolio_value),
                cash=float(acct.cash),
                market_value=float(acct.long_market_value),
                unrealized_pnl=float(acct.unrealized_pl),
                day_pnl=float(acct.equity) - float(acct.last_equity),
            )
        except Exception as e:
            raise RuntimeError(f"获取 Alpaca 账户信息失败: {e}")
