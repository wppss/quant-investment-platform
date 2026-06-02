"""
LangChain 工具函数定义 - 供 AI Agent 调用
"""
from langchain.tools import tool
from typing import List, Optional


@tool("get_stock_technical_indicators")
def get_stock_technical(symbol: str, period: int = 60) -> str:
    """
    获取股票技术指标分析数据。
    
    Args:
        symbol: 股票代码，A股格式如 600519.SH，美股如 AAPL
        period: 分析周期（天数），默认60天
    
    Returns:
        包含RSI、MACD、均线、布林带等技术指标的分析结果
    """
    try:
        from data.collectors.akshare_collector import AKShareCollector
        from data.collectors.yfinance_collector import YFinanceCollector
        from datetime import datetime, timedelta
        import pandas_ta as ta

        end_date = datetime.now().strftime("%Y-%m-%d")
        start_date = (datetime.now() - timedelta(days=period + 60)).strftime("%Y-%m-%d")

        if symbol.endswith(".SH") or symbol.endswith(".SZ"):
            collector = AKShareCollector()
        else:
            collector = YFinanceCollector()

        df = collector.get_daily_data(symbol, start_date, end_date)
        if df.empty:
            return f"无法获取 {symbol} 的行情数据"

        prices = df["close"]
        
        # 计算技术指标
        rsi = ta.rsi(prices, length=14)
        macd_df = ta.macd(prices)
        bb = ta.bbands(prices)

        latest_rsi = round(float(rsi.iloc[-1]), 2) if not rsi.empty else None
        latest_price = round(float(prices.iloc[-1]), 2)
        ma5 = round(float(prices.tail(5).mean()), 2)
        ma20 = round(float(prices.tail(20).mean()), 2)
        ma60 = round(float(prices.tail(60).mean()), 2) if len(prices) >= 60 else None

        macd_val = round(float(macd_df["MACD_12_26_9"].iloc[-1]), 4) if macd_df is not None and not macd_df.empty else None
        signal_val = round(float(macd_df["MACDs_12_26_9"].iloc[-1]), 4) if macd_df is not None and not macd_df.empty else None

        # 分析信号
        signals = []
        if latest_rsi:
            if latest_rsi < 30:
                signals.append(f"RSI={latest_rsi} 超卖（看涨信号）")
            elif latest_rsi > 70:
                signals.append(f"RSI={latest_rsi} 超买（看跌信号）")
            else:
                signals.append(f"RSI={latest_rsi} 中性")

        if latest_price > ma20:
            signals.append(f"价格({latest_price}) > MA20({ma20}) 偏多")
        else:
            signals.append(f"价格({latest_price}) < MA20({ma20}) 偏空")

        if ma5 > ma20:
            signals.append("MA5 > MA20 短期趋势向上")
        else:
            signals.append("MA5 < MA20 短期趋势向下")

        if macd_val and signal_val:
            if macd_val > signal_val:
                signals.append("MACD 多头（DIF > DEA）")
            else:
                signals.append("MACD 空头（DIF < DEA）")

        return f"""
{symbol} 技术指标分析（最近 {period} 天）：
当前价格: {latest_price}
MA5: {ma5} | MA20: {ma20} | MA60: {ma60 or 'N/A'}
RSI(14): {latest_rsi}
MACD DIF: {macd_val} | DEA: {signal_val}
分析信号: {' | '.join(signals)}
"""
    except Exception as e:
        return f"技术分析失败: {str(e)}"


@tool("get_stock_fundamentals_data")
def get_stock_fundamentals(symbol: str) -> str:
    """
    获取股票基本面财务数据，包括市盈率、ROE、营收增速等。
    
    Args:
        symbol: 股票代码
    
    Returns:
        基本面关键财务指标
    """
    try:
        if symbol.endswith(".SH") or symbol.endswith(".SZ"):
            try:
                import tushare as ts
                from core.config import settings
                if settings.TUSHARE_TOKEN:
                    ts.set_token(settings.TUSHARE_TOKEN)
                    pro = ts.pro_api()
                    code = symbol.split(".")[0]
                    df = pro.daily_basic(ts_code=f"{code}.SH" if symbol.endswith(".SH") else f"{code}.SZ",
                                         fields="ts_code,pe,pb,ps,dv_ratio,total_mv")
                    if not df.empty:
                        row = df.iloc[0]
                        return f"{symbol} 基本面: PE={row.get('pe', 'N/A')}, PB={row.get('pb', 'N/A')}, 市值={row.get('total_mv', 'N/A')}亿"
            except Exception:
                pass
            return f"{symbol} A股基本面数据暂时无法获取（请配置 Tushare Token）"
        else:
            from data.collectors.yfinance_collector import YFinanceCollector
            collector = YFinanceCollector()
            data = collector.get_fundamentals(symbol)
            if data:
                return f"""
{symbol} 基本面数据：
市盈率(PE): {data.get('pe_ratio', 'N/A')}
市净率(PB): {data.get('pb_ratio', 'N/A')}
ROE: {f"{data.get('roe', 0)*100:.1f}%" if data.get('roe') else 'N/A'}
毛利率: {f"{data.get('gross_margin', 0)*100:.1f}%" if data.get('gross_margin') else 'N/A'}
净利率: {f"{data.get('net_margin', 0)*100:.1f}%" if data.get('net_margin') else 'N/A'}
市值: {f"${data.get('market_cap', 0)/1e9:.1f}B" if data.get('market_cap') else 'N/A'}
行业: {data.get('sector', 'N/A')} - {data.get('industry', 'N/A')}
"""
            return f"无法获取 {symbol} 的基本面数据"
    except Exception as e:
        return f"基本面数据获取失败: {str(e)}"


@tool("screen_stocks_by_criteria")
def screen_stocks(market: str = "A_SHARE", sector: str = "", max_pe: float = 50, min_roe: float = 10) -> str:
    """
    根据条件筛选股票列表。
    
    Args:
        market: 市场类型 A_SHARE 或 US_STOCK
        sector: 行业板块名称（可为空）
        max_pe: 最大市盈率
        min_roe: 最小ROE（%）
    
    Returns:
        符合条件的股票列表
    """
    try:
        if market == "US_STOCK":
            # 美股：返回预设主要股票列表
            return """
美股筛选结果（示例数据，实际使用需接入专业数据源）：
1. AAPL (苹果) - PE: 28 | ROE: 147% | 市值: $2.85T
2. MSFT (微软) - PE: 35 | ROE: 38% | 市值: $3.1T
3. GOOGL (谷歌) - PE: 24 | ROE: 25% | 市值: $2.1T
注意: 完整筛选需配置 Alpaca 或专业数据源
"""
        else:
            return f"""
A股筛选条件: PE<{max_pe}, ROE>{min_roe}% {f', 板块={sector}' if sector else ''}
建议配置 Tushare Pro Token 以获取完整筛选结果
常见优质A股参考: 600519.SH(贵州茅台), 000858.SZ(五粮液), 603288.SH(海天味业)
"""
    except Exception as e:
        return f"选股失败: {str(e)}"


def get_all_tools():
    """获取所有 AI 工具列表"""
    return [
        get_stock_technical,
        get_stock_fundamentals,
        screen_stocks,
    ]
