"""
AKShare 数据采集器 - A股免费数据
"""
import time
from typing import List, Optional
import pandas as pd
from datetime import datetime

from data.collectors.base import BaseCollector


class AKShareCollector(BaseCollector):
    """
    基于 AKShare 的A股数据采集器
    数据来源：东方财富等免费公开数据接口
    适合：实时行情、日线历史、基本面概要数据
    """

    def __init__(self):
        try:
            import akshare as ak
            self.ak = ak
        except ImportError:
            raise ImportError("请先安装 akshare: pip install akshare")

    def get_stock_list(self, market: str = "A_SHARE") -> pd.DataFrame:
        """获取A股所有股票列表"""
        try:
            # 获取A股实时行情（包含所有股票基础信息）
            df = self.ak.stock_zh_a_spot_em()
            result = pd.DataFrame({
                "symbol": df["代码"].apply(self.normalize_ashare_symbol),
                "name": df["名称"],
                "market": "A_SHARE",
                "price": df["最新价"],
                "pct_change": df["涨跌幅"],
            })
            return result
        except Exception as e:
            print(f"[AKShare] 获取股票列表失败: {e}")
            return pd.DataFrame()

    def get_daily_data(
        self,
        symbol: str,
        start_date: str,
        end_date: str,
        adjust: str = "qfq",
    ) -> pd.DataFrame:
        """
        获取A股日线数据
        symbol: 600519.SH 格式
        adjust: qfq(前复权) hfq(后复权) ""(不复权)
        """
        try:
            code = symbol.split(".")[0]
            # AKShare 日期格式: YYYYMMDD
            sd = start_date.replace("-", "")
            ed = end_date.replace("-", "")

            df = self.ak.stock_zh_a_hist(
                symbol=code,
                period="daily",
                start_date=sd,
                end_date=ed,
                adjust=adjust if adjust != "none" else "",
            )

            if df.empty:
                return pd.DataFrame()

            result = pd.DataFrame({
                "time": pd.to_datetime(df["日期"]),
                "symbol": symbol,
                "frequency": "1d",
                "open": df["开盘"].astype(float),
                "high": df["最高"].astype(float),
                "low": df["最低"].astype(float),
                "close": df["收盘"].astype(float),
                "volume": df["成交量"].astype(float),
                "turnover": df["成交额"].astype(float),
                "pct_change": df["涨跌幅"].astype(float),
            })
            result["time"] = result["time"].dt.tz_localize("Asia/Shanghai").dt.tz_convert("UTC")
            return result

        except Exception as e:
            print(f"[AKShare] 获取 {symbol} 日线数据失败: {e}")
            return pd.DataFrame()

    def get_minute_data(
        self,
        symbol: str,
        frequency: str = "5",
        start_date: str = None,
        end_date: str = None,
    ) -> pd.DataFrame:
        """获取分钟线数据（AKShare 支持1/5/15/30/60分钟）"""
        try:
            code = symbol.split(".")[0]
            df = self.ak.stock_zh_a_hist_min_em(
                symbol=code,
                period=frequency,
                start_date=start_date or "",
                end_date=end_date or "",
                adjust="qfq",
            )
            if df.empty:
                return pd.DataFrame()

            result = pd.DataFrame({
                "time": pd.to_datetime(df["时间"]),
                "symbol": symbol,
                "frequency": f"{frequency}m",
                "open": df["开盘"].astype(float),
                "high": df["最高"].astype(float),
                "low": df["最低"].astype(float),
                "close": df["收盘"].astype(float),
                "volume": df["成交量"].astype(float),
                "turnover": df["成交额"].astype(float),
            })
            result["time"] = result["time"].dt.tz_localize("Asia/Shanghai").dt.tz_convert("UTC")
            return result
        except Exception as e:
            print(f"[AKShare] 获取 {symbol} 分钟线失败: {e}")
            return pd.DataFrame()

    def get_realtime_quote(self, symbols: List[str]) -> pd.DataFrame:
        """获取A股实时报价（东方财富数据）"""
        try:
            df = self.ak.stock_zh_a_spot_em()
            codes = [s.split(".")[0] for s in symbols]
            filtered = df[df["代码"].isin(codes)].copy()

            result = pd.DataFrame({
                "symbol": filtered["代码"].apply(self.normalize_ashare_symbol),
                "name": filtered["名称"],
                "price": filtered["最新价"].astype(float),
                "open": filtered["今开"].astype(float),
                "high": filtered["最高"].astype(float),
                "low": filtered["最低"].astype(float),
                "pre_close": filtered["昨收"].astype(float),
                "change": filtered["涨跌额"].astype(float),
                "pct_change": filtered["涨跌幅"].astype(float),
                "volume": filtered["成交量"].astype(float),
                "turnover": filtered["成交额"].astype(float),
                "market_cap": filtered.get("总市值", pd.Series(dtype=float)),
                "pe_ratio": filtered.get("市盈率-动态", pd.Series(dtype=float)),
                "timestamp": datetime.utcnow().isoformat(),
            })
            return result
        except Exception as e:
            print(f"[AKShare] 获取实时行情失败: {e}")
            return pd.DataFrame()

    def get_north_flow(self, date: str = None) -> dict:
        """获取北向资金数据（沪深港通）"""
        try:
            df = self.ak.stock_em_hsgt_board_sz()  # 深港通
            return {"north_flow": df.to_dict("records")}
        except Exception as e:
            print(f"[AKShare] 获取北向资金失败: {e}")
            return {}

    def get_sector_data(self) -> pd.DataFrame:
        """获取行业板块涨跌数据（热力图用）"""
        try:
            df = self.ak.stock_board_industry_summary_ths()
            return df
        except Exception as e:
            print(f"[AKShare] 获取板块数据失败: {e}")
            return pd.DataFrame()

    def get_index_data(self, index_symbol: str, start_date: str, end_date: str) -> pd.DataFrame:
        """
        获取指数数据
        常用指数: sh000001(上证) sz399001(深证) sh000300(沪深300) sh000016(上证50)
        """
        try:
            df = self.ak.stock_zh_index_daily(symbol=index_symbol)
            df = df[(df["date"] >= start_date) & (df["date"] <= end_date)]
            return df
        except Exception as e:
            print(f"[AKShare] 获取指数 {index_symbol} 失败: {e}")
            return pd.DataFrame()
