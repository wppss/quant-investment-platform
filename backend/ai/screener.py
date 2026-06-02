"""
AI 选股服务
"""
from typing import Optional, List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text


class AIScreener:
    """AI 智能选股器：先条件筛选，再 AI 评分排序"""

    async def screen(
        self,
        market: str = "A_SHARE",
        min_pe: Optional[float] = None,
        max_pe: Optional[float] = None,
        min_roe: Optional[float] = None,
        sector: Optional[str] = None,
        min_score: float = 60.0,
        limit: int = 20,
        db: AsyncSession = None,
    ) -> List[dict]:
        """执行智能选股"""
        # 第一步：从数据库条件筛选
        candidates = await self._filter_by_criteria(
            market=market,
            min_pe=min_pe,
            max_pe=max_pe,
            min_roe=min_roe,
            sector=sector,
            db=db,
        )

        if not candidates:
            return []

        # 第二步：并行计算 AI 评分（取前50个候选）
        from ai.scorer import StockScorer
        import asyncio

        scorer = StockScorer()
        symbols = [c["symbol"] for c in candidates[:50]]

        score_tasks = [scorer.composite_score(s) for s in symbols]
        scores = await asyncio.gather(*score_tasks, return_exceptions=True)

        # 组合结果
        scored_results = []
        for i, score in enumerate(scores):
            if isinstance(score, dict):
                result = {**candidates[i], **score}
                if score["total_score"] >= min_score:
                    scored_results.append(result)

        # 按总分降序排序
        scored_results.sort(key=lambda x: x["total_score"], reverse=True)
        return scored_results[:limit]

    async def _filter_by_criteria(
        self,
        market: str,
        min_pe: Optional[float],
        max_pe: Optional[float],
        min_roe: Optional[float],
        sector: Optional[str],
        db: AsyncSession,
    ) -> List[dict]:
        """从数据库基础筛选"""
        if db is None:
            # 返回默认候选股票
            if market == "A_SHARE":
                return [
                    {"symbol": "600519.SH", "name": "贵州茅台", "sector": "消费"},
                    {"symbol": "000858.SZ", "name": "五粮液", "sector": "消费"},
                    {"symbol": "603288.SH", "name": "海天味业", "sector": "消费"},
                ]
            else:
                return [
                    {"symbol": "AAPL", "name": "Apple Inc.", "sector": "Technology"},
                    {"symbol": "MSFT", "name": "Microsoft", "sector": "Technology"},
                    {"symbol": "GOOGL", "name": "Alphabet", "sector": "Technology"},
                ]

        conditions = ["s.market = :market", "s.is_active = true"]
        params = {"market": market}

        if sector:
            conditions.append("s.sector ILIKE :sector")
            params["sector"] = f"%{sector}%"

        # 基本面筛选（如果有基本面数据）
        join_clause = ""
        if min_pe or max_pe or min_roe:
            join_clause = "LEFT JOIN fundamentals f ON f.symbol = s.symbol AND f.report_period = (SELECT MAX(report_period) FROM fundamentals WHERE symbol = s.symbol)"
            if max_pe:
                conditions.append("(f.pe_ratio IS NULL OR f.pe_ratio <= :max_pe)")
                params["max_pe"] = max_pe
            if min_pe:
                conditions.append("(f.pe_ratio IS NULL OR f.pe_ratio >= :min_pe)")
                params["min_pe"] = min_pe
            if min_roe:
                conditions.append("(f.roe IS NULL OR f.roe >= :min_roe)")
                params["min_roe"] = min_roe / 100  # 转换为小数

        where = " AND ".join(conditions)
        result = await db.execute(
            text(f"""
                SELECT s.symbol, s.name, s.sector, s.industry
                FROM stocks s {join_clause}
                WHERE {where}
                ORDER BY s.symbol
                LIMIT 100
            """),
            params,
        )
        return [dict(r._mapping) for r in result.fetchall()]
