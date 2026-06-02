"""
yfinance 数据采集器 - 美股免费历史数据
"""
from typing import List, Optional
import pandas as pd
from datetime import datetime

from data.collectors.base import BaseCollector


class YFinanceCollector(BaseCollector):
    """
    基于 yfinance 的美股数据采集器
    适合：历史日线/周线/月线，基本面概要，免费无需注册
    限制：分钟线仅支持最近60天，无实时报价（有15分钟延迟）
    """

    def __init__(self):
        try:
            import yfinance as yf
            self.yf = yf
        except ImportError:
            raise ImportError("请先安装 yfinance: pip install yfinance")

    def get_stock_list(self, market: str = "US_STOCK") -> pd.DataFrame:
        """返回常见美股标的（yfinance 不提供完整股票列表）"""
        # 主要指数成分股（SP500前100只）
        major_stocks = [
            ("AAPL", "Apple Inc.", "Technology"),
            ("MSFT", "Microsoft Corp.", "Technology"),
            ("GOOGL", "Alphabet Inc.", "Technology"),
            ("AMZN", "Amazon.com Inc.", "Consumer Discretionary"),
            ("NVDA", "NVIDIA Corp.", "Technology"),
            ("META", "Meta Platforms", "Technology"),
            ("TSLA", "Tesla Inc.", "Consumer Discretionary"),
            ("BRK-B", "Berkshire Hathaway", "Financials"),
            ("UNH", "UnitedHealth Group", "Health Care"),
            ("JPM", "JPMorgan Chase", "Financials"),
        ]
        return pd.DataFrame(major_stocks, columns=["symbol", "name", "sector"])

    def get_daily_data(
        self,
        symbol: str,
        start_date: str,
        end_date: str,
        adjust: str = "qfq",  # yfinance 默认自动复权，此参数忽略
    ) -> pd.DataFrame:
        """获取美股日线历史数据"""
        try:
            ticker = self.yf.Ticker(symbol)
            df = ticker.history(
                start=start_date,
                end=end_date,
                auto_adjust=True,  # 自动前复权
                actions=False,
            )
            if df.empty:
                return pd.DataFrame()

            # 统一列名格式
            df = df.reset_index()
            result = pd.DataFrame({
                "time": pd.to_datetime(df["Date"]).dt.tz_localize("UTC") if df["Date"].dt.tz is None else df["Date"].dt.tz_convert("UTC"),
                "symbol": symbol,
                "frequency": "1d",
                "open": df["Open"].astype(float),
                "high": df["High"].astype(float),
                "low": df["Low"].astype(float),
                "close": df["Close"].astype(float),
                "volume": df["Volume"].astype(float),
                "turnover": (df["Close"] * df["Volume"]).astype(float),
            })
            return result
        except Exception as e:
            print(f"[yfinance] 获取 {symbol} 日线失败: {e}")
            return pd.DataFrame()

    def get_minute_data(
        self,
        symbol: str,
        frequency: str = "5m",
        start_date: str = None,
        end_date: str = None,
    ) -> pd.DataFrame:
        """获取分钟线（仅支持最近60天）"""
        try:
            # yfinance interval: 1m/2m/5m/15m/30m/60m/90m/1h
            interval_map = {"1": "1m", "5": "5m", "15": "15m", "30": "30m", "60": "1h"}
            interval = interval_map.get(frequency.replace("m", ""), "5m")

            ticker = self.yf.Ticker(symbol)
            df = ticker.history(
                start=start_date,
                end=end_date,
                interval=interval,
                auto_adjust=True,
            )
            if df.empty:
                return pd.DataFrame()

            df = df.reset_index()
            result = pd.DataFrame({
                "time": df["Datetime"].dt.tz_convert("UTC"),
                "symbol": symbol,
                "frequency": frequency,
                "open": df["Open"].astype(float),
                "high": df["High"].astype(float),
                "low": df["Low"].astype(float),
                "close": df["Close"].astype(float),
                "volume": df["Volume"].astype(float),
                "turnover": (df["Close"] * df["Volume"]).astype(float),
            })
            return result
        except Exception as e:
            print(f"[yfinance] 获取 {symbol} 分钟线失败: {e}")
            return pd.DataFrame()

    def get_realtime_quote(self, symbols: List[str]) -> pd.DataFrame:
        """
        获取实时报价（yfinance 有约15分钟延迟，建议用Alpaca获取实时数据）
        """
        results = []
        for symbol in symbols:
            try:
                ticker = self.yf.Ticker(symbol)
                info = ticker.fast_info
                results.append({
                    "symbol": symbol,
                    "price": getattr(info, "last_price", None),
                    "open": getattr(info, "open", None),
                    "high": getattr(info, "day_high", None),
                    "low": getattr(info, "day_low", None),
                    "pre_close": getattr(info, "previous_close", None),
                    "volume": getattr(info, "last_volume", None),
                    "market_cap": getattr(info, "market_cap", None),
                    "timestamp": datetime.utcnow().isoformat(),
                })
            except Exception as e:
                print(f"[yfinance] 获取 {symbol} 报价失败: {e}")
        return pd.DataFrame(results) if results else pd.DataFrame()

    def get_fundamentals(self, symbol: str) -> dict:
        """获取基本面数据"""
        try:
            ticker = self.yf.Ticker(symbol)
            info = ticker.info
            return {
                "symbol": symbol,
                "pe_ratio": info.get("trailingPE"),
                "pb_ratio": info.get("priceToBook"),
                "ps_ratio": info.get("priceToSalesTrailing12Months"),
                "roe": info.get("returnOnEquity"),
                "roa": info.get("returnOnAssets"),
                "revenue": info.get("totalRevenue"),
                "net_profit": info.get("netIncomeToCommon"),
                "gross_margin": info.get("grossMargins"),
                "net_margin": info.get("profitMargins"),
                "debt_ratio": info.get("debtToEquity"),
                "free_cash_flow": info.get("freeCashflow"),
                "market_cap": info.get("marketCap"),
                "sector": info.get("sector"),
                "industry": info.get("industry"),
                "employees": info.get("fullTimeEmployees"),
                "description": info.get("longBusinessSummary", "")[:500],
            }
        except Exception as e:
            print(f"[yfinance] 获取 {symbol} 基本面失败: {e}")
            return {}
