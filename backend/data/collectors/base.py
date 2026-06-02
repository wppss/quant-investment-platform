"""
数据采集器基类
"""
from abc import ABC, abstractmethod
from typing import List, Optional
import pandas as pd


class BaseCollector(ABC):
    """所有数据采集器的抽象基类"""

    @abstractmethod
    def get_stock_list(self, market: str) -> pd.DataFrame:
        """
        获取股票列表
        返回 DataFrame: symbol, name, market, sector, industry, exchange
        """
        pass

    @abstractmethod
    def get_daily_data(
        self,
        symbol: str,
        start_date: str,
        end_date: str,
        adjust: str = "qfq",
    ) -> pd.DataFrame:
        """
        获取日线历史数据
        返回 DataFrame: time, open, high, low, close, volume, turnover
        """
        pass

    def get_minute_data(
        self,
        symbol: str,
        frequency: str,
        start_date: str,
        end_date: str,
    ) -> pd.DataFrame:
        """获取分钟线数据（子类按需实现）"""
        raise NotImplementedError(f"{self.__class__.__name__} 不支持分钟线数据")

    @abstractmethod
    def get_realtime_quote(self, symbols: List[str]) -> pd.DataFrame:
        """
        获取实时报价
        返回 DataFrame: symbol, price, open, high, low, pre_close, change, pct_change, volume, turnover
        """
        pass

    # ===== 工具方法 =====

    @staticmethod
    def normalize_ashare_symbol(code: str) -> str:
        """
        标准化A股代码格式
        600519 -> 600519.SH（上交所）
        000858 -> 000858.SZ（深交所）
        688001 -> 688001.SH（科创板）
        300750 -> 300750.SZ（创业板）
        """
        code = str(code).strip().zfill(6)
        if code.startswith(("6", "9")):
            return f"{code}.SH"
        elif code.startswith(("5",)):
            return f"{code}.SH"  # ETF
        else:
            return f"{code}.SZ"

    @staticmethod
    def normalize_columns(df: pd.DataFrame, col_map: dict) -> pd.DataFrame:
        """重命名列名为标准格式"""
        return df.rename(columns=col_map)
