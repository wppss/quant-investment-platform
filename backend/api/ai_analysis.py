"""
AI 分析 API - 自然语言股票分析、智能评分、选股（支持无DB/无OpenAI降级）
"""
import random
from typing import Optional, List
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_db
from core.security import get_current_user
from core.response import ApiResponse
from core.redis_client import cache_get, cache_set

router = APIRouter()


class AnalyzeRequest(BaseModel):
    query: str
    context_symbols: Optional[List[str]] = []


class ScreenRequest(BaseModel):
    market: str = "A_SHARE"
    min_pe: Optional[float] = None
    max_pe: Optional[float] = None
    min_roe: Optional[float] = None
    sector: Optional[str] = None
    min_score: float = 60.0
    limit: int = 20


def _mock_score(symbol: str) -> dict:
    """生成模拟评分（无 OpenAI 时使用）"""
    random.seed(hash(symbol))
    tech = random.randint(45, 90)
    fund = random.randint(40, 95)
    cap = random.randint(35, 85)
    sent = random.randint(30, 80)
    total = round(tech * 0.25 + fund * 0.35 + cap * 0.25 + sent * 0.15)
    if total >= 75:
        rating = "强烈推荐"
        rec = "各维度评分优秀，可积极配置"
    elif total >= 60:
        rating = "推荐"
        rec = "基本面良好，可适量建仓"
    elif total >= 45:
        rating = "中性"
        rec = "观望为主，等待更好入场时机"
    else:
        rating = "谨慎"
        rec = "风险偏高，建议回避"
    return {
        "symbol": symbol,
        "total_score": total,
        "rating": rating,
        "recommendation": rec,
        "detail": {
            "technical": tech,
            "fundamental": fund,
            "capital": cap,
            "sentiment": sent,
        },
    }


def _mock_analysis(query: str) -> str:
    """生成模拟分析（无 OpenAI 时使用）"""
    return (
        f"📊 **市场分析** (演示模式)\n\n"
        f"您的问题：{query}\n\n"
        f"⚠️ 当前 AI 分析功能处于演示模式（未配置 OpenAI API Key）。\n\n"
        f"**演示分析：**\n"
        f"• A股市场：当前大盘处于震荡调整阶段，建议关注科技、新能源等成长赛道。\n"
        f"• 美股市场：AI 相关板块持续强势，半导体存在短期获利回吐压力。\n"
        f"• 操作建议：保持适度仓位，分批建仓，控制回撤。\n\n"
        f"💡 配置 `OPENAI_API_KEY` 后可获得真实 AI 分析。"
    )


