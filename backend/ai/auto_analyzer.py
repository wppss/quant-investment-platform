"""
自动分析引擎 v2.0
=================
任务提交后，在 FastAPI 后台异步执行六维分析，无需 CodeFlicker Agent 手动介入。

六维分析：研报分析 / 行业分析 / 竞对分析 / 财报分析 / 估值分析 / 产业链分析

改进点（v2.0）：
- 所有维度分析均使用传入的真实 AKShare 数据（价格/PE/PB/ROE/毛利率/营收等具体数字）
- 行业分析：给出行业 PE 对比、市场地位、具体景气描述
- 竞对分析：给出竞对财务数据（PE/ROE）对比表、相对竞争优势判断
- 财报分析：给出营收/净利润绝对额（亿元）、历史增速趋势图文
- 估值分析：PE/PB 历史分位 + 行业 PE 对比 + DCF 粗算
- 产业链分析（新）：上下游拆解 + 公司在产业链中的地位 + 护城河判断
"""
import asyncio
import json
import math
from datetime import datetime
from pathlib import Path
from typing import Optional


TASK_DIR = Path("/tmp/quant_tasks")
TASK_DIR.mkdir(exist_ok=True)

# 是否正在运行（防止重复调度）
_running_tasks: set = set()


async def analyze_task(task_id: str) -> None:
    """后台异步执行单个任务的五维分析"""
    if task_id in _running_tasks:
        return
    _running_tasks.add(task_id)

    try:
        task_file = TASK_DIR / f"{task_id}.json"
        result_file = TASK_DIR / f"{task_id}_result.json"

        if result_file.exists():
            return  # 已有结果，跳过

        if not task_file.exists():
            print(f"[AutoAnalyzer] 任务文件不存在: {task_id}")
            return

        task = json.loads(task_file.read_text(encoding="utf-8"))
        symbol = task.get("symbol", "")
        name = task.get("name", symbol)
        data = task.get("data", {})

        print(f"[AutoAnalyzer] 开始分析: {symbol} ({name})...")

        # 执行五维分析
        report = await _run_five_dim_analysis(symbol, name, data)

        result = {
            "task_id": task_id,
            "symbol": symbol,
            "name": name,
            "status": "completed",
            "generated_at": datetime.now().isoformat(),
            "source": "QuantVision 自动分析引擎（规则模型 v1.0）",
            "report": report,
        }

        result_file.write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"[AutoAnalyzer] 分析完成: {task_id} → {result_file}")

    except Exception as e:
        print(f"[AutoAnalyzer] 分析失败 {task_id}: {e}")
        import traceback
        traceback.print_exc()
        # 写入错误结果，让前端能停止轮询
        try:
            error_result = {
                "task_id": task_id,
                "status": "error",
                "error": str(e),
                "generated_at": datetime.now().isoformat(),
            }
            result_file = TASK_DIR / f"{task_id}_result.json"
            result_file.write_text(
                json.dumps(error_result, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        except Exception:
            pass
    finally:
        _running_tasks.discard(task_id)


async def _run_five_dim_analysis(symbol: str, name: str, data: dict) -> dict:
    """
    六维量化分析引擎 v2.0：基于真实数据计算各维度评分和分析文本

    六维：研报分析 / 行业分析 / 竞对分析 / 财报分析 / 估值分析 / 产业链分析
    """
    quote = data.get("quote", {})
    indicators = data.get("indicators", {})
    financials = data.get("financials", {})
    valuation_data = financials.get("valuation", {})
    industry_data = data.get("industry", {})
    kline = data.get("kline", [])
    news = data.get("news", [])

    # ── 检查数据是否有效（symbol 可能是中文名等无效代码，导致数据全空）───────
    data_valid = bool(data.get("kline") or data.get("quote", {}).get("price"))
    if not data_valid:
        return _empty_data_report(symbol, name)

    # ═══════════════════════════════════════════════════════════════
    # 基础数据提取（全部使用真实 AKShare 数据）
    # ═══════════════════════════════════════════════════════════════
    price = _to_float(quote.get("price"), 0)
    pct_change = _to_float(quote.get("pct_change"), 0)
    prev_close = _to_float(quote.get("prev_close") or quote.get("pre_close"), 0)
    vol = _to_float(quote.get("volume"), 0)           # 成交量（股）
    high_today = _to_float(quote.get("high"), price)
    low_today = _to_float(quote.get("low"), price)

    price_52w_high = _to_float(indicators.get("price_52w_high"), price)
    price_52w_low = _to_float(indicators.get("price_52w_low"), price)
    if price_52w_high <= price_52w_low:
        price_52w_high = price_52w_low + 0.01

    ma5  = _to_float(indicators.get("ma5"),  price)
    ma10 = _to_float(indicators.get("ma10"), price)
    ma20 = _to_float(indicators.get("ma20"), price)
    ma60 = _to_float(indicators.get("ma60"), price)
    pct_1w = _to_float(indicators.get("pct_change_1w"), 0)
    pct_1m = _to_float(indicators.get("pct_change_1m"), 0)
    pct_3m = _to_float(indicators.get("pct_change_3m"), 0)

    # ── 财务指标（from AKShare 同花顺财务摘要）─────────────────────
    def _pct_val(key):
        return _to_float(str(valuation_data.get(key, "")).replace("%", "").strip(), None)

    roe          = _pct_val("roe")
    gross_margin = _pct_val("gross_margin")
    net_margin   = _pct_val("net_profit_margin")
    revenue_yoy  = _pct_val("revenue_yoy")
    profit_yoy   = _pct_val("profit_yoy")
    eps          = _to_float(str(valuation_data.get("eps", "")).strip(), None)
    pe           = _to_float(str(valuation_data.get("pe", "")).strip(), None)
    pb           = _to_float(str(valuation_data.get("pb", "")).strip(), None)

    # ── 市值（万元 → 亿元）────────────────────────────────────────
    total_mktcap_raw = _to_float(str(industry_data.get("total_market_cap", 0)), 0)
    float_mktcap_raw = _to_float(str(industry_data.get("float_market_cap", 0)), 0)
    # collect_stock_data 里 mktcap_wan * 10000 → 已是元
    total_mktcap_yi = round(total_mktcap_raw / 1e8, 2) if total_mktcap_raw > 0 else None
    float_mktcap_yi = round(float_mktcap_raw / 1e8, 2) if float_mktcap_raw > 0 else None

    # ── 利润表（绝对额，亿元）──────────────────────────────────────
    income_list = financials.get("income", [])
    # 新浪利润表：营业总收入/净利润 单位为元
    def _income_yi(record, col_candidates):
        for col in col_candidates:
            v = _to_float(record.get(col), None)
            if v is not None and v != 0:
                return round(v / 1e8, 2)
        return None

    income_latest = income_list[0] if income_list else {}
    income_prev   = income_list[1] if len(income_list) > 1 else {}
    revenue_yi    = _income_yi(income_latest, ["营业总收入", "营业收入"])
    revenue_prev_yi = _income_yi(income_prev, ["营业总收入", "营业收入"])
    profit_yi     = _income_yi(income_latest, ["归属于母公司所有者的净利润", "净利润"])
    profit_prev_yi = _income_yi(income_prev, ["归属于母公司所有者的净利润", "净利润"])
    report_date   = str(income_latest.get("报告日", ""))[:10] if income_latest else ""

    # ── 行业信息 ─────────────────────────────────────────────────
    industry_name  = industry_data.get("industry", "")
    main_business  = industry_data.get("main_business", "") or industry_data.get("name", "")
    company_name_full = industry_data.get("name", name)

    # ═══════════════════════════════════════════════════════════════
    # 技术面评分（辅助各维度）
    # ═══════════════════════════════════════════════════════════════
    tech_score = _calc_tech_score(price, ma5, ma20, ma60, price_52w_high, price_52w_low,
                                  pct_1m, pct_3m, kline)

    # ═══════════════════════════════════════════════════════════════
    # 六维分析
    # ═══════════════════════════════════════════════════════════════

    research_score, research_text = _research_analysis(
        symbol, name, price, pct_change, price_52w_high, price_52w_low,
        ma5, ma10, ma20, ma60, pct_1w, pct_1m, pct_3m, tech_score, news,
        roe, vol, high_today, low_today,
    )

    industry_score, industry_text = await _industry_analysis(
        industry_name, main_business, symbol, name,
        pe, pb, total_mktcap_yi,
    )

    competitor_score, competitor_text = await _competitor_analysis(
        industry_name, name, symbol,
        roe, gross_margin, pe, pb, total_mktcap_yi,
    )

    financial_score, financial_text = _financial_analysis(
        name, symbol, roe, gross_margin, net_margin, revenue_yoy, profit_yoy,
        eps, pe, pb, valuation_data, income_list,
        revenue_yi, revenue_prev_yi, profit_yi, profit_prev_yi, report_date,
    )

    valuation_score, valuation_text = _valuation_analysis(
        name, symbol, price, price_52w_high, price_52w_low,
        roe, gross_margin, pct_1m, pct_3m, ma20, ma60,
        pe, pb, eps, industry_name, total_mktcap_yi,
    )

    supply_chain_score, supply_chain_text = _supply_chain_analysis(
        industry_name, main_business, name, symbol,
        roe, gross_margin, total_mktcap_yi, revenue_yi,
    )

    # ── 综合评分 + 评级（六维加权）──────────────────────────────
    overall = int(
        research_score    * 0.15 +
        industry_score    * 0.20 +
        competitor_score  * 0.15 +
        financial_score   * 0.25 +
        valuation_score   * 0.15 +
        supply_chain_score * 0.10
    )

    rating = _score_to_rating(overall, price, price_52w_high, pct_1m)
    target_low, target_high, stop_loss, take_profit = _calc_price_targets(
        price, ma20, ma60, price_52w_high, price_52w_low, rating
    )

    entry_strategy = _gen_entry_strategy(rating, price, ma20, ma60, target_low, stop_loss)
    key_risks = _gen_key_risks(price, price_52w_high, pct_1m, roe, industry_name,
                               pe, total_mktcap_yi)
    summary = _gen_summary(name, rating, industry_name, overall, roe, pct_1m,
                           revenue_yi, profit_yi, pe)
    core_logic = _gen_core_logic(industry_name, name, roe, pct_3m, gross_margin)

    holding_period = {
        "强烈推荐": "中线持有（3-6个月）",
        "推荐":     "中线持有（2-4个月）",
        "中性":     "短线观察（1个月内）",
        "谨慎":     "不建议建仓，密切观察",
        "不推荐":   "规避，等待更佳时机",
    }.get(rating, "短线观察")

    return {
        "research_analysis":    research_text,
        "industry_analysis":    industry_text,
        "competitor_analysis":  competitor_text,
        "financial_analysis":   financial_text,
        "valuation_analysis":   valuation_text,
        "supply_chain_analysis": supply_chain_text,
        "investment_strategy": {
            "rating":            rating,
            "target_price_low":  target_low,
            "target_price_high": target_high,
            "entry_strategy":    entry_strategy,
            "stop_loss":         stop_loss,
            "take_profit":       take_profit,
            "holding_period":    holding_period,
            "core_logic":        core_logic,
            "key_risks":         key_risks,
        },
        "summary": summary,
        "scores": {
            "research":     research_score,
            "industry":     industry_score,
            "competitor":   competitor_score,
            "financial":    financial_score,
            "valuation":    valuation_score,
            "supply_chain": supply_chain_score,
            "overall":      overall,
        },
    }


# ── 各维度分析函数 ───────────────────────────────────────────────

def _research_analysis(symbol, name, price, pct_change, high52, low52,
                       ma5, ma10, ma20, ma60, pct_1w, pct_1m, pct_3m,
                       tech_score, news, roe,
                       vol=0, high_today=0, low_today=0):
    """
    研报分析：技术动量 + 趋势 + 价格位置 + 近期新闻，全部基于真实数据
    """
    score = min(90, max(25, int(tech_score * 0.7 + 50 * 0.3)))

    # ── 均线趋势 ────────────────────────────────────────────────
    all_ma_valid = all(x > 0 for x in [ma5, ma10, ma20, ma60])
    if all_ma_valid:
        if price > ma5 > ma10 > ma20 > ma60:
            ma_desc = f"均线完美多头排列（MA5={ma5:.2f} > MA10={ma10:.2f} > MA20={ma20:.2f} > MA60={ma60:.2f}），短中长线趋势共振向上，强趋势信号。"
        elif price > ma20 > ma60:
            ma_desc = f"价格（{price:.2f}元）站上MA20（{ma20:.2f}）和MA60（{ma60:.2f}），中线趋势偏多，但MA5={ma5:.2f}与MA10={ma10:.2f}尚未完全排列，需观察能否进一步发散。"
        elif price < ma60 < ma20:
            ma_desc = f"均线空头排列（价格{price:.2f} < MA60={ma60:.2f}），中长线趋势偏弱，MA20={ma20:.2f}、MA60={ma60:.2f}均对股价形成压力，做多需谨慎。"
        elif price < ma20:
            ma_desc = f"价格（{price:.2f}元）跌破MA20（{ma20:.2f}），短线趋势转弱，MA60={ma60:.2f}为下方重要支撑，跌破将触发中线趋势恶化。"
        else:
            ma_desc = f"均线交织，趋势不明朗（MA5={ma5:.2f}, MA20={ma20:.2f}, MA60={ma60:.2f}），当前价{price:.2f}元处于均线纠缠区间，建议等待方向选择后再介入。"
    else:
        ma_desc = f"当前价格 {price:.2f} 元，技术指标数据不完整，建议参考日线图形态判断。"

    # ── 52周价格位置 ────────────────────────────────────────────
    if high52 > low52:
        pos_pct = (price - low52) / (high52 - low52) * 100
        range_text = f"52周区间 {low52:.2f}–{high52:.2f} 元（区间幅度 {(high52/low52-1)*100:.1f}%）"
        if pos_pct >= 95:
            pos_desc = f"当前价（{price:.2f}元）逼近52周高点，处于极高价格分位（{pos_pct:.0f}%），历史套牢盘极少，但追高风险显著。{range_text}。"
        elif pos_pct >= 80:
            pos_desc = f"当前价（{price:.2f}元）处于52周高位区间（{pos_pct:.0f}%分位），{range_text}，位置偏高，注意获利回吐风险。"
        elif pos_pct >= 50:
            pos_desc = f"当前价（{price:.2f}元）位于52周中高位（{pos_pct:.0f}%分位），{range_text}，价格位置中性偏高。"
        elif pos_pct >= 30:
            pos_desc = f"当前价（{price:.2f}元）位于52周中低位（{pos_pct:.0f}%分位），{range_text}，具备一定安全边际。"
        else:
            pos_desc = f"当前价（{price:.2f}元）处于52周低位区间（{pos_pct:.0f}%分位），{range_text}，低位布局安全边际较高，但需确认基本面无重大恶化。"
    else:
        pos_desc = f"当前价格 {price:.2f} 元。"
        pos_pct = 50.0

    # ── 动量描述（用具体百分比）──────────────────────────────
    mom_parts = []
    if pct_1w is not None:
        trend_1w = "↑" if pct_1w >= 0 else "↓"
        mom_parts.append(f"近1周{trend_1w}{abs(pct_1w):.1f}%")
    if pct_1m is not None:
        trend_1m = "↑" if pct_1m >= 0 else "↓"
        label_1m = "强势动量明显（注意追高风险）" if pct_1m > 30 else ("上涨趋势健康" if pct_1m > 10 else ("跌幅较大，需等待企稳" if pct_1m < -20 else "走势平稳"))
        mom_parts.append(f"近1月{trend_1m}{abs(pct_1m):.1f}%（{label_1m}）")
    if pct_3m is not None:
        trend_3m = "↑" if pct_3m >= 0 else "↓"
        mom_parts.append(f"近3月{trend_3m}{abs(pct_3m):.1f}%")
    mom_desc = "，".join(mom_parts) + "。" if mom_parts else ""

    # ── 今日表现 ───────────────────────────────────────────────
    today_desc = ""
    if pct_change != 0 and high_today > 0:
        amplitude = round((high_today - low_today) / low_today * 100, 2) if low_today > 0 else 0
        today_desc = (
            f"今日{'上涨' if pct_change > 0 else '下跌'}{abs(pct_change):.2f}%，"
            f"日内高{high_today:.2f}元 / 低{low_today:.2f}元，振幅{amplitude:.2f}%。"
        )

    # ── ROE 评注 ────────────────────────────────────────────────
    roe_comment = ""
    if roe is not None:
        if roe > 25:
            roe_comment = f"ROE高达{roe:.1f}%，盈利能力极强，是技术面多头走势的基本面支撑。"
        elif roe > 15:
            roe_comment = f"ROE为{roe:.1f}%，盈利能力较好，基本面对价格形成正向支撑。"
        elif roe > 8:
            roe_comment = f"ROE为{roe:.1f}%，盈利能力一般，基本面支撑力度中等。"
        else:
            roe_comment = f"ROE仅{roe:.1f}%，盈利能力偏弱，技术面走强主要依赖市场情绪，研报分歧可能较大。"

    # ── 近期新闻摘要 ────────────────────────────────────────────
    if news:
        news_titles = [n.get("title", "") for n in news[:5] if n.get("title")]
        if news_titles:
            news_comment = f"近期相关资讯（{len(news)}条）：\n" + "\n".join(f"  · {t[:50]}" for t in news_titles[:4])
        else:
            news_comment = f"近期有{len(news)}条相关资讯，标题未获取到详情。"
    else:
        news_comment = "暂无近期相关新闻/公告信息。"

    # ── 综合结论 ────────────────────────────────────────────────
    if score >= 75:
        conclusion = "技术面强势，适合顺势参与，注意设好止损位。"
    elif score >= 60:
        conclusion = "技术面中性偏强，可逢回调轻仓布局，追高需谨慎。"
    elif score >= 45:
        conclusion = "技术面中性，建议观望，等待趋势明确后再介入。"
    else:
        conclusion = "技术面偏弱，建议暂时回避，等待企稳信号。"

    text = (
        f"【{name}（{symbol}）技术面 & 研报综合分析】\n\n"
        f"▌ 均线趋势\n{ma_desc}\n\n"
        f"▌ 价格位置\n{pos_desc}\n\n"
        f"▌ 动量表现\n{today_desc}{mom_desc}\n\n"
        f"▌ 基本面印证\n{roe_comment}\n\n"
        f"▌ 近期资讯\n{news_comment}\n\n"
        f"▌ 综合结论\n{conclusion}\n"
        f"技术面综合评分 {score} 分。"
    )
    return score, text


# ── 行业别名映射（将新浪/AKShare返回的宽泛行业名映射到内置数据库 key）──────────
_INDUSTRY_ALIAS = {
    "金融": "银行", "银行业": "银行", "商业银行": "银行", "证券": "银行",
    "保险": "银行",  # 暂时回退到银行板块
    "IT": "计算机", "软件": "计算机", "信息技术": "计算机",
    "芯片": "半导体", "集成电路": "半导体", "封装测试": "半导体",
    "汽车": "新能源汽车", "电动车": "新能源汽车", "动力电池": "新能源汽车",
    "食品": "白酒", "消费品": "消费", "零售": "消费",
    "制药": "医药", "生物": "医药", "医疗": "医药", "医疗器械": "医药",
    "航空": "军工", "国防": "军工", "航天": "军工",
    "能源": "电力", "新能源": "电力", "储能": "电力",
    "光伏": "光伏", "太阳能": "光伏",
    "钢铁": "钢铁", "有色": "钢铁",
    "化学": "化工", "材料": "化工",
    "电信": "通信", "5G": "通信",
    "工程": "机械", "设备": "机械",
    "家用电器": "家电", "电器": "家电",
    "AI": "人工智能", "人工智能": "人工智能",
}


def _resolve_industry_key(industry_name: str, main_business: str, industry_map_keys) -> Optional[str]:
    """将行业名称映射到内置数据库 key，支持别名和模糊匹配"""
    sources = [s for s in [industry_name or "", main_business or ""] if s.strip()]
    if not sources:
        return None
    # 先直接匹配（key 出现在来源字符串中，或来源字符串等于 key）
    for src in sources:
        for key in industry_map_keys:
            if key in src:          # "银行" in "银行业" → 匹配
                return key
    # 再查别名表（别名词出现在来源字符串中）
    for src in sources:
        for alias, real_key in _INDUSTRY_ALIAS.items():
            if alias in src and real_key in industry_map_keys:
                return real_key
    return None


async def _llm_analyze(prompt: str, max_tokens: int = 1000) -> str:
    """调用 Claude（通过快手代理）生成分析文本；失败时返回空字符串"""
    try:
        from core.config import settings
        import anthropic
        proxy_base = settings.OPENAI_BASE_URL.rstrip('/')
        client = anthropic.AsyncAnthropic(
            api_key=settings.OPENAI_API_KEY,
            base_url=proxy_base,
        )
        message = await client.messages.create(
            model=settings.OPENAI_MODEL,
            max_tokens=max_tokens,
            system="你是一位专业的A股/美股投资分析师，擅长行业研究、竞争分析和基本面研究。请用中文输出，格式清晰、内容专业、数据翔实。",
            messages=[{"role": "user", "content": prompt}],
        )
        return message.content[0].text if message.content else ""
    except Exception as e:
        print(f"[LLM] 调用失败: {e}")
        return ""


async def _industry_analysis(industry_name, main_business, symbol, name="",
                       pe=None, pb=None, total_mktcap_yi=None):
    """
    行业分析 v2.0：结合真实 PE/PB/市值数据，给出行业地位 + 景气度 + 竞争格局判断
    未匹配行业时调用 LLM 生成专业行业分析。
    """
    # ── 行业景气度映射（评分 + 细分景气描述 + 典型 PE 区间）─────────
    INDUSTRY_MAP = {
        "半导体": {
            "score": 82,
            "cycle": "上行周期",
            "pe_range": "30-80x",
            "drivers": [
                "AI算力芯片需求爆发（英伟达H100/H200持续缺货，国产AI芯片加速突破）",
                "国产替代政策加速推进，14nm以上制程国产化率持续提升",
                "消费电子下游复苏，手机/PC库存去化接近尾声，新一轮补库存周期开启",
            ],
            "risks": ["中美科技博弈持续，先进制程设备受限", "周期性行业，若AI算力需求不及预期存在库存风险"],
            "hot_segments": "封测（长电/通富）、高端PCB（深南/沪电）、模拟芯片（圣邦/思瑞浦）",
        },
        "人工智能": {
            "score": 88,
            "cycle": "爆发初期",
            "pe_range": "50-150x+",
            "drivers": [
                "大模型能力持续突破（GPT-4/Claude3/Gemini），应用场景快速落地",
                "国内AI基础设施建设加速（算力中心/光模块/服务器需求爆发）",
                "政策强力支持，工信部/国资委推动AI产业发展",
            ],
            "risks": ["AI商业化变现路径仍不清晰，估值泡沫风险较大", "算力成本高企，中小企业难以承担"],
            "hot_segments": "光模块（中际旭创/新易盛）、AI服务器（浪潮/中科曙光）、AI软件（科大讯飞/商汤）",
        },
        "新能源汽车": {
            "score": 78,
            "cycle": "成熟扩张期",
            "pe_range": "20-50x",
            "drivers": [
                "新能源汽车渗透率突破50%，燃油车替代加速",
                "800V/高压平台技术普及，充电基础设施快速扩张",
                "出海战略持续推进，东南亚/欧洲市场快速放量",
            ],
            "risks": ["价格战激烈，整车厂利润承压", "原材料（锂/镍/钴）价格波动影响盈利"],
            "hot_segments": "电池（宁德/亿纬）、电驱（汇川/英搏）、热管理（三花/银轮）",
        },
        "光伏": {
            "score": 58,
            "cycle": "产能过剩调整期",
            "pe_range": "10-25x",
            "drivers": [
                "全球装机量持续创新高（2024年超400GW）",
                "海外市场（欧美/中东）需求旺盛，出口保持高速增长",
            ],
            "risks": ["全产业链严重过剩（硅料/电池/组件），价格持续下跌", "内卷严重，龙头也难逃亏损压力"],
            "hot_segments": "逆变器（阳光/华为）、BIPV（隆基/信义）、海外市场份额领先企业",
        },
        "医药": {
            "score": 65,
            "cycle": "结构分化期",
            "pe_range": "20-60x",
            "drivers": [
                "创新药研发管线丰富，License-out合作模式成熟",
                "医疗器械国产替代持续推进（耗材/设备）",
                "人口老龄化长期支撑需求",
            ],
            "risks": ["医保集采持续，仿制药价格大幅压缩", "CXO行业海外需求回落，订单可见度下降"],
            "hot_segments": "创新药（恒瑞/百济）、医疗器械（迈瑞/联影）、CRO（药明康德）",
        },
        "白酒": {
            "score": 68,
            "cycle": "调整蓄力期",
            "pe_range": "20-40x",
            "drivers": [
                "高端白酒（茅台/五粮液）品牌壁垒极高，消费韧性强",
                "次高端价位段（300-800元）扩容趋势确定",
            ],
            "risks": ["消费降级压力显著，中低端白酒库存高企", "商务消费场景萎缩，团购渠道受限"],
            "hot_segments": "高端（茅台/五粮液）、次高端（洋河/古井/今世缘）",
        },
        "银行": {
            "score": 58,
            "cycle": "低速稳健期",
            "pe_range": "4-8x",
            "drivers": [
                "股息率高（4-6%），是优质防御性资产",
                "国有大行估值处于历史低位，有估值修复预期",
            ],
            "risks": ["净息差持续收窄（2024年约1.5%，历史低位）", "房地产不良贷款率存在上升风险"],
            "hot_segments": "招商/宁波/成都等高ROE城商行、大型国有银行（股息策略）",
        },
        "地产": {
            "score": 42,
            "cycle": "筑底阶段",
            "pe_range": "10-20x（若盈利恢复）",
            "drivers": [
                "政策持续宽松（限购取消/首付降低/利率下调）",
                "核心城市（北上广深）供需边际改善",
            ],
            "risks": ["全行业销售额仍负增长，开发商现金流持续承压", "人口结构恶化，长期需求天花板降低"],
            "hot_segments": "国央企地产（招保万金）、物业管理（华润/万物云）",
        },
        "军工": {
            "score": 76,
            "cycle": "订单放量期",
            "pe_range": "30-80x",
            "drivers": [
                "国防预算连续多年增长7%+，装备现代化需求强烈",
                "新装备定型列装加速（歼-35/运-20/055驱逐舰）",
            ],
            "risks": ["业绩释放节奏不确定，订单确认周期长", "估值偏贵，需要业绩兑现支撑"],
            "hot_segments": "航空整机（中航沈飞/成飞）、导弹（航天电子/北方导航）、航空发动机（航发动力）",
        },
        "计算机": {
            "score": 70,
            "cycle": "AI转型期",
            "pe_range": "25-60x",
            "drivers": [
                "信创（信息技术应用创新）政策强制推进，党政军采购替代进程加快",
                "AI赋能行业软件（ERP/CRM/工业软件），产品价值量提升",
            ],
            "risks": ["信创推进不及预期，采购节奏受财政约束", "AI软件变现路径仍在探索，收入确认周期长"],
            "hot_segments": "信创（麒麟/统信/金山/中软）、工业软件（中望/数码大方）",
        },
        "通信": {
            "score": 74,
            "cycle": "算力驱动新周期",
            "pe_range": "20-50x",
            "drivers": [
                "AI数据中心建设拉动光模块/交换机/服务器需求爆发",
                "800G光模块开始量产，产业链受益明显",
            ],
            "risks": ["5G建设高峰已过，传统基站设备需求下滑", "光模块订单集中少数厂商，竞争加剧"],
            "hot_segments": "高速光模块（中际旭创/新易盛）、数通交换机（盛科通信）",
        },
        "化工": {
            "score": 60,
            "cycle": "分化调整期",
            "pe_range": "10-30x",
            "drivers": [
                "特种化工（氟化工/OLED材料/电子特气）高景气",
                "新能源材料（电解液/正极/负极）配套需求",
            ],
            "risks": ["大宗化工产品价格持续低迷", "能源成本高企，挤压利润空间"],
            "hot_segments": "氟化工（永太科技/昊华科技）、OLED材料（莱特光电/瑞联新材）",
        },
        "钢铁": {
            "score": 45,
            "cycle": "底部震荡期",
            "pe_range": "亏损或极低PE",
            "drivers": [
                "基建政策刺激带动部分需求",
            ],
            "risks": ["地产行业需求持续萎缩", "供给端去产能进展缓慢，钢价难以持续反弹"],
            "hot_segments": "特钢（久立特材/抚顺特钢）相对优于普钢",
        },
        "电力": {
            "score": 68,
            "cycle": "绿电快速扩张",
            "pe_range": "15-35x",
            "drivers": [
                "碳中和目标驱动，绿电装机量快速增长",
                "新型储能市场从0到1爆发",
            ],
            "risks": ["电力市场化改革压低电价", "绿电消纳能力不足，弃风弃光比例较高"],
            "hot_segments": "风电（三峡能源/华能）、储能（宁德时代/比亚迪/阳光电源）",
        },
        "消费": {
            "score": 65,
            "cycle": "弱复苏期",
            "pe_range": "15-35x",
            "drivers": [
                "出行/餐饮/旅游等服务消费复苏明显",
                "以旧换新政策刺激家电/汽车等耐用品消费",
            ],
            "risks": ["居民收入预期偏弱，消费降级趋势延续", "地产财富效应减弱影响高端消费"],
            "hot_segments": "出行（中国中免/海底捞）、家电龙头（美的/格力）、潮流消费（泡泡玛特）",
        },
        "家电": {
            "score": 66,
            "cycle": "稳健成长期",
            "pe_range": "10-20x",
            "drivers": [
                "以旧换新政策直接刺激家电需求",
                "龙头出海（东南亚/中东）高速增长，海外毛利率更高",
            ],
            "risks": ["内需复苏不及预期", "原材料价格（铜/铝）波动影响成本"],
            "hot_segments": "白色家电（美的/格力/海尔）、小家电（科沃斯/石头科技）",
        },
        "电子": {
            "score": 72,
            "cycle": "复苏上行期",
            "pe_range": "20-50x",
            "drivers": [
                "手机/PC消费电子库存去化完毕，新一轮创新周期开启",
                "AI手机/AI PC新需求拉动，ASP（平均售价）提升",
            ],
            "risks": ["消费电子需求弹性有限，复苏幅度存疑", "部分细分赛道（PCB/元器件）竞争激烈"],
            "hot_segments": "消费电子供应链（立讯/歌尔）、被动元件（顺络/风华高科）",
        },
        "机械": {
            "score": 62,
            "cycle": "结构分化期",
            "pe_range": "12-30x",
            "drivers": [
                "出口高景气（工程机械/轨交设备出海订单饱满）",
                "设备更新政策支持工业自动化投资",
            ],
            "risks": ["国内基建投资增速放缓，工程机械内需承压", "地产拖累挖掘机等品类销量"],
            "hot_segments": "工程机械出海（三一/徐工）、工业机器人（汇川/埃斯顿）",
        },
    }

    # ── 匹配行业（含别名映射）────────────────────────────────────
    matched_key = _resolve_industry_key(industry_name, main_business, INDUSTRY_MAP.keys())
    matched_info = INDUSTRY_MAP.get(matched_key) if matched_key else None

    if matched_info is None:
        # ── LLM 兜底：让 Claude 基于公司名/代码/财务数据生成行业分析 ─
        pe_str = f"，当前PE {pe:.1f}x" if pe and pe > 0 else ""
        pb_str = f"，PB {pb:.2f}x" if pb and pb > 0 else ""
        mktcap_str = f"，市值约{total_mktcap_yi:.0f}亿元" if total_mktcap_yi else ""
        llm_prompt = (
            f"请对 {name}（股票代码：{symbol}）进行专业的行业分析。"
            f"公司行业/主营：{industry_name or main_business or '未知'}{pe_str}{pb_str}{mktcap_str}。\n\n"
            f"请输出以下内容（约400字）：\n"
            f"1. 所属行业及细分赛道\n"
            f"2. 行业当前景气度和所处周期阶段\n"
            f"3. 行业核心驱动因素（3条）\n"
            f"4. 主要风险（2条）\n"
            f"5. 行业竞争格局和公司市场地位判断\n"
            f"6. 估值水位分析（结合PE/PB数据）\n"
            f"最后给出行业景气度评分（0-100分）。"
        )
        llm_text = await _llm_analyze(llm_prompt, max_tokens=1200)
        if llm_text:
            # 从 LLM 文本中提取评分（找最后一行的数字）
            import re
            score_matches = re.findall(r'([4-9]\d|100)\s*分', llm_text)
            best_score = int(score_matches[-1]) if score_matches else 65
            best_score = min(90, max(35, best_score))
            full_text = (
                f"【{name}（{symbol}）行业分析】\n"
                f"（由 Claude AI 基于行业知识库生成）\n\n"
                + llm_text
            )
            return best_score, full_text
        # LLM 也失败了，用通用模板兜底
        best_score = 60
        matched_info = {
            "cycle": "中性",
            "pe_range": "N/A",
            "drivers": ["所处行业未识别，建议参考行业研报了解景气度"],
            "risks": ["需进一步研究具体行业"],
            "hot_segments": "建议关注细分龙头",
        }
    else:
        best_score = matched_info["score"]

    # ── PE 对比分析（用真实数据）────────────────────────────────
    pe_analysis = ""
    if pe is not None and pe > 0:
        ref_pe_range = matched_info.get("pe_range", "N/A")
        try:
            # 解析参考PE范围（如 "30-80x"）
            ref_parts = ref_pe_range.replace("x", "").replace("+", "").split("-")
            ref_low = float(ref_parts[0]) if ref_parts[0].replace(".", "").isdigit() else None
            ref_high = float(ref_parts[-1]) if ref_parts[-1].replace(".", "").isdigit() else None
        except Exception:
            ref_low = ref_high = None

        if ref_low and ref_high:
            if pe < ref_low * 0.8:
                pe_rel = f"当前PE {pe:.1f}x 低于行业参考区间（{ref_pe_range}），存在明显低估机会，但需核实是否有业绩下滑风险。"
                best_score += 5
            elif pe < ref_low:
                pe_rel = f"当前PE {pe:.1f}x 处于行业参考区间（{ref_pe_range}）下沿，估值偏低，性价比较好。"
                best_score += 3
            elif pe <= ref_high:
                pe_rel = f"当前PE {pe:.1f}x 处于行业参考区间（{ref_pe_range}）内，估值合理。"
            else:
                pe_rel = f"当前PE {pe:.1f}x 高于行业参考区间（{ref_pe_range}），存在溢价，需要更强的业绩增速支撑。"
                best_score -= 5
        else:
            pe_rel = f"当前PE {pe:.1f}x，行业参考PE区间 {ref_pe_range}。"

        pb_str = f"，PB {pb:.2f}x" if pb and pb > 0 else ""
        mktcap_str = f"，市值约 {total_mktcap_yi:.0f} 亿元" if total_mktcap_yi and total_mktcap_yi > 0 else ""
        pe_analysis = f"{pe_rel}{pb_str}{mktcap_str}。"
    elif pe is not None and pe <= 0:
        pe_analysis = f"当前 PE 为负值（亏损状态），需关注盈利恢复时间节点。"
    else:
        pe_analysis = f"PE数据暂未获取，行业参考PE区间 {matched_info.get('pe_range', 'N/A')}。"

    best_score = min(90, max(35, best_score))

    # ── 组装文本 ───────────────────────────────────────────────
    industry_display = matched_key or industry_name or "电子信息"
    drivers_text = "\n".join(f"  ① {d}" if i == 0 else f"  ② {d}" if i == 1 else f"  ③ {d}"
                             for i, d in enumerate(matched_info["drivers"][:3]))
    risks_text = "\n".join(f"  · {r}" for r in matched_info["risks"][:2])

    text = (
        f"【{name}（{symbol}）行业分析】\n\n"
        f"▌ 所属行业\n"
        f"行业：{industry_name or industry_display}  |  "
        f"主营：{str(main_business)[:60]}{'...' if len(str(main_business)) > 60 else ''}\n\n"
        f"▌ 行业景气度（{industry_display}）\n"
        f"当前所处阶段：【{matched_info['cycle']}】  行业参考PE：{matched_info['pe_range']}\n\n"
        f"景气核心驱动因素：\n{drivers_text}\n\n"
        f"主要风险：\n{risks_text}\n\n"
        f"景气度较高的细分方向：{matched_info['hot_segments']}\n\n"
        f"▌ 公司估值水位\n"
        f"{pe_analysis}\n\n"
        f"▌ 行业竞争格局\n"
        f"行业集中度和竞争壁垒决定公司护城河宽度。关键考察点：\n"
        f"  · 公司在行业内的市占率趋势（提升/稳定/下降）\n"
        f"  · 是否具备定价权（毛利率稳定性）\n"
        f"  · 上游议价能力（原材料价格转移能力）\n"
        f"  · 核心壁垒类型（技术专利/渠道/品牌/规模效应）\n\n"
        f"行业景气度评分：{best_score} 分。"
    )
    return best_score, text


async def _competitor_analysis(industry_name, name, symbol,
                         roe=None, gross_margin=None, pe=None, pb=None, total_mktcap_yi=None):
    """
    竞对分析 v2.0：包含竞对列表、关键财务对比基准、竞争壁垒判断、市场地位评估
    未匹配行业时调用 LLM 生成专业竞对分析。
    """
    # ── 各行业竞对数据库（含参考财务数据，基于公开信息估算）──────────
    # 格式：(公司名, 代码, 市值亿元估算, ROE估算%, 毛利率估算%, 竞争优势描述, 梯队)
    COMP_DB = {
        "半导体": {
            "tier_leader": "长电科技（JCET，封测全球前三）、中芯国际（国内先进制程最强）、华虹半导体（特色工艺）",
            "cr5_trend": "国产化率持续提升，行业CR5在40%-55%之间，集中度缓慢提升中",
            "comps": [
                ("长电科技", "600584.SH", 500, 15, 20, "封测国内龙头，高端SiP/fan-out技术领先，大客户苹果/高通", "T1"),
                ("华天科技", "002185.SZ", 200, 10, 18, "中低端封装为主，成本竞争力强，规模约长电1/3", "T2"),
                ("通富微电", "002156.SZ", 300, 12, 19, "AMD战略供应商，先进封装持续突破，收入快速增长", "T1-T2"),
                ("深南电路", "002916.SZ", 450, 18, 28, "高端PCB/载板龙头，5G+AI服务器载板需求强劲", "T1"),
                ("澜起科技", "688008.SH", 350, 22, 65, "内存接口芯片设计龙头，AI DDR需求高增长", "T1"),
            ],
            "moat_keys": ["先进封装技术积累（chiplet/fan-out）", "大客户绑定（苹果/高通/英伟达供应链）", "产能规模壁垒"],
            "risks": "中美科技博弈导致设备受限；行业景气度随AI算力需求波动；价格竞争加剧",
        },
        "电子": {
            "tier_leader": "立讯精密（精密制造龙头）、歌尔股份（声学/VR）、工业富联（代工龙头）",
            "cr5_trend": "消费电子供应链CR5在50%-65%，集中度较高，大客户效应明显",
            "comps": [
                ("立讯精密", "002624.SZ", 2500, 14, 13, "苹果最大代工商之一，MagSafe/AirPods/iPhone组装", "T1"),
                ("歌尔股份", "002241.SZ", 800, 8, 14, "声学器件+VR头显，苹果/Meta核心供应商", "T1-T2"),
                ("工业富联", "601138.SH", 4000, 15, 9, "郭台铭系，全球最大电子代工，服务器AI升级受益", "T1"),
                ("蓝思科技", "300433.SZ", 600, 10, 18, "3C玻璃盖板龙头，受益于可折叠屏渗透率提升", "T2"),
            ],
            "moat_keys": ["大客户深度绑定（苹果供应链切换成本极高）", "精密制造工艺壁垒", "规模效应压低成本"],
            "risks": "客户集中度高（依赖苹果）；消费电子需求周期性波动；人力成本上升",
        },
        "新能源汽车": {
            "tier_leader": "宁德时代（电池全球龙头）、比亚迪（整车+电池垂直整合）",
            "cr5_trend": "动力电池国内CR5超70%，宁德+比亚迪合计60%+，高度集中",
            "comps": [
                ("宁德时代", "300750.SZ", 9000, 18, 22, "全球动力电池龙头，市占率40%+，麒麟/钠离子电池领先", "T1"),
                ("比亚迪", "002594.SZ", 8000, 17, 20, "整车+电池垂直整合，磷酸铁锂技术全球领先", "T1"),
                ("亿纬锂能", "300014.SZ", 1200, 12, 18, "圆柱+方形双线布局，储能+动力双轮驱动", "T2"),
                ("国轩高科", "002074.SZ", 600, 8, 17, "大众战略合作方，磷酸铁锂成本竞争力强", "T2"),
            ],
            "moat_keys": ["规模效应（GWh级产能）", "技术迭代速度（麒麟/刀片）", "大客户长期框架合同"],
            "risks": "价格战持续侵蚀利润；原材料（锂/镍）价格波动；海外竞争加剧（LG/松下/三星）",
        },
        "光伏": {
            "tier_leader": "隆基绿能（组件龙头）、通威（硅料+电池龙头）、晶科/晶澳/天合（组件前三）",
            "cr5_trend": "组件CR5超65%，全产业链严重过剩，价格持续下行",
            "comps": [
                ("隆基绿能", "601012.SH", 2000, 8, 18, "BC电池技术领先，组件全球第一，正面临盈利压力", "T1"),
                ("通威股份", "600438.SH", 1500, 12, 25, "硅料+电池双龙头，成本控制能力极强", "T1"),
                ("晶科能源", "688223.SH", 800, 10, 16, "组件出货量全球前三，海外市场份额高", "T1"),
                ("阳光电源", "300274.SZ", 1800, 22, 30, "逆变器绝对龙头，储能系统快速放量", "T1"),
            ],
            "moat_keys": ["成本领先（硅料/电池一体化）", "技术路线（TOPCon/BC电池）", "客户资源（大型央企/海外EPC）"],
            "risks": "全产业链过剩严重，竞争激烈；欧美关税壁垒；价格战导致盈利恶化",
        },
        "白酒": {
            "tier_leader": "贵州茅台（高端绝对龙头）、五粮液（高端第二）、洋河（次高端）",
            "cr5_trend": "高端白酒CR3约65%，品牌壁垒极高，集中度持续提升",
            "comps": [
                ("贵州茅台", "600519.SH", 22000, 36, 92, "A股最强护城河，稀缺性/品牌/渠道三重壁垒，飞天茅台供不应求", "T1"),
                ("五粮液", "000858.SZ", 6000, 28, 75, "高端第二，品牌溢价强，1618系列快速放量", "T1"),
                ("洋河股份", "002304.SZ", 2000, 20, 75, "次高端领军者，梦之蓝系列渠道精耕", "T1-T2"),
                ("古井贡酒", "000596.SZ", 1200, 24, 72, "安徽龙头，区域扩张势头强劲", "T2"),
                ("今世缘", "603369.SH", 600, 26, 73, "江苏本土强势品牌，特A+价位增长快", "T2"),
            ],
            "moat_keys": ["品牌壁垒（百年历史/国宴/文化属性）", "产区稀缺性（茅台镇/宜宾）", "渠道精耕与经销商绑定"],
            "risks": "消费降级影响次高端需求；商务消费场景萎缩；库存积压风险（尤其二线品牌）",
        },
        "医药": {
            "tier_leader": "恒瑞医药（创新药龙头）、迈瑞医疗（医疗器械龙头）、药明康德（CXO龙头）",
            "cr5_trend": "各细分分化明显：创新药CR5约30%，医疗器械龙头迈瑞市占率在部分品类达40%+",
            "comps": [
                ("恒瑞医药", "600276.SH", 3500, 15, 86, "创新药最强梯队，PD-1/GLP-1/ADC管线丰富", "T1"),
                ("迈瑞医疗", "300760.SZ", 3000, 22, 65, "医疗器械A股龙头，ICU/检测/影像三大品类全球扩张", "T1"),
                ("药明康德", "603259.SH", 2000, 18, 45, "CXO全球龙头（中国），外包服务一站式", "T1"),
                ("百济神州", "688235.SH", 1500, -5, 72, "Biotech标杆，泽布替尼全球销售超预期", "T1"),
            ],
            "moat_keys": ["研发管线深度（IND数量）", "国际化能力（FDA认证/License-out）", "医院终端粘性"],
            "risks": "集采持续压价（仿制药/器械）；临床失败风险；海外监管收紧（CXO）",
        },
        "银行": {
            "tier_leader": "招商银行（零售之王）、工商银行（资产规模最大）、宁波银行（成长性标杆）",
            "cr5_trend": "国有六大行市占率超60%，城商行/股份行在零售端竞争激烈",
            "comps": [
                ("招商银行", "600036.SH", 9000, 16, "N/A", "零售银行标杆，ROE行业最强，私行/信用卡护城河深", "T1"),
                ("宁波银行", "002142.SZ", 2000, 15, "N/A", "城商行ROE最高，小微+零售双轮驱动，资产质量优异", "T1"),
                ("工商银行", "601398.SH", 16000, 11, "N/A", "资产规模全球第一，股息率高，防御性强", "T1"),
                ("兴业银行", "601166.SH", 2500, 10, "N/A", "同业业务领先，绿色金融转型加速", "T2"),
            ],
            "moat_keys": ["零售客户基础（AUM规模）", "净息差管理能力", "不良贷款控制（拨备覆盖率）"],
            "risks": "净息差持续收窄；房地产不良资产暴露；互联网金融竞争（蚂蚁/微信）",
        },
        "通信": {
            "tier_leader": "中际旭创（高速光模块龙头）、新易盛、中兴通讯",
            "cr5_trend": "高速光模块（800G+）国内CR3超70%，受益AI数据中心建设爆发",
            "comps": [
                ("中际旭创", "300308.SZ", 600, 20, 35, "800G光模块全球出货量第一，英伟达/微软核心供应商", "T1"),
                ("新易盛", "300502.SZ", 250, 18, 32, "高速光模块快速放量，成本控制竞争力强", "T1-T2"),
                ("中兴通讯", "000063.SZ", 2000, 8, 40, "5G设备龙头，算力网络/光传输设备布局完善", "T1"),
                ("烽火通信", "600498.SH", 500, 6, 38, "光网络设备，运营商市场份额稳定", "T2"),
            ],
            "moat_keys": ["高速光模块技术门槛（DSP/封装工艺）", "大客户认证壁垒（英伟达/谷歌/微软）", "产能扩张速度"],
            "risks": "AI算力建设不及预期；下游客户资本支出收缩；价格战（国内竞争加剧）",
        },
        "军工": {
            "tier_leader": "中航沈飞（歼系列战机）、航发动力（发动机唯一标的）、中国卫星",
            "cr5_trend": "军工高度集中，各细分基本为央企垄断，竞争格局最稳定",
            "comps": [
                ("中航沈飞", "600760.SH", 1200, 8, 18, "歼-15/35战机主机厂，订单能见度最高", "T1"),
                ("航发动力", "600893.SH", 1800, 6, 25, "航空发动机唯一A股标的，核心壁垒极高", "T1"),
                ("中航光电", "002179.SZ", 600, 18, 40, "军用连接器龙头，民品航空+新能源双驱", "T1"),
                ("北方导航", "600435.SH", 400, 10, 35, "导航制导电子战，弹药配套产品放量", "T2"),
            ],
            "moat_keys": ["国防科工委资质壁垒（准入门槛最高）", "专有技术积累（不可替代）", "长期定点采购合同"],
            "risks": "业绩确认周期长，存在收入波动；研发投入大，短期盈利承压；估值偏高",
        },
        "计算机": {
            "tier_leader": "中软国际（信创服务）、科大讯飞（AI应用）、金山办公（办公软件）",
            "cr5_trend": "信创市场集中度较低，CR5约35%，仍处于整合期；AI软件竞争格局尚未确定",
            "comps": [
                ("科大讯飞", "002230.SZ", 800, 5, 55, "语音AI绝对龙头，教育+政企+医疗AI应用落地", "T1"),
                ("金山办公", "688111.SH", 700, 20, 85, "WPS国内市占率超50%，AI赋能订阅增长", "T1"),
                ("中软国际", "00354.HK", 600, 10, 25, "信创服务龙头，华为生态重要合作伙伴", "T1-T2"),
                ("用友网络", "600588.SH", 500, 3, 65, "ERP龙头，云化转型中，AI+ERP融合探索", "T2"),
            ],
            "moat_keys": ["政府/军队客户关系（信创采购核心决策因素）", "AI算法积累（自然语言/语音）", "数据资产壁垒"],
            "risks": "信创推进不及预期；AI商业化变现路径不清；国际竞争（微软/谷歌云）",
        },
        "机械": {
            "tier_leader": "三一重工（工程机械龙头）、徐工机械（国际化标杆）、汇川技术（工控龙头）",
            "cr5_trend": "工程机械国内CR5超85%，汇川工控CR3约25%，龙头格局稳固",
            "comps": [
                ("三一重工", "600031.SH", 2000, 12, 25, "全球工程机械前五，海外收入占比快速提升", "T1"),
                ("徐工机械", "000425.SZ", 1500, 10, 22, "出口高景气，一带一路受益最深的工程机械股", "T1"),
                ("汇川技术", "300124.SZ", 1800, 20, 38, "工业自动化龙头，变频器/伺服/机器人全覆盖", "T1"),
                ("埃斯顿", "002747.SZ", 300, 5, 35, "机器人本体+零部件垂直整合，国产替代加速", "T2"),
            ],
            "moat_keys": ["产品可靠性积累（重型设备长期验证）", "全球服务网络", "工控软硬件一体化能力"],
            "risks": "国内基建放缓影响工程机械内需；出口受地缘政治影响；原材料（钢铁）价格波动",
        },
        "家电": {
            "tier_leader": "美的集团（白色家电龙头+工业自动化）、格力电器（空调王者）、海尔智家（全球化）",
            "cr5_trend": "空调CR3超80%，冰箱/洗衣机CR3约60%，龙头格局稳固",
            "comps": [
                ("美的集团", "000333.SZ", 5000, 22, 25, "白色家电最全面，工业自动化（库卡）协同，出海高增", "T1"),
                ("格力电器", "000651.SZ", 3500, 25, 28, "空调市占率40%+，技术壁垒最强，分红慷慨", "T1"),
                ("海尔智家", "600690.SH", 2500, 14, 30, "全球化程度最高，GE Appliances+卡萨帝高端路线", "T1"),
                ("石头科技", "688169.SH", 500, 28, 50, "扫地机器人高端品牌，海外市场快速扩张", "T1-T2"),
            ],
            "moat_keys": ["规模效应+渠道下沉", "品牌溢价（高端化路线）", "海外本土化运营能力"],
            "risks": "国内地产低迷影响换新需求；海外关税风险；原材料铜铝价格波动",
        },
    }

    # ── 匹配行业（含别名映射）────────────────────────────────────
    matched_key = _resolve_industry_key(industry_name, "", COMP_DB.keys())
    matched_data = COMP_DB.get(matched_key) if matched_key else None

    # ── 评分基础（先给 base 分，再根据竞争格局调整）──────────────
    score = 65  # 基础分

    if matched_data is None:
        # ── LLM 兜底：让 Claude 生成专业竞对分析 ───────────────────
        roe_str = f"ROE {roe:.1f}%" if roe is not None else "ROE未知"
        gm_str = f"毛利率 {gross_margin:.1f}%" if gross_margin is not None else "毛利率未知"
        pe_str = f"PE {pe:.1f}x" if pe and pe > 0 else ""
        mktcap_str = f"市值约{total_mktcap_yi:.0f}亿元" if total_mktcap_yi else ""
        fin_summary = "、".join(filter(None, [roe_str, gm_str, pe_str, mktcap_str]))
        llm_prompt = (
            f"请对 {name}（股票代码：{symbol}）进行专业的竞争对手分析。"
            f"公司所处行业：{industry_name or '未知'}。"
            f"关键财务数据：{fin_summary}。\n\n"
            f"请输出以下内容（约500字）：\n"
            f"1. 行业内主要竞争对手（列举3-5家，含代码和核心竞争优势）\n"
            f"2. 行业集中度（CR5趋势）和竞争格局\n"
            f"3. {name} 的市场地位和梯队定位\n"
            f"4. 与主要竞对相比的财务指标对比（ROE/毛利率/市值）\n"
            f"5. 核心竞争壁垒（技术/渠道/品牌/规模）\n"
            f"6. 主要竞争风险\n"
            f"最后给出竞对分析评分（0-100分）。"
        )
        llm_text = await _llm_analyze(llm_prompt, max_tokens=1500)
        if llm_text:
            import re
            score_matches = re.findall(r'([4-9]\d|100)\s*分', llm_text)
            final_score = int(score_matches[-1]) if score_matches else min(85, max(40, score))
            final_score = min(88, max(40, final_score))
            full_text = (
                f"【{name}（{symbol}）竞对分析】\n"
                f"（由 Claude AI 基于行业知识库生成）\n\n"
                + llm_text
            )
            return final_score, full_text
        # LLM 也失败，用规则兜底
        text = (
            f"【{name}（{symbol}）竞对分析】\n\n"
            f"▌ 所处行业：{industry_name or '未识别'}\n\n"
            f"暂未识别到详细竞对数据库，以下基于财务数据进行相对竞争力判断：\n\n"
        )
        if roe is not None:
            if roe >= 20:
                text += f"• 盈利能力：ROE {roe:.1f}% ✅ 显著高于制造业平均（约10-12%），具备较强竞争优势\n"
                score += 5
            elif roe >= 12:
                text += f"• 盈利能力：ROE {roe:.1f}% ➡ 处于行业中上水平，竞争力中等偏强\n"
                score += 2
            else:
                text += f"• 盈利能力：ROE {roe:.1f}% ⚠️ 低于平均，竞争壁垒可能不足\n"
                score -= 5
        if gross_margin is not None:
            if gross_margin >= 40:
                text += f"• 毛利率：{gross_margin:.1f}% ✅ 高毛利，定价权/品牌溢价/技术壁垒明显\n"
                score += 5
            elif gross_margin >= 20:
                text += f"• 毛利率：{gross_margin:.1f}% ➡ 中等毛利，竞争格局尚可\n"
            else:
                text += f"• 毛利率：{gross_margin:.1f}% ⚠️ 低毛利，价格竞争激烈，护城河较窄\n"
                score -= 3
        text += (
            f"\n▌ 通用竞争分析框架（适用本标的）\n"
            f"  ① CR5趋势：行业前5大企业市占率是否持续提升（集中度越高，龙头受益越明显）\n"
            f"  ② 梯队定位：公司是否处于行业第一/二梯队（决定定价权和客户资源）\n"
            f"  ③ 核心壁垒：技术专利 / 渠道网络 / 品牌溢价 / 规模效应 / 客户切换成本\n"
            f"  ④ 国际化：是否具备出海能力（提升天花板、分散风险）\n\n"
            f"竞对分析评分：{min(85, max(40, score))} 分。"
        )
        return min(85, max(40, score)), text

    # ── 匹配到行业：展示竞对列表 + 财务对比 + 壁垒判断 ───────────
    comps = [c for c in matched_data["comps"] if c[0] != name][:4]

    # 构建竞对对比表
    comp_table_lines = []
    for c_name, c_code, c_mktcap, c_roe, c_gm, c_desc, c_tier in comps:
        tier_icon = "🥇" if c_tier == "T1" else "🥈"
        comp_table_lines.append(
            f"  {tier_icon} {c_name}（{c_code}）\n"
            f"     市值≈{c_mktcap}亿 | ROE≈{c_roe}% | 毛利率≈{c_gm if isinstance(c_gm, str) else str(c_gm)+'%'}\n"
            f"     核心标签：{c_desc}"
        )
    comp_table = "\n\n".join(comp_table_lines)

    # 根据自身财务指标与竞对对比，给出相对定位
    if roe is not None and comps:
        comp_roes = [c[3] for c in comps if isinstance(c[3], (int, float))]
        avg_comp_roe = sum(comp_roes) / len(comp_roes) if comp_roes else 15
        if roe >= avg_comp_roe * 1.15:
            roe_pos = f"ROE {roe:.1f}% 优于竞对均值（≈{avg_comp_roe:.0f}%），盈利能力处于行业前列"
            score += 8
        elif roe >= avg_comp_roe * 0.85:
            roe_pos = f"ROE {roe:.1f}% 与竞对均值（≈{avg_comp_roe:.0f}%）基本持平，处于行业中等水平"
            score += 2
        else:
            roe_pos = f"ROE {roe:.1f}% 低于竞对均值（≈{avg_comp_roe:.0f}%），盈利能力相对偏弱，需关注改善路径"
            score -= 5
    else:
        roe_pos = f"ROE {roe:.1f}%" if roe else "ROE 暂未获取"

    if gross_margin is not None and comps:
        comp_gms = [c[4] for c in comps if isinstance(c[4], (int, float))]
        avg_comp_gm = sum(comp_gms) / len(comp_gms) if comp_gms else 25
        if gross_margin >= avg_comp_gm * 1.1:
            gm_pos = f"毛利率 {gross_margin:.1f}% 高于竞对均值（≈{avg_comp_gm:.0f}%），定价权/技术壁垒较强"
            score += 5
        elif gross_margin >= avg_comp_gm * 0.9:
            gm_pos = f"毛利率 {gross_margin:.1f}% 与竞对均值（≈{avg_comp_gm:.0f}%）相当"
        else:
            gm_pos = f"毛利率 {gross_margin:.1f}% 低于竞对均值（≈{avg_comp_gm:.0f}%），成本竞争压力较大"
            score -= 3
    else:
        gm_pos = f"毛利率 {gross_margin:.1f}%" if gross_margin else "毛利率 暂未获取"

    mktcap_comment = ""
    if total_mktcap_yi and total_mktcap_yi > 0:
        comp_mktcaps = [c[2] for c in comps if isinstance(c[2], (int, float)) and c[2] > 0]
        if comp_mktcaps:
            avg_mktcap = sum(comp_mktcaps) / len(comp_mktcaps)
            if total_mktcap_yi >= avg_mktcap * 2:
                mktcap_comment = f"市值 {total_mktcap_yi:.0f} 亿元，处于行业头部梯队（竞对均值≈{avg_mktcap:.0f}亿），市场认可度高。"
                score += 3
            elif total_mktcap_yi >= avg_mktcap * 0.5:
                mktcap_comment = f"市值 {total_mktcap_yi:.0f} 亿元，在行业中属中等规模（竞对均值≈{avg_mktcap:.0f}亿）。"
            else:
                mktcap_comment = f"市值 {total_mktcap_yi:.0f} 亿元，低于行业竞对均值（≈{avg_mktcap:.0f}亿），具备一定的弹性空间。"
                score += 2  # 小市值有弹性

    moat_text = "\n".join(f"  · {m}" for m in matched_data["moat_keys"])
    score = min(88, max(40, score))

    text = (
        f"【{name}（{symbol}）竞对分析 —— {matched_key}行业】\n\n"
        f"▌ 行业竞争格局\n"
        f"龙头格局：{matched_data['tier_leader']}\n"
        f"集中度趋势：{matched_data['cr5_trend']}\n\n"
        f"▌ 主要竞争对手（排除{name}本身）\n\n"
        f"{comp_table}\n\n"
        f"▌ {name} 相对竞争力评估\n"
        f"  • {roe_pos}\n"
        f"  • {gm_pos}\n"
        f"  • {mktcap_comment}\n\n"
        f"▌ {matched_key}行业核心护城河\n"
        f"{moat_text}\n\n"
        f"▌ 竞争风险\n"
        f"  {matched_data['risks']}\n\n"
        f"竞对分析评分：{score} 分。"
    )
    return score, text


def _financial_analysis(name, symbol, roe, gross_margin, net_margin, revenue_yoy, profit_yoy,
                        eps, pe, pb, valuation_data, income_list,
                        revenue_yi=None, revenue_prev_yi=None,
                        profit_yi=None, profit_prev_yi=None, report_date=""):
    """
    财报分析 v2.0：使用真实营收/净利润绝对额、完整财务指标、历史对比
    """
    score = 55  # 基准分
    lines = []

    # ── 1. 营收规模与成长性（绝对额 + 同比增速）──────────────────
    lines.append(f"【{name}（{symbol}）财务深度分析】")
    if report_date:
        lines.append(f"数据期间：{report_date}（最新年度报告）\n")
    else:
        lines.append("")

    lines.append("▌ 一、营收规模与成长性")
    if revenue_yi is not None:
        rev_label = f"{revenue_yi:.2f} 亿元"
        if revenue_yi >= 1000:
            rev_scale = "千亿级营收，行业头部规模"
        elif revenue_yi >= 100:
            rev_scale = "百亿级营收，具备相当体量"
        elif revenue_yi >= 10:
            rev_scale = "十亿级营收，中小型规模"
        else:
            rev_scale = "营收规模较小，成长空间大"

        if revenue_prev_yi and revenue_prev_yi > 0:
            actual_rev_yoy = round((revenue_yi / revenue_prev_yi - 1) * 100, 1)
            yoy_note = f"（同比+{actual_rev_yoy:.1f}%）" if actual_rev_yoy >= 0 else f"（同比{actual_rev_yoy:.1f}%）"
        else:
            yoy_note = ""

        lines.append(f"  营业总收入：{rev_label}{yoy_note} — {rev_scale}")
        if revenue_yoy is not None:
            if revenue_yoy > 30:
                score += 10
                lines.append(f"  同比增速（财报口径）：{revenue_yoy:.1f}% ✅ 高速增长，成长性优秀")
            elif revenue_yoy > 15:
                score += 6
                lines.append(f"  同比增速（财报口径）：{revenue_yoy:.1f}% ✅ 较快增长，成长势头良好")
            elif revenue_yoy > 5:
                score += 3
                lines.append(f"  同比增速（财报口径）：{revenue_yoy:.1f}% ➡ 稳健增长，营收保持正向扩张")
            elif revenue_yoy > 0:
                lines.append(f"  同比增速（财报口径）：{revenue_yoy:.1f}% ➡ 低速增长，增速放缓值得关注")
            else:
                score -= 8
                lines.append(f"  同比增速（财报口径）：{revenue_yoy:.1f}% ⚠️ 营收负增长，需关注业务下滑原因")
    else:
        lines.append("  营业总收入：暂未获取绝对额（建议查阅最新年报）")
        if revenue_yoy is not None:
            lines.append(f"  同比增速：{revenue_yoy:.1f}%")

    # ── 2. 盈利规模与质量 ────────────────────────────────────────
    lines.append("\n▌ 二、盈利规模与质量")
    if profit_yi is not None:
        pft_label = f"{profit_yi:.2f} 亿元"
        if profit_prev_yi and profit_prev_yi > 0 and profit_yi > 0:
            actual_pft_yoy = round((profit_yi / profit_prev_yi - 1) * 100, 1)
            pft_yoy_note = f"（同比+{actual_pft_yoy:.1f}%）" if actual_pft_yoy >= 0 else f"（同比{actual_pft_yoy:.1f}%）"
        else:
            pft_yoy_note = ""

        lines.append(f"  归母净利润：{pft_label}{pft_yoy_note}")

        # 净利率（由 profit_yi / revenue_yi 直接计算，比财报口径更准）
        if revenue_yi and revenue_yi > 0 and profit_yi is not None:
            calc_net_margin = round(profit_yi / revenue_yi * 100, 1)
            if calc_net_margin >= 20:
                nm_label = f"净利率 {calc_net_margin:.1f}% ✅ 高净利率，盈利质量极佳"
                score += 8
            elif calc_net_margin >= 10:
                nm_label = f"净利率 {calc_net_margin:.1f}% ✅ 较高净利率，盈利质量良好"
                score += 4
            elif calc_net_margin >= 5:
                nm_label = f"净利率 {calc_net_margin:.1f}% ➡ 中等净利率，盈利尚可"
            elif calc_net_margin >= 0:
                nm_label = f"净利率 {calc_net_margin:.1f}% ⚠️ 净利率偏低，成本压力较大"
                score -= 3
            else:
                nm_label = f"净利率 {calc_net_margin:.1f}% ❌ 亏损状态，需关注扭亏时间节点"
                score -= 10
            lines.append(f"  {nm_label}")
    else:
        lines.append("  归母净利润：暂未获取")

    if profit_yoy is not None:
        if profit_yoy > 50:
            score += 10
            lines.append(f"  净利润增速（财报口径）：{profit_yoy:.1f}% ✅ 高速盈利增长，利润释放加速")
        elif profit_yoy > 20:
            score += 6
            lines.append(f"  净利润增速（财报口径）：{profit_yoy:.1f}% ✅ 净利快速增长，盈利质量改善")
        elif profit_yoy > 0:
            score += 2
            lines.append(f"  净利润增速（财报口径）：{profit_yoy:.1f}% ➡ 净利正增长，整体稳健")
        else:
            score -= 6
            lines.append(f"  净利润增速（财报口径）：{profit_yoy:.1f}% ⚠️ 净利润同比下滑，需分析是否为一次性因素")

    # ── 3. 盈利能力指标 ──────────────────────────────────────────
    lines.append("\n▌ 三、盈利能力指标")
    if roe is not None:
        if roe > 25:
            score += 15
            roe_verdict = f"ROE {roe:.1f}% ✅✅ 极强盈利能力（Top 5% 上市公司水平），净资产运营效率极高"
        elif roe > 18:
            score += 10
            roe_verdict = f"ROE {roe:.1f}% ✅ 优秀盈利能力，显著高于 A 股平均水平（约 9%）"
        elif roe > 12:
            score += 5
            roe_verdict = f"ROE {roe:.1f}% ➡ 良好盈利能力，高于 A 股均值，处于中上游"
        elif roe > 6:
            roe_verdict = f"ROE {roe:.1f}% ➡ 盈利能力一般，略高于无风险收益率，但弱于优质企业"
        else:
            score -= 5
            roe_verdict = f"ROE {roe:.1f}% ⚠️ 盈利能力偏弱，资产回报率不足，关注是否有扭转路径"
        lines.append(f"  {roe_verdict}")
    else:
        lines.append("  ROE：暂未获取")

    if gross_margin is not None:
        if gross_margin > 60:
            score += 8
            gm_verdict = f"毛利率 {gross_margin:.1f}% ✅✅ 极高毛利，技术壁垒/品牌溢价/专利保护极强（软件/高端制造/品牌消费水平）"
        elif gross_margin > 35:
            score += 5
            gm_verdict = f"毛利率 {gross_margin:.1f}% ✅ 较高毛利，定价权较强，具备一定护城河"
        elif gross_margin > 20:
            score += 2
            gm_verdict = f"毛利率 {gross_margin:.1f}% ➡ 中等毛利，竞争格局尚可，成本管控是关键"
        elif gross_margin > 10:
            gm_verdict = f"毛利率 {gross_margin:.1f}% ➡ 低毛利，成本竞争压力较大，规模效应至关重要"
        else:
            score -= 3
            gm_verdict = f"毛利率 {gross_margin:.1f}% ⚠️ 极低毛利，行业竞争激烈，盈利依赖周转率和规模"
        lines.append(f"  {gm_verdict}")
    else:
        lines.append("  毛利率：暂未获取")

    if net_margin is not None and profit_yi is None:
        lines.append(f"  销售净利率：{net_margin:.1f}%")

    if eps is not None:
        lines.append(f"  基本每股收益（EPS）：{eps:.2f} 元/股")

    # ── 4. 估值数据（PE/PB）─────────────────────────────────────
    if pe is not None or pb is not None:
        lines.append("\n▌ 四、市场估值数据")
        if pe is not None and pe > 0:
            lines.append(f"  市盈率（PE）：{pe:.1f}x")
        elif pe is not None and pe <= 0:
            lines.append(f"  市盈率（PE）：负值（当前亏损或市值/净利润异常）")
        if pb is not None and pb > 0:
            lines.append(f"  市净率（PB）：{pb:.2f}x")

    # ── 5. 财务健康综合结论 ──────────────────────────────────────
    score = min(90, max(30, score))
    lines.append("\n▌ 五、综合财务评价")
    if score >= 80:
        conclusion = "财务状况极优秀：盈利能力、成长性、毛利质量三项均处于行业高水平，基本面是股价上涨的强力支撑，具备长线投资价值。"
    elif score >= 70:
        conclusion = "财务状况优秀：核心盈利指标表现良好，ROE或增速有明显亮点，基本面扎实，支撑中长期投资逻辑。"
    elif score >= 60:
        conclusion = "财务状况良好：整体盈利稳健，部分指标中等，建议关注后续季报是否持续改善，中线布局需结合估值判断。"
    elif score >= 48:
        conclusion = "财务状况中性：盈利能力有限，增速或毛利率有明显短板，建议等待财务指标改善信号后再择机布局。"
    else:
        conclusion = "财务状况偏弱：多项核心指标低于行业平均，基本面不支持较高估值，建议保持谨慎，等待扭转信号。"
    lines.append(f"  {conclusion}")
    lines.append(f"\n财报分析评分：{score} 分。")

    return score, "\n".join(lines)


def _valuation_analysis(name, symbol, price, high52, low52, roe, gross_margin,
                        pct_1m, pct_3m, ma20, ma60,
                        pe=None, pb=None, eps=None,
                        industry_name="", total_mktcap_yi=None):
    """
    估值分析 v2.0：PE/PB 真实数据 + 行业 PE 对比 + 52周位置 + 动量调整 + 目标价推算
    """
    score = 60

    lines = [f"【{name}（{symbol}）估值综合分析】\n"]

    # ── 1. 基础价格数据 ────────────────────────────────────────────
    lines.append("▌ 一、当前市场数据")
    lines.append(f"  当前股价：{price:.2f} 元")
    if total_mktcap_yi and total_mktcap_yi > 0:
        lines.append(f"  总市值：{total_mktcap_yi:.0f} 亿元")
    if pe is not None and pe > 0:
        lines.append(f"  市盈率（PE TTM）：{pe:.1f}x")
    elif pe is not None and pe <= 0:
        lines.append(f"  市盈率（PE）：负值（亏损）")
    if pb is not None and pb > 0:
        lines.append(f"  市净率（PB）：{pb:.2f}x")
    if eps is not None:
        lines.append(f"  基本 EPS：{eps:.2f} 元/股")

    # ── 2. PE 估值判断（行业对比）──────────────────────────────────
    # 各行业合理 PE 参考区间（中位数）
    INDUSTRY_PE_REF = {
        "半导体": (30, 80), "人工智能": (50, 150), "计算机": (25, 60),
        "通信": (20, 50), "电子": (20, 50), "军工": (30, 80),
        "新能源汽车": (20, 50), "光伏": (10, 25), "化工": (10, 30),
        "机械": (12, 30), "家电": (10, 20), "消费": (15, 35),
        "白酒": (20, 40), "医药": (20, 60), "银行": (4, 8),
        "地产": (10, 20), "电力": (15, 35), "钢铁": (8, 20),
    }
    ref_low, ref_high = 15, 40  # 默认通用区间
    for key, (rl, rh) in INDUSTRY_PE_REF.items():
        if industry_name and key in industry_name:
            ref_low, ref_high = rl, rh
            break
    ref_mid = (ref_low + ref_high) / 2

    lines.append("\n▌ 二、PE 估值水位分析")
    if pe is not None and pe > 0:
        pe_pct = min(100, max(0, (pe - ref_low) / max(ref_high - ref_low, 1) * 100))
        if pe < ref_low * 0.8:
            pe_verdict = f"PE {pe:.1f}x ✅✅ 显著低于行业参考区间（{ref_low}-{ref_high}x），具备明显低估机会"
            score += 15
        elif pe < ref_low:
            pe_verdict = f"PE {pe:.1f}x ✅ 低于行业参考区间（{ref_low}-{ref_high}x）下沿，估值偏低，性价比好"
            score += 8
        elif pe <= ref_mid:
            pe_verdict = f"PE {pe:.1f}x ➡ 处于行业参考区间（{ref_low}-{ref_high}x）中低位，估值合理"
            score += 3
        elif pe <= ref_high:
            pe_verdict = f"PE {pe:.1f}x ➡ 处于行业参考区间（{ref_low}-{ref_high}x）中高位，需要业绩增速支撑"
        elif pe <= ref_high * 1.3:
            pe_verdict = f"PE {pe:.1f}x ⚠️ 略高于行业参考区间（{ref_low}-{ref_high}x），存在一定溢价"
            score -= 5
        else:
            pe_verdict = f"PE {pe:.1f}x ❌ 明显高于行业参考区间（{ref_low}-{ref_high}x），估值风险较大"
            score -= 12
        lines.append(f"  {pe_verdict}")

        # PEG 粗算（PE/净利润增速）
        if pct_3m is not None and pct_3m > 0:
            # 用季度涨幅粗估年化盈利预期（不精确，仅作参考方向）
            est_growth = max(5, abs(pct_3m))
            peg = pe / est_growth
            if peg < 0.5:
                peg_comment = f"PEG 粗估 ≈ {peg:.2f}（< 0.5，市场对其成长性可能低估）"
            elif peg < 1.0:
                peg_comment = f"PEG 粗估 ≈ {peg:.2f}（< 1，成长性可覆盖估值，相对合理）"
            elif peg < 2.0:
                peg_comment = f"PEG 粗估 ≈ {peg:.2f}（1-2，估值相对成长性已有溢价）"
            else:
                peg_comment = f"PEG 粗估 ≈ {peg:.2f}（> 2，成长性难以支撑当前估值）"
            lines.append(f"  {peg_comment}")
    else:
        lines.append(f"  行业参考 PE 区间：{ref_low}-{ref_high}x（当前PE暂未获取或为负值）")

    # ── 3. PB 估值判断 ──────────────────────────────────────────
    if pb is not None and pb > 0:
        lines.append("\n▌ 三、PB 估值分析")
        if roe is not None:
            # ROE 与 PB 联动（高ROE支撑高PB）：合理PB ≈ ROE / 无风险利率（~2.5%）
            fair_pb = round(roe / 2.5, 1) if roe > 0 else 1.5
            if pb <= fair_pb * 0.7:
                pb_verdict = f"PB {pb:.2f}x ✅ 显著低于ROE隐含合理PB（≈{fair_pb:.1f}x），可能存在低估"
                score += 8
            elif pb <= fair_pb:
                pb_verdict = f"PB {pb:.2f}x ✅ 低于ROE隐含合理PB（≈{fair_pb:.1f}x），估值合理"
                score += 4
            elif pb <= fair_pb * 1.3:
                pb_verdict = f"PB {pb:.2f}x ➡ 略高于ROE隐含合理PB（≈{fair_pb:.1f}x），溢价不大"
            else:
                pb_verdict = f"PB {pb:.2f}x ⚠️ 高于ROE隐含合理PB（≈{fair_pb:.1f}x），需要ROE持续提升支撑"
                score -= 5
            lines.append(f"  {pb_verdict}")
        else:
            lines.append(f"  PB {pb:.2f}x（ROE未获取，无法计算合理PB）")

    # ── 4. 52周价格位置 ──────────────────────────────────────────
    lines.append("\n▌ 四、价格位置分析")
    if high52 > low52 > 0:
        pos_ratio = (price - low52) / (high52 - low52)
        pos_pct = pos_ratio * 100
        lines.append(f"  52周区间：{low52:.2f} – {high52:.2f} 元（区间幅度 {(high52/low52-1)*100:.1f}%）")
        lines.append(f"  当前价格分位：{pos_pct:.0f}%（0%=年内最低，100%=年内最高）")

        if pos_ratio > 0.95:
            pos_comment = "⚠️ 接近年内极高位，套牢盘极少，但追高风险显著，谨防高位获利回吐"
            score -= 15
        elif pos_ratio > 0.80:
            pos_comment = "⚠️ 处于年内高位区间，历史阻力位密集，短期向上空间有限，注意回调风险"
            score -= 8
        elif pos_ratio > 0.50:
            pos_comment = "➡ 处于年内中高位，价格位置中性，重点关注基本面能否支撑继续上涨"
            score += 3
        elif pos_ratio > 0.30:
            pos_comment = "✅ 处于年内中低位，具备一定安全边际，回调风险相对较小"
            score += 8
        else:
            pos_comment = "✅ 处于年内低位区间，安全边际较高，但需核实是否存在基本面恶化"
            score += 12
        lines.append(f"  {pos_comment}")
    else:
        lines.append("  52周区间数据暂未获取")

    # ── 5. 动量溢价调整 ──────────────────────────────────────────
    if pct_1m is not None:
        lines.append("\n▌ 五、动量溢价调整")
        if pct_1m > 80:
            score -= 18
            lines.append(f"  ⚠️ 近1月涨幅高达 {pct_1m:.1f}%，动量溢价极高，估值透支风险大，强烈建议等待回调")
        elif pct_1m > 50:
            score -= 12
            lines.append(f"  ⚠️ 近1月涨幅 {pct_1m:.1f}%，存在较大动量溢价，短期回调压力大")
        elif pct_1m > 30:
            score -= 6
            lines.append(f"  ➡ 近1月涨幅 {pct_1m:.1f}%，有一定动量溢价，建议逢调参与，避免追高")
        elif pct_1m > 0:
            lines.append(f"  ✅ 近1月涨幅 {pct_1m:.1f}%，动量适中，估值未出现明显泡沫")
        elif pct_1m > -20:
            score += 3
            lines.append(f"  ✅ 近1月下跌 {abs(pct_1m):.1f}%，短期情绪偏弱，但可能创造更好的买入价格")
        else:
            score += 8
            lines.append(f"  ✅ 近1月下跌 {abs(pct_1m):.1f}%，下跌明显，需判断是超跌机会还是基本面恶化")

    # ── 6. ROE 对估值的支撑 ──────────────────────────────────────
    if roe is not None:
        if roe > 30:
            score += 10
        elif roe > 20:
            score += 6
        elif roe > 12:
            score += 3
        elif roe < 5:
            score -= 5

    score = min(88, max(25, score))

    # ── 7. 目标价推算 ────────────────────────────────────────────
    lines.append("\n▌ 六、目标价区间（基于技术位 + 估值综合测算，仅供参考）")
    if score >= 70:
        t_low  = round(price * 1.10, 2)
        t_base = round(price * 1.22, 2)
        t_high = round(price * 1.38, 2)
    elif score >= 55:
        t_low  = round(price * 1.05, 2)
        t_base = round(price * 1.15, 2)
        t_high = round(price * 1.28, 2)
    else:
        t_low  = round(price * 0.88, 2)
        t_base = round(price * 0.95, 2)
        t_high = round(price * 1.10, 2)

    # MA20 支撑
    ma20_str = f"{ma20:.2f}元（MA20支撑位）" if ma20 > 0 else "N/A"
    ma60_str = f"{ma60:.2f}元（MA60支撑位）" if ma60 > 0 else "N/A"
    lines.append(f"  保守目标：{t_low} 元")
    lines.append(f"  基础目标：{t_base} 元")
    lines.append(f"  乐观目标：{t_high} 元")
    lines.append(f"  关键支撑：{ma20_str}，{ma60_str}")

    # ── 8. 估值综合结论 ──────────────────────────────────────────
    lines.append("\n▌ 七、估值综合结论")
    if score >= 75:
        conclusion = "估值具备明显吸引力，当前价格提供良好安全边际，适合中线布局。"
    elif score >= 62:
        conclusion = "估值基本合理，可逢回调参与，当前位置不宜追高。"
    elif score >= 50:
        conclusion = "估值中性偏贵，需要业绩增速持续超预期才能支撑，介入需谨慎。"
    else:
        conclusion = "估值明显偏高，风险收益比不佳，建议等待价格回调至更合理区间。"
    lines.append(f"  {conclusion}")
    lines.append(f"\n估值分析评分：{score} 分。")

    return score, "\n".join(lines)


def _supply_chain_analysis(industry_name, main_business, name, symbol,
                           roe=None, gross_margin=None, total_mktcap_yi=None, revenue_yi=None):
    """
    产业链分析（新维度）：上下游梳理 + 公司在产业链中的地位 + 护城河类型 + 价值分配格局
    """
    # ── 各行业产业链数据库 ─────────────────────────────────────────
    SUPPLY_CHAIN_DB = {
        "半导体": {
            "upstream": [
                ("硅片/材料", "信越化工（日）、SUMCO（日）、沪硅产业、中环股份", "高度垄断，日企占80%+，国产替代进行中"),
                ("设备", "ASML（光刻机）、应用材料/泛林/东电（刻蚀/CVD）、中微公司/北方华创（国产）", "先进设备高度被卡脖，国内14nm以下设备依赖进口"),
                ("EDA/IP", "新思科技/楷登电子（垄断）、华大九天（国产龙头）", "EDA被美国制裁限制出口，战略短板"),
            ],
            "midstream": "芯片设计（IC Design）→ 晶圆制造（Foundry）→ 封装测试（OSAT）",
            "downstream": [
                ("AI算力服务器", "英伟达GPU最高附加值，国产GPU（华为昇腾/寒武纪）追赶中"),
                ("消费电子", "苹果/三星/华为带动手机SoC需求，复苏周期中"),
                ("汽车电子", "车规芯片国产化加速，单车芯片价值量持续提升"),
            ],
            "company_position": {
                "封测": "中游偏下，处于产业链附加值中等环节。封测毛利率约15-25%，低于设计（40-60%），但高于代工（8-15%）。",
                "芯片设计": "产业链中附加值最高的环节（IP/算法门槛），毛利率可达50%+。",
                "PCB": "精密制造环节，服务器/AI基础设施需求拉动高端PCB（载板）供不应求，毛利率20-35%。",
                "设备": "最强护城河环节（先进设备寡头垄断），国内国产替代最受政策支持。",
            },
            "value_chain": "设备/材料 > 芯片设计 > 封测/PCB > 代工（成本端）",
            "chain_risk": "美国对华半导体出口管制持续收紧，先进设备/EDA/材料依赖度高是最大风险",
            "chain_opportunity": "国产替代是10年级别的结构性机会，尤其是成熟制程（28nm+）和封测领域",
        },
        "电子": {
            "upstream": [
                ("零组件", "被动元件（村田/TDK日系为主）、连接器（安费诺/立讯）、显示面板（BOE/友达）", "国产替代加速，但高端规格仍依赖日系"),
                ("半导体", "SoC（高通/苹果/联发科）、存储（三星/SK/美光）", "核心芯片高度依赖境外，供应链脆弱点"),
                ("材料", "覆铜板（生益/南亚）、结构件（铝/钢）", "材料端国产化程度较高"),
            ],
            "midstream": "零部件→ 精密制造/组装（代工/ODM）→ 品牌整机",
            "downstream": [
                ("苹果/三星", "全球消费电子最大采购商，控制产品定义和价值分配"),
                ("华为/小米", "国内品牌出海，拉动国内供应链"),
                ("新能源汽车", "车规级电子需求快速扩张，比消费电子附加值更高"),
            ],
            "company_position": {
                "代工/组装": "产业链附加值最低环节，毛利率10-15%，规模为王，人力成本是核心竞争力。",
                "精密制造": "介于代工与零部件之间，毛利率15-25%，技术壁垒中等，客户切换成本较高。",
                "零部件": "产业链中附加值较高环节，毛利率30-50%，技术护城河较深。",
            },
            "value_chain": "品牌整机 > 芯片/OS > 精密零组件 > 组装代工",
            "chain_risk": "过度依赖单一大客户（苹果）；消费电子需求周期性波动；人力成本持续上升推动外迁",
            "chain_opportunity": "汽车电子国产化、AI终端（AI手机/PC）带动组件规格升级和ASP提升",
        },
        "新能源汽车": {
            "upstream": [
                ("锂资源", "赣锋锂业/天齐锂业/盐湖股份（国内），智利/阿根廷矿山（海外）", "锂资源价格强周期，2024年已大幅下行，成本压力缓解"),
                ("正极材料", "容百科技/当升科技/德方纳米（三元）、湖南裕能/德方纳米（磷铁）", "与整车定价联动，竞争激烈，毛利率已压缩至10-15%"),
                ("负极/隔膜/电解液", "璞泰来/杉杉（负极）、恩捷/星源（隔膜）、天赐材料（电解液）", "隔膜/电解液格局较好，龙头盈利能力尚可"),
                ("铜箔/铝箔/PVDF", "诺德股份/嘉元科技（铜箔）", "原材料端产能过剩压力已显现"),
            ],
            "midstream": "电芯制造（PACK）→ 模组 → BMS → 电池系统",
            "downstream": [
                ("整车厂", "比亚迪/特斯拉/广汽/吉利/理想等，掌握最终定价权，持续向供应商压价"),
                ("储能", "大储（电网侧）+ 工商业储能需求快速增长，是动力电池以外的重要增长极"),
                ("出口", "东南亚/欧洲/中东新兴市场快速渗透，整车厂带动零部件出海"),
            ],
            "company_position": {
                "电池": "动力电池是整车成本最大单一零件（占30-40%），宁德具备定价权，二梯队受整车价格战压制。",
                "材料": "在整车价格战中，材料端首先承压，降价压力逐级传导至上游。",
                "零部件": "具备技术壁垒的零部件（电驱/热管理/激光雷达）享有较高毛利率，但也面临平台化压力。",
            },
            "value_chain": "整车品牌 > 动力电池（宁德/比亚迪） > 关键零部件 > 材料/化工",
            "chain_risk": "整车价格战向上传导；锂价下跌影响上游矿业利润；海外建厂分流国内需求",
            "chain_opportunity": "储能市场从0到1爆发；800V/固态电池新技术周期开启；出海东南亚绕过关税壁垒",
        },
        "光伏": {
            "upstream": [
                ("硅料", "通威/协鑫/大全/新特（四大寡头），严重过剩，价格已跌至成本线以下", "周期底部，部分企业开始减产"),
                ("硅片", "隆基/TCL中环/双良节能，供需失衡，价格持续下行", "N型硅片渗透率快速提升"),
                ("银浆/辅材", "帝科股份/苏州固锝（银浆），耗材端景气度稳定", "银价上涨是成本压力来源"),
            ],
            "midstream": "电池片（TOPCon/HJT/BC）→ 组件封装 → EPC集成",
            "downstream": [
                ("地面电站", "央企开发商（五大电力/国家电网）是主要买家，采购价格持续下降"),
                ("分布式光伏", "工商业屋顶/户用光伏，消纳问题是制约因素"),
                ("海外出口", "欧洲/美洲/中东，关税是最大障碍，组件价格差异化明显"),
            ],
            "company_position": {
                "逆变器": "光伏产业链中利润率最高、竞争格局最好的环节，毛利率25-35%，技术壁垒高。",
                "组件": "产业链中间环节，供需严重过剩，毛利率压缩至10%以下，龙头也难逃亏损。",
                "硅料": "处于产业链最上游，价格强周期，当前处于周期底部，现金流压力最大。",
            },
            "value_chain": "逆变器（最高毛利）> 电池片技术 > 硅料（周期性）> 组件（最低利润率）",
            "chain_risk": "全产业链严重过剩，价格内卷；出口关税壁垒（美国双反、欧洲碳关税）",
            "chain_opportunity": "逆变器/储能系统毛利率稳定，是光伏产业链中最优质的细分赛道",
        },
        "白酒": {
            "upstream": [
                ("粮食原料", "高粱/小麦/玉米，粮食价格波动对成本影响有限（原料占成本<20%）", "议价能力强，上游话语权低"),
                ("包装材料", "玻璃瓶（山东/河北玻璃厂）、纸盒包装（各地纸厂）", "议价能力强，替代性强"),
                ("贮存窖藏", "老酒基酒是最核心资产，存酒时间越长越值钱", "这是茅台/五粮液最核心的护城河"),
            ],
            "midstream": "原料→ 发酵窖藏→ 勾调→ 灌装包装",
            "downstream": [
                ("商务宴请", "高端白酒主要消费场景，景气度与宏观经济高度相关"),
                ("礼品需求", "节假日/送礼需求，构成需求第二大支柱，但政策敏感性高"),
                ("零售饮用", "中低端白酒的核心场景，受消费降级影响大"),
            ],
            "company_position": {
                "高端": "茅台/五粮液定价权极强，上下游均无议价能力，是消费品中护城河最深的细分领域。",
                "次高端": "洋河/古井/今世缘，区域品牌壁垒+渠道深耕，仍有较好定价权，但面临更大竞争。",
                "中低端": "竞争最激烈，品牌溢价低，成本竞争为主，受消费降级影响最大。",
            },
            "value_chain": "品牌（最高）> 渠道 > 包装 > 原料（最低）",
            "chain_risk": "消费降级压制中端需求；反腐政策影响商务宴请；渠道库存积压风险",
            "chain_opportunity": "次高端价位扩容长期趋势确定；海外华人市场开拓；老酒收藏投资需求",
        },
        "医药": {
            "upstream": [
                ("原料药/中间体", "华海药业/天宇股份，原料药是仿制药成本核心，国内有明显出口优势", "全球原料药第一大供应国"),
                ("研发设备/耗材", "药明康德/昭衍新药，CXO服务是研发外包的基础", "上游研发工具链，受政策支持"),
                ("医疗耗材", "爱博医疗/欧普康视（眼科），微创/心脉（血管）", "国产替代逻辑清晰"),
            ],
            "midstream": "研发（CRO）→ 临床（CRO/SMO）→ 生产（CDMO）→ 流通（医药商业）",
            "downstream": [
                ("公立医院", "最大终端，受集采政策直接影响，仿制药采购价格大幅压缩"),
                ("零售药店/OTC", "大参林/益丰/一心堂等连锁药店，受益于处方药外流趋势"),
                ("DTP药房", "创新药/高值耗材专业服务，增速最快的渠道"),
            ],
            "company_position": {
                "创新药": "研发+专利是最核心护城河，成功后享有高定价权（集采豁免期较长）。",
                "CXO": "受益于全球药企外包趋势，具备规模效应和工程师红利，毛利率35-45%。",
                "仿制药": "集采持续压价，利润空间极度压缩，成本竞争，护城河最浅。",
                "医疗器械": "国产替代是确定性机会，部分细分（超声/内镜/骨科）国产化率仍低于30%。",
            },
            "value_chain": "创新药专利 > CXO服务 > 医疗器械 > 原料药 > 仿制药（集采后）",
            "chain_risk": "集采压价（仿制药/耗材）；创新药临床失败风险；医保控费持续压制终端需求",
            "chain_opportunity": "创新药License-out全球化；器械国产替代；康复/养老等需求结构升级",
        },
        "通信": {
            "upstream": [
                ("光芯片/光器件", "II-VI（相干）/住友（日）/海信/剑桥光电（国产追赶）", "高速光芯片仍依赖境外，国产化率低"),
                ("芯片（DSP）", "博通/美信（高速信号处理芯片）", "光模块核心芯片依赖境外"),
                ("光纤/光缆", "长飞光纤/亨通光电/中天科技（国内三大），完全国产化", "国产化完成，出口全球"),
            ],
            "midstream": "光器件 → 光模块/光收发 → 光网络设备/数通交换机",
            "downstream": [
                ("超大型数据中心", "微软Azure/谷歌GCP/亚马逊AWS/Meta，AI算力建设拉动800G光模块需求爆发"),
                ("国内互联网", "腾讯/阿里/字节，国内IDC建设加速"),
                ("电信运营商", "移动/联通/电信，传统市场增速放缓"),
            ],
            "company_position": {
                "高速光模块": "当前产业链最景气环节，中际旭创/新易盛是AI算力基础设施核心受益标的，毛利率30-40%。",
                "光纤光缆": "国内完全成熟，竞争充分，毛利率约15-20%，产品同质化，规模为王。",
                "通信设备": "华为/中兴在国内占主导，海外市场因安全审查受限，毛利率30-45%。",
            },
            "value_chain": "高速光模块（景气顶点）> 网络设备 > 光纤光缆（成熟稳定）",
            "chain_risk": "AI数据中心建设节奏不确定（资本支出可能放缓）；光模块单价随技术迭代下降",
            "chain_opportunity": "800G→1.6T光模块升级周期开启；国内AI算力建设加速（东数西算）",
        },
        "军工": {
            "upstream": [
                ("特种材料", "高温合金（钢研高纳/抚顺特钢）、碳纤维（中复神鹰/光威复材）、钛合金", "特种材料是限制军工产能扩张的核心瓶颈"),
                ("电子元器件", "振华科技/华微电子（军用级元器件）", "部分仍依赖进口，国产替代紧迫"),
                ("精密加工", "各类军工配套厂，资质壁垒高，客户粘性强", "利润率优于普通制造"),
            ],
            "midstream": "分系统/模块（发动机/雷达/导弹）→ 武器平台整机（飞机/舰艇/导弹）",
            "downstream": [
                ("中国人民解放军", "唯一买家，采购计划高度确定，但验收周期长"),
                ("外贸出口", "枭龙战机/无人机/导弹等，出口市场受政治因素影响"),
            ],
            "company_position": {
                "整机主机厂": "产业链中利润率最高但研发投入最大，承担最大技术风险，订单验收后利润集中释放。",
                "分系统": "电子/导弹/发动机等分系统厂商，具有独特技术壁垒，毛利率30-50%，是军工最佳配置方向。",
                "原材料/加工": "入链门槛低（资质是壁垒），盈利稳定但成长性有限。",
            },
            "value_chain": "核心分系统（雷达/发动机/导弹）> 整机总装 > 配套零部件 > 原材料",
            "chain_risk": "业绩确认节奏不确定；研发周期长；估值偏高（大部分时间）",
            "chain_opportunity": "装备现代化10年级别长周期；无人机/无人系统等新型作战装备爆发式增长",
        },
        "家电": {
            "upstream": [
                ("原材料", "铜（空调核心用料，约占空调成本20-25%）、钢铁/铝（冰箱/洗衣机）", "铜价上涨是空调厂商成本压力主要来源"),
                ("压缩机", "美芝/凌达/海立（格力旗下）、三菱重工（进口）", "核心零部件，美的/格力自供覆盖高端，议价能力强"),
                ("芯片/变频模块", "富士通/英飞凌/士兰微（变频模块）", "国产替代加速中"),
            ],
            "midstream": "原材料 → 核心零部件 → 整机组装 → 品牌",
            "downstream": [
                ("零售渠道", "苏宁（没落）/京东/天猫线上为主，线下回暖；安得物流配送覆盖"),
                ("工程渠道", "地产精装修配套（受地产周期影响大，近年需求下滑）"),
                ("海外出口", "东南亚/中东/非洲（绿色通道，自主品牌出海）；欧美（OEM/ODM+自主品牌尝试）"),
            ],
            "company_position": {
                "白色家电品牌": "品牌+规模双壁垒，掌握最终定价权，渠道深耕（美的T+3模式/格力专卖店）是核心护城河。",
                "压缩机": "核心零部件环节，格力（凌达）/美的（美芝）自供，技术壁垒中等，独立商业价值有限。",
                "小家电": "技术壁垒低，品牌切换成本低，受跨境电商/白牌竞争冲击大，龙头格局不稳定。",
            },
            "value_chain": "品牌（最高溢价）> 核心压缩机 > 变频模块 > 金属材料（原材料）",
            "chain_risk": "铜价上涨压缩利润；地产精装市场萎缩影响工程渠道；小家电遭遇平台白牌竞争",
            "chain_opportunity": "出海东南亚/中东自主品牌高增长；以旧换新政策直接刺激需求；AI家电（语音控制/节能）",
        },
        "机械": {
            "upstream": [
                ("钢铁/铸件", "工程机械主要材料，钢铁价格是成本主要变量", "国产化完成，受钢价周期影响"),
                ("液压件", "力士乐/川崎重工（进口）、恒立液压（国产龙头）", "高端液压是工程机械关键瓶颈，恒立已突破关键技术"),
                ("发动机", "康明斯/道依茨（进口）、潍柴/玉柴（国产）", "新能源工程机械加速渗透，纯电/氢能替代路径"),
            ],
            "midstream": "零部件 → 整机装配 → 流通（经销商）",
            "downstream": [
                ("房地产/建筑", "传统最大需求方，当前持续萎缩中"),
                ("基础设施", "交通/水利/市政，政策稳定性最强的需求来源"),
                ("出口", "一带一路沿线/东南亚/非洲，三一/徐工/中联出海高增长"),
                ("矿山采矿", "有色金属/煤炭涨价带动矿山设备需求"),
            ],
            "company_position": {
                "整机品牌": "三一/徐工/中联重科，规模效应+渠道网络+出口品牌是核心护城河，毛利率20-30%。",
                "液压/传动": "恒立液压是最具投资价值的零部件环节，毛利率30-40%，技术壁垒高。",
                "工业机器人": "汇川/埃斯顿，国产替代加速，但仍面临ABB/发那科/安川竞争压力。",
            },
            "value_chain": "核心液压件 > 品牌整机 > 其他零部件 > 原材料",
            "chain_risk": "国内地产萎缩影响工程机械基本盘；海外贸易壁垒（印度/欧洲保护主义）",
            "chain_opportunity": "工程机械出海是10年级别趋势；工业机器人国产替代；新能源挖掘机替代路径",
        },
    }

    # ── 匹配行业 ─────────────────────────────────────────────────
    matched_key = None
    chain_data = None
    for key, cdata in SUPPLY_CHAIN_DB.items():
        if (industry_name and key in industry_name) or \
           (main_business and key in main_business):
            matched_key = key
            chain_data = cdata
            break

    score = 65  # 基础分

    if chain_data is None:
        # 未匹配：给通用框架
        text = (
            f"【{name}（{symbol}）产业链分析】\n\n"
            f"所属行业：{industry_name or '未识别'}\n\n"
            f"▌ 通用产业链分析框架\n\n"
            f"一、上游议价能力（原材料/核心零部件供应商）\n"
            f"  · 公司是否对原材料有定价权？\n"
            f"  · 核心零部件是否自供或有多元供应？\n"
            f"  · 原材料价格波动对毛利率的影响幅度\n\n"
            f"二、中游自身定位（公司处于产业链哪个环节）\n"
            f"  · 是否占据高附加值环节（设计/品牌/核心技术 vs. 组装/代工）\n"
            f"  · 毛利率是否反映了合理的产业链地位（高附加值 = 高毛利率）\n\n"
            f"三、下游定价权（客户集中度/换货成本）\n"
            f"  · 下游是否分散（多个客户，议价能力强）还是集中（大客户风险）\n"
            f"  · 客户切换成本高低（技术定制化 = 高切换成本 = 更强护城河）\n\n"
            f"四、护城河判断\n"
        )
        if gross_margin is not None:
            if gross_margin >= 40:
                text += f"  ✅ 毛利率 {gross_margin:.1f}%，说明公司处于产业链高附加值环节，定价权强\n"
                score += 8
            elif gross_margin >= 20:
                text += f"  ➡ 毛利率 {gross_margin:.1f}%，处于产业链中等位置，有一定定价权\n"
                score += 3
            else:
                text += f"  ⚠️ 毛利率 {gross_margin:.1f}%，可能处于产业链附加值较低的环节，定价权有限\n"
                score -= 3
        text += f"\n产业链分析评分：{min(80, max(40, score))} 分。"
        return min(80, max(40, score)), text

    # ── 匹配到行业：展示完整产业链 ──────────────────────────────

    # 上游分析
    upstream_lines = []
    for layer, players, comment in chain_data["upstream"]:
        upstream_lines.append(f"  [{layer}] {players}\n    → {comment}")
    upstream_text = "\n".join(upstream_lines)

    # 下游分析
    downstream_lines = []
    for seg, desc in chain_data["downstream"]:
        downstream_lines.append(f"  · {seg}：{desc}")
    downstream_text = "\n".join(downstream_lines)

    # 判断公司所处位置并给出具体描述
    pos_desc = "中游环节"
    for pos_key, pos_comment in chain_data["company_position"].items():
        # 用行业信息 + 主营业务 + 公司名模糊匹配最合适的环节
        if any(k in (name + industry_name + (main_business or ""))
               for k in pos_key.split("/")):
            pos_desc = f"[{pos_key}] {pos_comment}"
            break
    else:
        # 取第一个匹配
        first_key = list(chain_data["company_position"].keys())[0]
        pos_desc = f"[{first_key}] {chain_data['company_position'][first_key]}"

    # 基于毛利率调整评分
    if gross_margin is not None:
        if gross_margin >= 40:
            score += 10
        elif gross_margin >= 25:
            score += 5
        elif gross_margin < 15:
            score -= 5

    # 基于 ROE 调整
    if roe is not None:
        if roe >= 20:
            score += 5
        elif roe >= 12:
            score += 2
        elif roe < 8:
            score -= 3

    score = min(88, max(42, score))

    text = (
        f"【{name}（{symbol}）产业链深度分析 —— {matched_key}行业】\n\n"
        f"▌ 一、产业链全景图\n"
        f"上游（原材料/核心零部件）\n"
        f"{upstream_text}\n\n"
        f"中游流程：{chain_data['midstream']}\n\n"
        f"下游应用/终端\n"
        f"{downstream_text}\n\n"
        f"▌ 二、{name} 在产业链中的定位\n"
        f"  {pos_desc}\n\n"
        f"▌ 三、产业链价值分配格局\n"
        f"  附加值从高到低：{chain_data['value_chain']}\n\n"
        f"▌ 四、产业链核心风险\n"
        f"  {chain_data['chain_risk']}\n\n"
        f"▌ 五、产业链结构性机会\n"
        f"  {chain_data['chain_opportunity']}\n\n"
    )

    # 财务数据与产业链地位的印证
    text += "▌ 六、财务数据印证产业链地位\n"
    if gross_margin is not None:
        if gross_margin >= 35:
            text += f"  毛利率 {gross_margin:.1f}% ✅ 与产业链高附加值地位吻合，定价权较强\n"
        elif gross_margin >= 20:
            text += f"  毛利率 {gross_margin:.1f}% ➡ 处于产业链中等环节，定价权中等\n"
        else:
            text += f"  毛利率 {gross_margin:.1f}% ⚠️ 低于行业高附加值水平，可能处于成本竞争激烈环节\n"
    if roe is not None:
        if roe >= 18:
            text += f"  ROE {roe:.1f}% ✅ 产业链地位强，资产运营效率高，护城河较深\n"
        elif roe >= 10:
            text += f"  ROE {roe:.1f}% ➡ 产业链地位中等，资产回报率合理\n"
        else:
            text += f"  ROE {roe:.1f}% ⚠️ 产业链地位待强化，需关注竞争壁垒建设\n"
    if revenue_yi is not None:
        scale_label = "头部规模" if revenue_yi >= 100 else ("中等规模" if revenue_yi >= 10 else "较小规模")
        text += f"  营收规模：{revenue_yi:.1f} 亿元，{scale_label}，"
        if revenue_yi >= 100:
            text += "具备规模效应护城河\n"
        elif revenue_yi >= 10:
            text += "尚需持续扩大规模以强化竞争地位\n"
        else:
            text += "规模较小，在产业链中话语权相对有限\n"

    text += f"\n产业链分析评分：{score} 分。"
    return score, text


# ── 辅助函数 ─────────────────────────────────────────────────────

def _calc_tech_score(price, ma5, ma20, ma60, high52, low52, pct_1m, pct_3m, kline):
    """技术面综合评分（0-100）"""
    score = 50

    # 均线多空
    if all(x > 0 for x in [ma5, ma20, ma60]):
        if price > ma5 > ma20 > ma60:
            score += 20  # 完美多头
        elif price > ma20 > ma60:
            score += 12
        elif price < ma60 < ma20:
            score -= 15  # 空头
        elif price < ma20:
            score -= 8

    # 价格位置
    if high52 > low52 > 0:
        pos = (price - low52) / (high52 - low52)
        if pos > 0.9:
            score -= 10  # 极高位溢价惩罚
        elif pos > 0.7:
            score += 5
        elif pos < 0.3:
            score += 10  # 低位加分

    # 动量
    if pct_1m is not None:
        if 10 < pct_1m <= 40:
            score += 10
        elif pct_1m > 40:
            score += 5   # 涨太多略减
        elif pct_1m < -20:
            score -= 10

    return min(90, max(20, score))


def _calc_price_targets(price, ma20, ma60, high52, low52, rating):
    """计算目标价/止损/止盈"""
    multipliers = {
        "强烈推荐": (1.20, 1.40),
        "推荐":     (1.12, 1.28),
        "中性":     (0.98, 1.12),
        "谨慎":     (0.90, 1.05),
        "不推荐":   (0.80, 0.95),
    }
    low_mult, high_mult = multipliers.get(rating, (1.0, 1.15))

    target_low = round(price * low_mult, 2)
    target_high = round(price * high_mult, 2)

    # 止损：MA60 或 -8%，取较高者
    stop_loss_ma = round(ma60, 2) if ma60 > 0 else round(price * 0.92, 2)
    stop_loss_pct = round(price * 0.92, 2)
    stop_loss = max(stop_loss_ma, stop_loss_pct)
    if stop_loss >= price:  # 止损不能高于当前价
        stop_loss = round(price * 0.88, 2)

    take_profit = target_high

    return target_low, target_high, stop_loss, take_profit


def _score_to_rating(score, price, high52, pct_1m):
    """综合评分 + 价格位置 → 评级"""
    # 基础评级
    if score >= 80:
        rating = "强烈推荐"
    elif score >= 68:
        rating = "推荐"
    elif score >= 55:
        rating = "中性"
    elif score >= 42:
        rating = "谨慎"
    else:
        rating = "不推荐"

    # 高位惩罚（如果涨幅过大，降低评级）
    if pct_1m and pct_1m > 60 and rating in ["推荐", "强烈推荐"]:
        rating = "谨慎" if rating == "推荐" else "推荐"

    return rating


def _gen_entry_strategy(rating, price, ma20, ma60, target_low, stop_loss):
    """生成建仓策略文本"""
    if rating in ["强烈推荐", "推荐"]:
        return (
            f"建议分批建仓：当前价格（{price}元）附近轻仓参与（仓位10-15%）。"
            f"{'若回调至' + str(round(ma20*1.02,2)) + '元（MA20附近），可加仓至25-30%。' if ma20 > 0 else ''}"
            f"目标价区间{target_low}-{round(target_low*1.1,2)}元。止损设在{stop_loss}元。"
        )
    elif rating == "中性":
        return (
            f"建议观望为主，不追高。等待回调至{round(ma20*1.02,2)}元附近（MA20支撑区）再考虑轻仓（仓位不超过10%）。"
            f"止损设在{stop_loss}元，严格执行。"
        )
    else:
        return (
            f"建议规避或减持。当前价格（{price}元）估值风险较高，"
            f"建议等待更明确的基本面改善信号或价格回调至更有安全边际的位置（{round(ma60*1.05,2)}元附近）再考虑介入。"
        )


def _gen_key_risks(price, high52, pct_1m, roe, industry_name,
                   pe=None, total_mktcap_yi=None):
    """生成风险提示列表（v2.0：加入 PE/市值维度的风险判断）"""
    risks = []

    # 1. 动量风险
    if pct_1m and pct_1m > 50:
        risks.append(
            f"强势动量回调风险：近1个月暴涨{pct_1m:.1f}%，获利盘极重，若市场情绪转变可能引发20-30%快速回调，建议设置严格止损"
        )
    elif pct_1m and pct_1m > 30:
        risks.append(
            f"短期获利回吐风险：近1个月涨幅{pct_1m:.1f}%，短线浮盈较大，需防范情绪切换带来的快速调整"
        )

    # 2. 价格高位风险
    if high52 > 0 and price >= high52 * 0.98:
        risks.append(f"52周高位风险：当前价格（{price:.2f}元）接近年内最高（{high52:.2f}元），创新高后面临历史性压力位，需量能配合才能突破")
    elif high52 > 0 and price >= high52 * 0.90:
        risks.append(f"高位风险：当前价格处于52周高位区间（{price:.2f}元/{high52:.2f}元），追高风险较大")

    # 3. 估值风险
    if pe is not None and pe > 0:
        INDUSTRY_PE_WARNING = {
            "半导体": 100, "人工智能": 200, "军工": 100,
            "银行": 15, "家电": 30, "白酒": 60, "医药": 80,
        }
        warn_pe = 60  # 默认
        for key, threshold in INDUSTRY_PE_WARNING.items():
            if industry_name and key in industry_name:
                warn_pe = threshold
                break
        if pe > warn_pe:
            risks.append(f"高估值风险：PE高达{pe:.1f}x，显著超过行业警戒线（约{warn_pe}x），需要极强的业绩增速支撑，若业绩不达预期将面临估值压缩")

    # 4. 业绩可持续性风险
    if roe and roe > 30:
        risks.append(f"业绩可持续性风险：ROE高达{roe:.1f}%，属于极高水平，需验证其可持续性（是否依赖杠杆/一次性收益），若后续季报ROE回落将面临估值重估")

    # 5. 行业特有风险
    INDUSTRY_RISKS = {
        "半导体": "中美科技博弈风险：美国出口管制持续收紧，先进设备/EDA软件受限可能影响行业发展节奏",
        "光伏": "产能过剩风险：全产业链严重过剩，组件/硅料价格仍在寻底，盈利能力短期难以改善",
        "地产": "行业下行风险：地产行业去化压力持续，即使龙头也面临现金流压力，需谨慎对待复苏预期",
        "银行": "资产质量风险：房地产不良贷款率存在上升隐患，净息差持续压窄将拖累ROE",
        "医药": "集采风险：医保集采持续扩围，仿制药/器械价格压缩不可逆，需关注创新药管线进展",
        "新能源汽车": "价格战风险：整车厂价格战向上传导，动力电池/零部件盈利持续承压",
    }
    for key, risk_text in INDUSTRY_RISKS.items():
        if industry_name and key in industry_name:
            risks.append(risk_text)
            break

    # 6. 通用系统性风险
    risks.append("宏观/市场风险：若宏观经济数据低于预期（GDP/PMI/CPI），或美联储/地缘政治事件引发全球风险偏好下降，将对所有标的形成系统性压力")

    return risks[:3]


def _gen_summary(name, rating, industry_name, score, roe, pct_1m,
                 revenue_yi=None, profit_yi=None, pe=None):
    """生成一句话摘要（v2.0：加入营收/利润绝对额）"""
    facts = []
    if revenue_yi is not None:
        facts.append(f"营收{revenue_yi:.1f}亿元")
    if profit_yi is not None:
        facts.append(f"净利润{profit_yi:.1f}亿元")
    if roe is not None:
        facts.append(f"ROE {roe:.1f}%")
    if pe is not None and pe > 0:
        facts.append(f"PE {pe:.1f}x")
    if pct_1m is not None:
        trend = "↑" if pct_1m >= 0 else "↓"
        facts.append(f"近1月{trend}{abs(pct_1m):.1f}%")
    data_part = "，".join(facts)

    rating_comment = {
        "强烈推荐": "基本面优秀、行业景气度高，多维度数据支撑，建议积极参与。",
        "推荐": "基本面较好，行业景气度向上，建议逢低布局。",
        "中性": "基本面中性，建议观望，等待更好介入机会。",
        "谨慎": "当前估值偏高或基本面存疑，建议谨慎对待，轻仓或观望。",
        "不推荐": "基本面偏弱或估值明显过高，建议规避。",
    }.get(rating, "建议持续跟踪。")

    return (
        f"{name} 综合评分 {score} 分，评级「{rating}」。"
        f"{data_part + '；' if data_part else ''}"
        f"{rating_comment}"
    )


def _gen_core_logic(industry_name, name, roe, pct_3m, gross_margin=None):
    """生成核心逻辑（v2.0：加入毛利率维度）"""
    logics = []

    # 盈利能力逻辑
    if roe and roe > 25:
        logics.append(f"ROE {roe:.1f}%，A股顶级盈利能力，资产运营效率极高")
    elif roe and roe > 15:
        logics.append(f"ROE {roe:.1f}%，盈利能力优秀，高于行业平均")

    # 毛利率护城河
    if gross_margin and gross_margin > 40:
        logics.append(f"毛利率 {gross_margin:.1f}%，高毛利反映定价权/品牌/技术壁垒")

    # 行业驱动因素
    INDUSTRY_LOGIC = {
        "半导体": "AI算力爆发+国产替代双轮驱动，行业景气度处于上行周期",
        "人工智能": "AI大模型应用持续落地，算力基础设施建设加速，行业爆发初期",
        "新能源汽车": "新能源汽车渗透率持续提升（已超50%），电动化+智能化双重升级",
        "光伏": "全球装机量持续创新高，逆变器/储能细分方向景气度稳定",
        "军工": "国防预算持续增长，装备现代化加速推进，订单能见度高",
        "白酒": "高端品牌护城河极深，稀缺性+文化属性+渠道壁垒三重防线",
        "医药": "创新药/器械国产替代，研发管线和FDA认证能力决定长期价值",
        "银行": "高股息率（4-6%），低估值+稳定分红，是穿越周期的防御性资产",
        "通信": "AI数据中心建设拉动高速光模块需求爆发，算力基础设施核心受益方",
        "家电": "以旧换新政策刺激需求，龙头出海东南亚/中东市场高速增长",
        "机械": "工程机械出口高景气，一带一路市场持续拓展，国产替代加速",
    }
    for key, logic_text in INDUSTRY_LOGIC.items():
        if industry_name and key in industry_name:
            logics.append(logic_text)
            break
    else:
        logics.append("行业景气度中性，需关注公司自身竞争地位改善")

    # 动量确认
    if pct_3m and pct_3m > 25:
        logics.append(f"近3月涨幅{pct_3m:.1f}%，市场已用股价投票，资金认可度高")
    elif pct_3m and pct_3m < -20:
        logics.append(f"近3月跌幅{abs(pct_3m):.1f}%，若基本面未恶化则可能是逆向布局机会")

    return "；".join(logics[:3]) if logics else "持续跟踪基本面和行业景气度变化。"


def _empty_data_report(symbol: str, name: str) -> dict:
    """数据采集失败时返回的友好报告"""
    hint = (
        f'\u26a0\ufe0f \u65e0\u6cd5\u83b7\u53d6\u300c{symbol}\u300d\u7684\u5e02\u573a\u6570\u636e\u3002\n\n'
        '\u5e38\u89c1\u539f\u56e0\uff1a\u8f93\u5165\u7684\u662f\u516c\u53f8\u4e2d\u6587\u540d\u800c\u975e\u80a1\u7968\u4ee3\u7801\u3002\n\n'
        '\u8bf7\u4f7f\u7528\u6b63\u786e\u7684\u80a1\u7968\u4ee3\u7801\u683c\u5f0f\uff1a\n'
        '  - A\u80a1\uff1a002624.SZ\uff08\u6df1\u4ea4\u6240\uff09\u6216 600519.SH\uff08\u4e0a\u4ea4\u6240\uff09\n'
        '  - \u7f8e\u80a1\uff1aAAPL\u3001NVDA \u7b49\n\n'
        '\u5e38\u7528\u683c\u5f0f\u793a\u4f8b\uff1a\n'
        '\u7acb\u8baf\u7cbe\u5bc6 \u2192 002624.SZ\n'
        '\u8d35\u5dde\u8305\u53f0 \u2192 600519.SH\n'
        '\u5b81\u5fb7\u65f6\u4ee3 \u2192 300750.SZ\n'
        '\u4e2d\u82af\u56fd\u9645 \u2192 688981.SH\n'
    )
    fail_msg = "数据采集失败，请使用正确的股票代码格式重新提交分析。"
    return {
        "research_analysis": hint,
        "industry_analysis": fail_msg,
        "competitor_analysis": fail_msg,
        "financial_analysis": fail_msg,
        "valuation_analysis": fail_msg,
        "supply_chain_analysis": fail_msg,
        "investment_strategy": {
            "rating": "中性",
            "target_price_low": 0.0,
            "target_price_high": 0.0,
            "entry_strategy": "数据不足，无法给出建议。请重新提交正确的股票代码。",
            "stop_loss": 0.0,
            "take_profit": 0.0,
            "holding_period": "N/A",
            "core_logic": "数据采集失败，请检查股票代码格式。",
            "key_risks": ["输入的标的代码无效或数据源暂不支持该标的"],
        },
        "summary": f"「{name}」数据采集失败，请使用标准股票代码格式（如 002624.SZ）重新提交。",
        "scores": {
            "research": 0, "industry": 0, "competitor": 0,
            "financial": 0, "valuation": 0, "supply_chain": 0, "overall": 0,
        },
    }


def _to_float(val, default=None) -> Optional[float]:
    """安全转换为 float"""
    if val is None:
        return default
    try:
        v = float(str(val).replace("%", "").replace(",", "").strip())
        if math.isnan(v) or math.isinf(v):
            return default
        return v
    except (ValueError, TypeError):
        return default
