"""
Alpaca Markets 采集器 - 美股实时行情 + 实盘交易
"""
from typing import List, Optional
import pandas as pd
from datetime import datetime

from data.collectors.base import BaseCollector


class AlpacaCollector(BaseCollector):
    """
    基于 Alpaca Markets API 的美股数据采集器
    - 免费实时/延迟行情（需申请 API Key）
    - 支持纸交易（Paper Trading）和实盘
    申请地址: https://alpaca.markets/
    """

    def __init__(self, api_key: str, api_secret: str, paper: bool = True):
        self.api_key = api_key
        self.api_secret = api_secret
        self.paper = paper
        try:
            from alpaca.data import StockHistoricalDataClient
            from alpaca.data.timeframe import TimeFrame
            self.client = StockHistoricalDataClient(api_key, api_secret)
            self.TimeFrame = TimeFrame
        except ImportError:
            raise ImportError("请先安装 alpaca-py: pip install alpaca-py")

    def get_stock_list(self, market: str = "US_STOCK") -> pd.DataFrame:
        """获取可交易资产列表"""
        try:
            from alpaca.trading.client import TradingClient
            trading_client = TradingClient(self.api_key, self.api_secret, paper=self.paper)
            assets = trading_client.get_all_assets()
            result = []
            for asset in assets:
                if asset.status == "active" and asset.tradable:
                    result.append({
                        "symbol": asset.symbol,
                        "name": asset.name,
                        "market": "US_STOCK",
                        "exchange": str(asset.exchange),
                    })
            return pd.DataFrame(result)
        except Exception as e:
            print(f"[Alpaca] 获取资产列表失败: {e}")
            return pd.DataFrame()

    def get_daily_data(
        self,
        symbol: str,
        start_date: str,
        end_date: str,
        adjust: str = "qfq",
    ) -> pd.DataFrame:
        """获取美股历史日线数据"""
        try:
            from alpaca.data.requests import StockBarsRequest
            from alpaca.data.timeframe import TimeFrame, TimeFrameUnit
            import datetime as dt

            request = StockBarsRequest(
                symbol_or_symbols=symbol,
                timeframe=TimeFrame(1, TimeFrameUnit.Day),
                start=dt.datetime.strptime(start_date, "%Y-%m-%d"),
                end=dt.datetime.strptime(end_date, "%Y-%m-%d"),
                adjustment="all",  # 自动复权
            )
            bars = self.client.get_stock_bars(request)
            df = bars.df

            if df.empty:
                return pd.DataFrame()

            df = df.reset_index()
            result = pd.DataFrame({
                "time": pd.to_datetime(df["timestamp"]).dt.tz_convert("UTC"),
                "symbol": symbol,
                "frequency": "1d",
                "open": df["open"].astype(float),
                "high": df["high"].astype(float),
                "low": df["low"].astype(float),
                "close": df["close"].astype(float),
                "volume": df["volume"].astype(float),
                "turnover": (df["close"] * df["volume"]).astype(float),
            })
            return result
        except Exception as e:
            print(f"[Alpaca] 获取 {symbol} 日线失败: {e}")
            return pd.DataFrame()

    def get_realtime_quote(self, symbols: List[str]) -> pd.DataFrame:
        """获取实时报价（Alpaca 提供真实实时价格）"""
        try:
            from alpaca.data.requests import StockLatestQuoteRequest, StockLatestTradeRequest

            quote_request = StockLatestQuoteRequest(symbol_or_symbols=symbols)
            quotes = self.client.get_stock_latest_quote(quote_request)

            trade_request = StockLatestTradeRequest(symbol_or_symbols=symbols)
            trades = self.client.get_stock_latest_trade(trade_request)

            results = []
            for symbol in symbols:
                quote = quotes.get(symbol)
                trade = trades.get(symbol)
                if quote and trade:
                    results.append({
                        "symbol": symbol,
                        "price": float(trade.price),
                        "bid": float(quote.bid_price),
                        "ask": float(quote.ask_price),
                        "volume": float(trade.size),
                        "timestamp": trade.timestamp.isoformat(),
                    })
            return pd.DataFrame(results) if results else pd.DataFrame()
        except Exception as e:
            print(f"[Alpaca] 获取实时行情失败: {e}")
            return pd.DataFrame()

    def get_minute_data(
        self,
        symbol: str,
        frequency: str = "5",
        start_date: str = None,
        end_date: str = None,
    ) -> pd.DataFrame:
        """获取分钟线数据"""
        try:
            from alpaca.data.requests import StockBarsRequest
            from alpaca.data.timeframe import TimeFrame, TimeFrameUnit
            import datetime as dt

            freq_map = {"1": TimeFrame(1, TimeFrameUnit.Minute),
                        "5": TimeFrame(5, TimeFrameUnit.Minute),
                        "15": TimeFrame(15, TimeFrameUnit.Minute),
                        "30": TimeFrame(30, TimeFrameUnit.Minute),
                        "60": TimeFrame(1, TimeFrameUnit.Hour)}
            tf = freq_map.get(str(frequency).replace("m", ""), TimeFrame(5, TimeFrameUnit.Minute))

            request = StockBarsRequest(
                symbol_or_symbols=symbol,
                timeframe=tf,
                start=dt.datetime.strptime(start_date, "%Y-%m-%d") if start_date else None,
                end=dt.datetime.strptime(end_date, "%Y-%m-%d") if end_date else None,
            )
            bars = self.client.get_stock_bars(request)
            df = bars.df
            if df.empty:
                return pd.DataFrame()

            df = df.reset_index()
            result = pd.DataFrame({
                "time": pd.to_datetime(df["timestamp"]).dt.tz_convert("UTC"),
                "symbol": symbol,
                "frequency": f"{frequency}m",
                "open": df["open"].astype(float),
                "high": df["high"].astype(float),
                "low": df["low"].astype(float),
                "close": df["close"].astype(float),
                "volume": df["volume"].astype(float),
                "turnover": (df["close"] * df["volume"]).astype(float),
            })
            return result
        except Exception as e:
            print(f"[Alpaca] 获取 {symbol} 分钟线失败: {e}")
            return pd.DataFrame()