@router.post("/analyze", response_model=ApiResponse)
async def analyze(
    req: AnalyzeRequest,
    db: Optional[AsyncSession] = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """
    自然语言投资分析
    注意：此接口已切换为 CodeFlicker Agent 模式，不再调用任何外部 AI API。
    深度个股投资分析请使用「投资分析助手」页面（由 CodeFlicker Agent 直接执行五维分析）。
    """
    query = req.query.strip()

    # 提取用户可能提到的股票代码/名称关键词，给出引导提示
    stock_keywords = ['分析', '股', '买', '卖', '值得', '推荐', '评分', '投资']
    is_stock_query = any(kw in query for kw in stock_keywords)

    if is_stock_query:
        result = {
            "result": (
                f"💡 **智能引导**\n\n"
                f"您的问题「{query[:40]}{'...' if len(query) > 40 else ''}」需要进行深度投资分析。\n\n"
                f"**推荐使用「投资分析助手」页面：**\n"
                f"• 📡 基于 AKShare 真实市场数据（行情/K线/财务/新闻）\n"
                f"• 🤖 由 CodeFlicker AI Agent 执行五维深度分析\n"
                f"• 📊 研报分析 · 行业分析 · 竞对分析 · 财报分析 · 估值分析\n"
                f"• 📋 综合评级 + 目标价区间 + 建仓策略 + 止损止盈\n\n"
                f"👉 请点击左侧菜单「**投资分析助手**」，选择股票标的后点击「开始深度分析」。"
            ),
            "mode": "guided",
            "redirect": "/investment-analyst",
        }
    else:
        result = {"result": _mock_analysis(query), "mode": "demo"}

    return ApiResponse.ok(result)


@router.get("/score/{symbol}", response_model=ApiResponse)
async def get_stock_score(
    symbol: str,
    db: Optional[AsyncSession] = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """获取个股 AI 综合评分"""
    cache_key = f"ai:score:{symbol}"
    cached = await cache_get(cache_key)
    if cached:
        return ApiResponse.ok(cached)

    from core.config import settings
    score = None
    if settings.OPENAI_API_KEY:
        try:
            from ai.scorer import StockScorer
            scorer = StockScorer()
            score = await scorer.composite_score(symbol)
        except Exception as e:
            print(f"[AI Score] {symbol} 评分失败: {e}")

    if not score:
        score = _mock_score(symbol)
        score["mode"] = "demo"

    await cache_set(cache_key, score, expire=600)
    return ApiResponse.ok(score)


@router.post("/screen", response_model=ApiResponse)
async def screen_stocks(
    req: ScreenRequest,
    db: Optional[AsyncSession] = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """AI 智能选股"""
    # 演示数据
    demo_stocks = [
        {"symbol": "600519.SH", "name": "贵州茅台", "sector": "消费-白酒"},
        {"symbol": "000858.SZ", "name": "五粮液", "sector": "消费-白酒"},
        {"symbol": "601318.SH", "name": "中国平安", "sector": "金融-保险"},
        {"symbol": "AAPL", "name": "Apple Inc.", "sector": "Technology"},
        {"symbol": "NVDA", "name": "NVIDIA", "sector": "Technology"},
        {"symbol": "MSFT", "name": "Microsoft", "sector": "Technology"},
    ]
    results = []
    for stock in demo_stocks:
        score = _mock_score(stock["symbol"])
        if score["total_score"] >= req.min_score:
            results.append({**stock, **score})
    results.sort(key=lambda x: x["total_score"], reverse=True)
    return ApiResponse.ok(results[:req.limit])


@router.get("/report/daily", response_model=ApiResponse)
async def get_daily_report(
    market: str = "A_SHARE",
    current_user: dict = Depends(get_current_user),
):
    """获取 AI 每日市场报告"""
    from datetime import datetime
    today = datetime.utcnow().strftime("%Y-%m-%d")
    cache_key = f"ai:daily_report:{market}:{today}"

    cached = await cache_get(cache_key)
    if cached:
        return ApiResponse.ok(cached)

    from core.config import settings
    report = None
    if settings.OPENAI_API_KEY:
        try:
            from ai.agent import QuantAgent
            agent = QuantAgent()
            report = await agent.generate_daily_report(market)
        except Exception as e:
            print(f"[AI Report] 生成失败: {e}")

    if not report:
        market_name = "A股" if market == "A_SHARE" else "美股"
        report = {
            "result": (
                f"📈 **{today} {market_name}市场日报** (演示模式)\n\n"
                f"**大盘走势**\n"
                f"今日市场整体震荡，主要指数窄幅波动。资金情绪偏谨慎，成交量略低于近期均值。\n\n"
                f"**板块亮点**\n"
                f"• 人工智能概念股持续活跃，算力、大模型方向领涨\n"
                f"• 新能源车销量数据超预期，相关产业链回暖\n"
                f"• 消费板块跌幅较大，白酒获利回吐压力显现\n\n"
                f"**资金动向**\n"
                f"北向资金今日净流入约 45 亿元，主要加仓科技龙头。\n"
                f"两融余额小幅增加，市场杠杆情绪稳定。\n\n"
                f"**明日展望**\n"
                f"关注 PMI 数据发布，预计科技成长风格继续占优。\n"
                f"建议：保持 60%-70% 仓位，关注调整到位的优质成长股机会。\n\n"
                f"⚠️ 配置 `OPENAI_API_KEY` 可获取基于真实数据的 AI 分析报告。"
            ),
            "market": market,
            "date": today,
            "mode": "demo",
        }

    await cache_set(cache_key, report, expire=3600)
    return ApiResponse.ok(report)
