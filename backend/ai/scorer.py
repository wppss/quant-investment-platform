"""
多维度 AI 综合评分器
"""
import asyncio
from typing import Optional
from datetime import datetime, timedelta


class StockScorer:
    """
    多维度综合评分引擎
    - 技术面 25%
    - 基本面 35%
    - 资金面 25%
    - 舆情面 15%
    """

    WEIGHTS = {
        "technical": 0.25,
        "fundamental": 0.35,
        "capital": 0.25,
        "sentiment": 0.15,
    }

    async def composite_score(self, symbol: str) -> dict:
        """并行计算四个维度评分，输出综合结果"""
        tech_task = asyncio.create_task(self._score_technical(symbol))
        fund_task = asyncio.create_task(self._score_fundamental(symbol))
        cap_task = asyncio.create_task(self._score_capital(symbol))
        sent_task = asyncio.create_task(self._score_sentiment(symbol))

        tech, fund, cap, sent = await asyncio.gather(
            tech_task, fund_task, cap_task, sent_task,
            return_exceptions=True,
        )

        # 处理异常
        tech = tech if isinstance(tech, (int, float)) else 50
        fund = fund if isinstance(fund, (int, float)) else 50
        cap = cap if isinstance(cap, (int, float)) else 50
        sent = sent if isinstance(sent, (int, float)) else 50

        total = (
            tech * self.WEIGHTS["technical"]
            + fund * self.WEIGHTS["fundamental"]
            + cap * self.WEIGHTS["capital"]
            + sent * self.WEIGHTS["sentiment"]
        )
        total = round(total, 1)

        return {
            "symbol": symbol,
            "total_score": total,
            "rating": self._get_rating(total),
            "recommendation": self._get_recommendation(total),
            "detail": {
                "technical": round(tech, 1),
                "fundamental": round(fund, 1),
                "capital": round(cap, 1),
                "sentiment": round(sent, 1),
            },
            "updated_at": datetime.utcnow().isoformat(),
        }

    async def _score_technical(self, symbol: str) -> float:
        """技术面评分（0-100）"""
        try:
            from datetime import datetime, timedelta
            from data.collectors.akshare_collector import AKShareCollector
            from data.collectors.yfinance_collector import YFinanceCollector
            import pandas_ta as ta
            import pandas as pd

            end_date = datetime.now().strftime("%Y-%m-%d")
            start_date = (datetime.now() - timedelta(days=120)).strftime("%Y-%m-%d")

            if symbol.endswith(".SH") or symbol.endswith(".SZ"):
                collector = AKShareCollector()
            else:
                collector = YFinanceCollector()

            df = await asyncio.get_event_loop().run_in_executor(
                None, lambda: collector.get_daily_data(symbol, start_date, end_date)
            )

            if df.empty or len(df) < 20:
                return 50.0

            prices = df["close"].astype(float)
            score = 50.0

            # RSI 评分
            rsi = ta.rsi(prices, length=14)
            if rsi is not None and not rsi.empty:
                latest_rsi = float(rsi.iloc[-1])
                if 40 <= latest_rsi <= 60:
                    score += 8    # 中性区间
                elif latest_rsi < 30:
                    score += 15   # 超卖看涨
                elif latest_rsi > 70:
                    score -= 10   # 超买看跌

            # 均线评分
            ma5 = float(prices.tail(5).mean())
            ma20 = float(prices.tail(20).mean())
            current = float(prices.iloc[-1])

            if current > ma20:
                score += 10
            else:
                score -= 8

            if ma5 > ma20:
                score += 8  # 均线多头排列
            else:
                score -= 5

            if len(prices) >= 60:
                ma60 = float(prices.tail(60).mean())
                if current > ma60:
                    score += 12
                else:
                    score -= 10

            # MACD 评分
            macd_df = ta.macd(prices)
            if macd_df is not None and not macd_df.empty:
                dif = float(macd_df["MACD_12_26_9"].iloc[-1])
                dea = float(macd_df["MACDs_12_26_9"].iloc[-1])
                prev_dif = float(macd_df["MACD_12_26_9"].iloc[-2])
                prev_dea = float(macd_df["MACDs_12_26_9"].iloc[-2])

                if dif > dea:
                    score += 10  # 多头
                if dif > dea and prev_dif <= prev_dea:
                    score += 5   # 金叉加分

            return min(max(score, 0), 100)
        except Exception as e:
            return 50.0

    async def _score_fundamental(self, symbol: str) -> float:
        """基本面评分（0-100）"""
        try:
            score = 50.0

            if not (symbol.endswith(".SH") or symbol.endswith(".SZ")):
                # 美股：用 yfinance
                from data.collectors.yfinance_collector import YFinanceCollector
                collector = YFinanceCollector()
                data = await asyncio.get_event_loop().run_in_executor(
                    None, lambda: collector.get_fundamentals(symbol)
                )

                pe = data.get("pe_ratio")
                roe = data.get("roe")
                net_margin = data.get("net_margin")
                gross_margin = data.get("gross_margin")

                # PE 评分
                if pe:
                    if 10 <= pe <= 20:
                        score += 20  # 合理估值
                    elif 20 < pe <= 35:
                        score += 10
                    elif pe > 50:
                        score -= 15

                # ROE 评分
                if roe:
                    if roe > 0.25:
                        score += 25
                    elif roe > 0.15:
                        score += 15
                    elif roe > 0.08:
                        score += 8

                # 净利率
                if net_margin:
                    if net_margin > 0.20:
                        score += 15
                    elif net_margin > 0.10:
                        score += 8

            return min(max(score, 0), 100)
        except Exception:
            return 50.0

    async def _score_capital(self, symbol: str) -> float:
        """资金面评分（简化版，50分）"""
        # TODO: 接入真实资金流数据
        return 55.0

    async def _score_sentiment(self, symbol: str) -> float:
        """舆情面评分（简化版，50分）"""
        # TODO: 接入新闻情感分析
        return 55.0

    def _get_rating(self, score: float) -> str:
        if score >= 80:
            return "强烈推荐"
        if score >= 65:
            return "推荐"
        if score >= 50:
            return "中性"
        if score >= 35:
            return "谨慎"
        return "不推荐"

    def _get_recommendation(self, score: float) -> str:
        if score >= 80:
            return "可积极布局，建议仓位 60-80%"
        if score >= 65:
            return "可分批建仓，建议仓位 30-50%"
        if score >= 50:
            return "观望为主，少量参与"
        if score >= 35:
            return "谨慎持有，注意风险控制"
        return "建议回避，等待更好时机"
