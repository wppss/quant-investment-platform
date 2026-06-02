"""
统一 Broker 接口基类
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import List, Optional
from enum import Enum


class OrderSide(Enum):
    BUY = "buy"
    SELL = "sell"


class OrderType(Enum):
    MARKET = "market"
    LIMIT = "limit"
    STOP = "stop"
    STOP_LIMIT = "stop_limit"


class OrderStatus(Enum):
    PENDING = "pending"
    PARTIAL = "partial"
    FILLED = "filled"
    CANCELLED = "cancelled"
    REJECTED = "rejected"


@dataclass
class Order:
    symbol: str
    side: OrderSide
    order_type: OrderType
    quantity: float
    price: Optional[float] = None
    stop_price: Optional[float] = None
    strategy_id: Optional[str] = None


@dataclass
class OrderResult:
    broker_order_id: str
    status: OrderStatus
    filled_quantity: float = 0.0
    filled_price: Optional[float] = None
    commission: float = 0.0
    message: str = ""


@dataclass
class Position:
    symbol: str
    quantity: float
    avg_cost: float
    current_price: float
    market_value: float
    unrealized_pnl: float
    pnl_percentage: float


@dataclass
class Account:
    total_value: float
    cash: float
    market_value: float
    unrealized_pnl: float
    day_pnl: float = 0.0


class BaseBroker(ABC):
    """统一券商接口基类"""

    @abstractmethod
    def submit_order(self, order: Order) -> OrderResult:
        pass

    @abstractmethod
    def cancel_order(self, broker_order_id: str) -> bool:
        pass

    @abstractmethod
    def get_order_status(self, broker_order_id: str) -> OrderResult:
        pass

    @abstractmethod
    def get_position(self, symbol: str) -> Optional[Position]:
        pass

    @abstractmethod
    def get_all_positions(self) -> List[Position]:
        pass

    @abstractmethod
    def get_account(self) -> Account:
        pass
