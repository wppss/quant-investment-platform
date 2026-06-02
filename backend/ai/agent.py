"""
AI 分析 Agent - 使用 Anthropic Claude 通过快手内部代理
代理格式: Anthropic API /v1/messages
"""
import asyncio
from typing import List, Optional

from core.config import settings


SYSTEM_PROMPT = """你是 QuantVision 的专业 AI 投资分析师，拥有丰富的 A股、港股和美股量化投资经验。

你的核心能力：
1. **个股深度分析**：整合技术面、基本面、资金面、舆情四维度分析
2. **智能选股**：根据用户条件筛选并推荐投资标的
3. **市场解读**：对大盘走势、板块轮动进行专业解读
4. **策略建议**：基于用户风险偏好提供投资策略建议

分析原则：
- 数据驱动，给出量化依据（具体数值而非模糊描述）
- 客观中立，同时指出投资机会和风险
- 语言专业但易懂，适合有一定投资基础的用户
- 对A股使用人民币，对美股使用美元

输出格式：使用 Markdown 结构化输出，包含评分、分析要点和具体建议。

⚠️ 免责声明：所有分析仅供参考，不构成投资建议。投资有风险，请谨慎决策。"""


def _get_anthropic_client():
    """获取 Anthropic 客户端（使用快手内部代理）"""
    import anthropic
    # 快手代理：base_url 指向代理网关，api_key 使用代理 key
    proxy_base = settings.OPENAI_BASE_URL.rstrip('/')
    return anthropic.AsyncAnthropic(
        api_key=settings.OPENAI_API_KEY,
        base_url=proxy_base,
    )


class QuantAgent:
    """量化投资 AI Agent（基于 Claude via 快手代理）"""

    def __init__(self):
        if not settings.OPENAI_API_KEY:
            raise ValueError("未配置 OPENAI_API_KEY，请在 .env 文件中设置")
        self.model = settings.OPENAI_MODEL  # claude-opus-4-6
        self._client = None

    def _get_client(self):
        if self._client is None:
            self._client = _get_anthropic_client()
        return self._client

    async def analyze(self, query: str, context_symbols: List[str] = None) -> dict:
        """执行自然语言投资分析"""
        full_query = query
        if context_symbols:
            full_query += f"\n（相关股票代码: {', '.join(context_symbols)}）"

        try:
            client = self._get_client()
            message = await client.messages.create(
                model=self.model,
                max_tokens=3000,
                system=SYSTEM_PROMPT,
                messages=[
                    {"role": "user", "content": full_query}
                ],
            )
            result_text = message.content[0].text if message.content else "分析完成"
            return {
                "query": query,
                "result": result_text,
                "status": "success",
                "model": self.model,
            }
        except Exception as e:
            return {
                "query": query,
                "result": f"AI 分析失败：{str(e)}",
                "status": "error",
            }

    async def generate_daily_report(self, market: str = "A_SHARE") -> dict:
        """生成每日市场报告"""
        from datetime import datetime
        today = datetime.now().strftime("%Y年%m月%d日")
        market_name = "A股（沪深市场）" if market == "A_SHARE" else "美股（纽交所/纳斯达克）"

        query = f"""请生成 {today} {market_name} 市场分析日报，包含：

1. **大盘走势概述** - 主要指数今日表现
2. **热点板块分析** - 今日领涨/领跌板块及原因
3. **资金动向** - 北向资金（A股）/ 机构动向
4. **值得关注的投资机会** - 3-5只股票，每只给出简要理由
5. **明日操作建议** - 仓位策略和需关注的风险

请以专业、简洁的风格撰写，适合中高级投资者阅读。"""

        result = await self.analyze(query)
        result["market"] = market
        return result

    async def score_stock(self, symbol: str) -> dict:
        """AI 评分个股（辅助方法，综合分析）"""
        query = f"""请对股票 {symbol} 进行多维度评分分析：

1. **技术面评分（0-100分）**：分析趋势、均线、量价、技术指标
2. **基本面评分（0-100分）**：分析估值（PE/PB）、盈利能力（ROE/净利率）、成长性
3. **资金面评分（0-100分）**：分析北向资金/机构持仓动向、融资余额变化
4. **舆情评分（0-100分）**：分析近期新闻、公告、市场情绪

最后给出：
- 综合评分（加权平均：技术25%+基本面35%+资金25%+舆情15%）
- 投资评级（强烈推荐/推荐/中性/谨慎/不推荐）
- 核心投资逻辑（1-2句话）
- 主要风险提示

请用 JSON 格式输出评分结果。"""

        return await self.analyze(query, [symbol])
