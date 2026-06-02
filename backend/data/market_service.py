"""
行情数据服务 - 聚合多个数据源，提供统一行情接口
"""
from typing import List, Optional
import pandas as pd
from datetime import datetime, timedelta
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text

from core.config import settings


class MarketService:
    """
    行情数据服务层
    优先从 TimescaleDB 获取历史数据，实时行情走 Redis 缓存
    """

    # 主要指数映射
    INDICES = {
        "sh000001": {"name": "上证指数", "market": "A_SHARE"},
        "sz399001": {"name": "深证成指", "market": "A_SHARE"},
        "sh000300": {"name": "沪深300", "market": "A_SHARE"},
        "sh000016": {"name": "上证50", "market": "A_SHARE"},
        "SPY": {"name": "标普500 ETF", "market": "US_STOCK"},
        "QQQ": {"name": "纳指100 ETF", "market": "US_STOCK"},
        "DIA": {"name": "道指ETF", "market": "US_STOCK"},
    }

    def _get_collector(self, symbol: str):
        """根据 symbol 自动选择采集器"""
        if symbol.endswith(".SH") or symbol.endswith(".SZ"):
            from data.collectors.akshare_collector import AKShareCollector
            return AKShareCollector()
        else:
            # 美股：优先使用 Alpaca（实时），fallback yfinance
            if settings.ALPACA_API_KEY:
                from data.collectors.alpaca_collector import AlpacaCollector
                return AlpacaCollector(
                    settings.ALPACA_API_KEY,
                    settings.ALPACA_API_SECRET,
                    settings.ALPACA_PAPER,
                )
            else:
                from data.collectors.yfinance_collector import YFinanceCollector
                return YFinanceCollector()

    async def get_realtime_quote(self, symbol: str) -> Optional[dict]:
        """获取单只股票实时报价（新浪实时接口，支持含点号的 A 股 symbol）"""
        try:
            import requests
            import re

            if symbol.endswith(".SH") or symbol.endswith(".SZ"):
                code = symbol.replace(".SH", "").replace(".SZ", "")
                prefix = "sh" if symbol.endswith(".SH") else "sz"
                ak_symbol = f"{prefix}{code}"

                url = f"https://hq.sinajs.cn/list={ak_symbol}"
                headers = {
                    "Referer": "https://finance.sina.com.cn",
                    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
                }
                r = requests.get(url, headers=headers, timeout=5)
                m = re.search(r'"(.+?)"', r.text)
                if not m:
                    return None

                parts = m.group(1).split(",")
                # 格式: 股票名,今开,昨收,当前价,最高,最低,...,成交量(手),成交额,...,日期,时间
                if len(parts) < 4 or not parts[3]:
                    return None

                current = float(parts[3])
                prev_close = float(parts[2])
                change = round(current - prev_close, 2)
                pct = round(change / prev_close * 100, 2) if prev_close else 0.0
                return {
                    "symbol": symbol,
                    "name": parts[0].strip(),     # 股票名称（新浪格式第0位）
                    "price": current,
                    "open": float(parts[1]) if parts[1] else None,
                    "high": float(parts[4]) if parts[4] else None,
                    "low": float(parts[5]) if parts[5] else None,
                    "prev_close": prev_close,
                    "change": change,
                    "pct_change": pct,
                    "volume": float(parts[8]) * 100 if len(parts) > 8 and parts[8] else None,
                }
            else:
                # 美股：保持原来的 yfinance 逻辑
                from data.collectors.yfinance_collector import YFinanceCollector
                collector = YFinanceCollector()
                df = collector.get_realtime_quote([symbol])
                if df.empty:
                    return None
                return df.iloc[0].to_dict()

        except Exception as e:
            print(f"[Quote] {symbol} 实时报价失败: {e}")
            return None

    async def get_batch_quotes(self, symbols: List[str]) -> List[dict]:
        """批量获取报价（按市场分组）"""
        ashare_symbols = [s for s in symbols if s.endswith(".SH") or s.endswith(".SZ")]
        us_symbols = [s for s in symbols if not s.endswith(".SH") and not s.endswith(".SZ")]

        results = []
        if ashare_symbols:
            from data.collectors.akshare_collector import AKShareCollector
            collector = AKShareCollector()
            df = collector.get_realtime_quote(ashare_symbols)
            results.extend(df.to_dict("records") if not df.empty else [])

        if us_symbols:
            collector = self._get_collector("AAPL")  # 美股采集器
            df = collector.get_realtime_quote(us_symbols)
            results.extend(df.to_dict("records") if not df.empty else [])

        return results

    async def get_kline(
        self,
        symbol: str,
        frequency: str = "1d",
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        limit: int = 300,
        adjust: str = "qfq",
        db: AsyncSession = None,
    ) -> List[dict]:
        """
        获取K线数据（无DB模式直接调 AKShare / yfinance）
        返回标准格式: [{time, open, high, low, close, volume, turnover}, ...]
        """
        if end_date is None:
            end_date = datetime.now().strftime("%Y-%m-%d")
        if start_date is None:
            days_back = {"1d": 500, "1w": 1500, "5m": 10, "15m": 20, "30m": 30, "60m": 60}
            days = days_back.get(frequency, 300)
            start_date = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")

        # ===== 有DB模式 =====
        if db is not None and frequency == "1d":
            try:
                result = await db.execute(
                    text("""
                        SELECT time, open, high, low, close, volume, turnover
                        FROM market_data
                        WHERE symbol = :symbol AND frequency = :freq
                          AND time >= :start AND time <= :end
                        ORDER BY time DESC
                        LIMIT :limit
                    """),
                    {"symbol": symbol, "freq": frequency,
                     "start": start_date, "end": end_date, "limit": limit},
                )
                rows = result.fetchall()
                if rows:
                    data = [dict(r._mapping) for r in rows]
                    data.reverse()
                    return data
            except Exception as e:
                print(f"[KLine] DB 查询失败: {e}")

        # ===== 无DB / DB 无数据：直接调数据源 =====
        is_ashare = symbol.endswith(".SH") or symbol.endswith(".SZ")

        if is_ashare:
            return await self._get_kline_ashare(symbol, start_date, end_date, limit, adjust)
        else:
            return await self._get_kline_us(symbol, start_date, end_date, limit)

    async def _get_kline_ashare(
        self, symbol: str, start_date: str, end_date: str, limit: int, adjust: str
    ) -> List[dict]:
        """A股 K 线（历史日线 + 新浪实时接口补充今日数据）"""
        try:
            import akshare as ak
            import requests
            import re
            from datetime import datetime

            # symbol 格式转换: 603986.SH → sh603986
            code = symbol.replace(".SH", "").replace(".SZ", "")
            prefix = "sh" if symbol.endswith(".SH") else "sz"
            ak_symbol = f"{prefix}{code}"

            # 日期格式转换: 2024-01-01 → 20240101
            s = start_date.replace("-", "")
            e = end_date.replace("-", "")

            df = ak.stock_zh_a_daily(
                symbol=ak_symbol,
                start_date=s,
                end_date=e,
                adjust=adjust if adjust != "none" else "",
            )
            if df.empty:
                return []

            # 统一字段名（date→time, amount→turnover_amount）
            df = df.rename(columns={"date": "time", "amount": "turnover_amount"})
            if "turnover" not in df.columns:
                df["turnover"] = df.get("turnover_amount", 0)

            df["time"] = df["time"].astype(str)
            cols = ["time", "open", "high", "low", "close", "volume", "turnover"]
            available = [c for c in cols if c in df.columns]
            result = df.tail(limit)[available].to_dict("records")

            # 确保所有数字字段是 Python float
            for row in result:
                for k in ["open", "high", "low", "close", "volume", "turnover"]:
                    if k in row:
                        row[k] = float(row[k]) if row[k] == row[k] else None

            # ── 补充今日实时 K 线（新浪实时接口）──────────────────────────
            today_str = datetime.now().strftime("%Y-%m-%d")
            # 只在交易时段（工作日 9:00-16:00）且最后一条不是今天时才补充
            try:
                if not result or result[-1]["time"] < today_str:
                    url = f"https://hq.sinajs.cn/list={ak_symbol}"
                    headers = {
                        "Referer": "https://finance.sina.com.cn",
                        "User-Agent": "Mozilla/5.0",
                    }
                    r = requests.get(url, headers=headers, timeout=5)
                    m = re.search(r'"(.+?)"', r.text)
                    if m:
                        parts = m.group(1).split(",")
                        # 格式: 股票名,今开,昨收,当前,最高,最低,...,成交量(手),成交额,...,日期,时间
                        if len(parts) >= 9 and parts[1] and float(parts[1]) > 0:
                            today_bar = {
                                "time": today_str,
                                "open": float(parts[1]),
                                "close": float(parts[3]),
                                "high": float(parts[4]),
                                "low": float(parts[5]),
                                "volume": float(parts[8]) * 100,  # 手→股
                                "turnover": float(parts[9]) if len(parts) > 9 and parts[9] else 0.0,
                            }
                            # 如果已有复权因子，用昨收和当前价估算复权价（近似）
                            if adjust in ("qfq", "hfq") and result:
                                last_hist = result[-1]  # 最后一条历史（复权后）
                                # 新浪接口第2个字段是昨日原始收盘
                                prev_raw = float(parts[2]) if parts[2] else None
                                prev_adj = last_hist["close"]
                                if prev_raw and prev_raw > 0:
                                    ratio = prev_adj / prev_raw  # 复权比例
                                    for k in ["open", "close", "high", "low"]:
                                        today_bar[k] = round(today_bar[k] * ratio, 3)
                            result.append(today_bar)
            except Exception as e2:
                print(f"[KLine] 补充今日实时数据失败: {e2}")

            return result

        except Exception as e:
            print(f"[KLine] A股 {symbol} 获取失败: {e}")
            return []

    async def _get_kline_us(
        self, symbol: str, start_date: str, end_date: str, limit: int
    ) -> List[dict]:
        """美股 K 线（使用 yfinance）"""
        try:
            import yfinance as yf
            ticker = yf.Ticker(symbol)
            df = ticker.history(start=start_date, end=end_date, auto_adjust=True)
            if df.empty:
                return []

            df = df.reset_index()
            # yfinance 返回 Date/Datetime 列
            date_col = "Date" if "Date" in df.columns else "Datetime"
            df = df.rename(columns={
                date_col: "time",
                "Open": "open",
                "High": "high",
                "Low": "low",
                "Close": "close",
                "Volume": "volume",
            })
            df["time"] = df["time"].astype(str).str[:10]  # 保留 YYYY-MM-DD
            df["turnover"] = 0.0  # 美股无换手率

            cols = ["time", "open", "high", "low", "close", "volume", "turnover"]
            result = df.tail(limit)[cols].to_dict("records")
            for row in result:
                for k in ["open", "high", "low", "close", "volume"]:
                    if k in row:
                        row[k] = float(row[k]) if row[k] == row[k] else None
            return result

        except Exception as e:
            print(f"[KLine] 美股 {symbol} 获取失败: {e}")
            return []

    async def get_indices(self) -> List[dict]:
        """
        获取主要指数实时行情（A股 + 港股 + 美股）
        数据来源：AKShare stock_hk_index_spot_sina（含A股+港股）+ yfinance（美股ETF）
        """
        indices_data = []

        # ===== A股 + 港股：使用新浪统一接口（稳定可用）=====
        # 说明：stock_hk_index_spot_sina 包含 A股指数(SSECOMP/CSI300/SSE50等) + 港股指数(HSI/HSTECH等)
        #       深证成指(sz399001)、创业板指(sz399006) 在 A股接口中
        HK_SINA_TARGETS = [
            # 港股核心指数（在 stock_hk_index_spot_sina 中）
            ("SSECOMP",  "上证指数",       "A_SHARE"),
            ("CSI300",   "沪深300",        "A_SHARE"),
            ("SSE50",    "上证50",         "A_SHARE"),
            ("HSI",      "恒生指数",       "HK"),
            ("HSTECH",   "恒生科技指数",   "HK"),
            ("HSCEI",    "恒生中企指数",   "HK"),
        ]
        A_SINA_TARGETS = [
            # 宽基指数
            ("sz399001", "深证成指",   "A_SHARE"),
            ("sz399006", "创业板指",   "A_SHARE"),
            ("sh000905", "中证500",    "A_SHARE"),
            ("sh000852", "中证1000",   "A_SHARE"),
            ("sz399303", "国证2000",   "A_SHARE"),  # 中证2000对应国证2000
            ("sh000510", "中证A500",   "A_SHARE"),
            # 科创板系列
            ("sh000688", "科创50",     "A_SHARE"),
            ("sh000680", "科创综指",   "A_SHARE"),
        ]
        try:
            import akshare as ak

            def _parse_row(row, code: str, name: str, market: str) -> dict:
                """安全解析单行指数数据"""
                price = float(row["最新价"]) if row["最新价"] == row["最新价"] else 0.0
                change = float(row["涨跌额"]) if row["涨跌额"] == row["涨跌额"] else 0.0
                pct = float(row["涨跌幅"]) if row["涨跌幅"] == row["涨跌幅"] else 0.0
                return {
                    "symbol": code,
                    "name": name,
                    "market": market,
                    "price": round(price, 3),
                    "change": round(change, 3),
                    "pct_change": round(pct, 3),
                }

            # 港股+A股统一接口
            df_hk_sina = ak.stock_hk_index_spot_sina()
            sina_dict = df_hk_sina.set_index("代码")
            for code, name, market in HK_SINA_TARGETS:
                try:
                    if code in sina_dict.index:
                        indices_data.append(_parse_row(sina_dict.loc[code], code, name, market))
                except Exception as e:
                    print(f"[Index] 解析 {code} 失败: {e}")

            # A股专用接口（深证/创业板）
            df_a_sina = ak.stock_zh_index_spot_sina()
            a_dict = df_a_sina.set_index("代码")
            for code, name, market in A_SINA_TARGETS:
                try:
                    if code in a_dict.index:
                        indices_data.append(_parse_row(a_dict.loc[code], code, name, market))
                except Exception as e:
                    print(f"[Index] 解析A股 {code} 失败: {e}")

        except Exception as e:
            print(f"[Index] AKShare 新浪指数接口失败: {e}")

        # ===== 美股 ETF：yfinance =====
        try:
            from data.collectors.yfinance_collector import YFinanceCollector
            yf = YFinanceCollector()
            for symbol, name in [("SPY", "标普500 ETF"), ("QQQ", "纳指100 ETF"), ("DIA", "道琼斯ETF")]:
                try:
                    df = yf.get_realtime_quote([symbol])
                    if not df.empty:
                        r = df.iloc[0]
                        price = float(r.get("price", 0) or 0)
                        pre_close = float(r.get("pre_close", price) or price)
                        change = round(price - pre_close, 2)
                        pct = round(change / pre_close * 100, 3) if pre_close else 0
                        indices_data.append({
                            "symbol": symbol,
                            "name": name,
                            "market": "US_STOCK",
                            "price": round(price, 2),
                            "change": change,
                            "pct_change": pct,
                        })
                except Exception as e:
                    print(f"[Index] yfinance {symbol} 失败: {e}")
        except Exception as e:
            print(f"[Index] yfinance 整体失败: {e}")

        return indices_data

    async def get_sector_heatmap(self) -> List[dict]:
        """获取A股行业板块涨跌热力图数据"""
        try:
            from data.collectors.akshare_collector import AKShareCollector
            collector = AKShareCollector()
            df = collector.get_sector_data()
            if df.empty:
                return []

            # 取前20个行业
            result = []
            for _, row in df.head(30).iterrows():
                try:
                    result.append({
                        "name": str(row.get("板块名称", "")),
                        "pct_change": float(row.get("涨跌幅", 0) or 0),
                        "stock_count": int(row.get("股票数量", 0) or 0),
                        "leading_stock": str(row.get("领涨股票", "")),
                    })
                except Exception:
                    pass
            return result
        except Exception as e:
            print(f"获取板块数据失败: {e}")
            return []
