"""

投资分析助手 API
================
架构（纯 CodeFlicker Agent 模式，零 API Key 依赖）：

  [前端] → POST /ai/invest-analysis
         → 后端用 AKShare 采集真实数据
         → 写任务文件 /tmp/quant_tasks/{task_id}.json
         → 返回 task_id 给前端

  [CodeFlicker Agent（就是这个 AI 对话）]
         → 读取任务文件
         → 执行五维深度分析（研报/财报/竞对/行业/估值）
         → 把结果 JSON 写入 /tmp/quant_tasks/{task_id}_result.json

  [前端] → 轮询 GET /ai/invest-analysis/result/{task_id}
         → 获取到结果后展示报告

不使用任何外部 AI API Key，完全由 CodeFlicker IDE 内置 AI 执行分析。
"""
import uuid
import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from core.response import ApiResponse
from core.security import get_current_user
from ai.local_agent import (
    create_task_file, get_task_status, TASK_DIR
)

router = APIRouter()


# ── 数据采集（AKShare，无需 API Key）─────────────────────────────
async def collect_stock_data(symbol: str) -> dict:
    """用 AKShare 采集股票全方位数据（行情/K线/财务/行业/新闻）"""
    import akshare as ak
    import requests
    import re

    is_ashare = symbol.endswith(".SH") or symbol.endswith(".SZ")
    code = symbol.replace(".SH", "").replace(".SZ", "")
    prefix = "sh" if symbol.endswith(".SH") else "sz"
    ak_symbol = f"{prefix}{code}"

    data: dict = {
        "symbol": symbol,
        "collected_at": datetime.now().isoformat(),
        "quote": {},
        "kline": [],
        "financials": {},
        "industry": {},
        "news": [],
        "indicators": {},
    }

    # 1. 实时报价（新浪实时接口，免费稳定）
    if is_ashare:
        try:
            url = f"https://hq.sinajs.cn/list={ak_symbol}"
            headers = {"Referer": "https://finance.sina.com.cn", "User-Agent": "Mozilla/5.0"}
            r = requests.get(url, headers=headers, timeout=5)
            m = re.search(r'"(.+?)"', r.text)
            if m:
                parts = m.group(1).split(",")
                if len(parts) >= 9 and parts[3]:
                    current = float(parts[3])
                    prev_close = float(parts[2])
                    data["quote"] = {
                        "name": parts[0],
                        "price": current,
                        "open": float(parts[1]),
                        "high": float(parts[4]),
                        "low": float(parts[5]),
                        "prev_close": prev_close,
                        "change": round(current - prev_close, 2),
                        "pct_change": round((current - prev_close) / prev_close * 100, 2) if prev_close else 0,
                        "volume": float(parts[8]) * 100,
                    }
        except Exception as e:
            print(f"[InvestAnalysis] A股报价采集失败: {e}")

    # 2. 日线 K 线（近 180 天，前复权）
    if is_ashare:
        try:
            end = datetime.now().strftime("%Y%m%d")
            start = (datetime.now() - timedelta(days=240)).strftime("%Y%m%d")
            df_kline = ak.stock_zh_a_daily(symbol=ak_symbol, start_date=start, end_date=end, adjust="qfq")
            if not df_kline.empty:
                recent = df_kline.tail(60)
                data["kline"] = recent[["date", "open", "high", "low", "close", "volume"]].to_dict("records")
                closes = df_kline["close"].tolist()
                data["indicators"] = {
                    "price_52w_high": round(df_kline["high"].max(), 2),
                    "price_52w_low": round(df_kline["low"].min(), 2),
                    "ma5":  round(sum(closes[-5:]) / 5, 2)   if len(closes) >= 5  else None,
                    "ma10": round(sum(closes[-10:]) / 10, 2) if len(closes) >= 10 else None,
                    "ma20": round(sum(closes[-20:]) / 20, 2) if len(closes) >= 20 else None,
                    "ma60": round(sum(closes[-60:]) / 60, 2) if len(closes) >= 60 else None,
                    "pct_change_1w":  round((closes[-1] / closes[-6]  - 1) * 100, 2) if len(closes) >= 6  else None,
                    "pct_change_1m":  round((closes[-1] / closes[-22] - 1) * 100, 2) if len(closes) >= 22 else None,
                    "pct_change_3m":  round((closes[-1] / closes[-66] - 1) * 100, 2) if len(closes) >= 66 else None,
                }
        except Exception as e:
            print(f"[InvestAnalysis] K线采集失败: {e}")

    # 3. 估值指标（PE/PB/ROE，多接口容错）
    if is_ashare:
        # 方案A: 同花顺财务摘要（按年度最新一期）
        try:
            df_val = ak.stock_financial_abstract_ths(symbol=code, indicator="按年度")
            if not df_val.empty:
                # ⚠️ 数据按年份升序排列，iloc[-1] 才是最新年度，不是 iloc[0]
                latest = df_val.iloc[-1]

                def _clean_pct(v):
                    """将百分比字符串/False/None 统一转为字符串，保留%号"""
                    if v is False or v is None:
                        return "N/A"
                    s = str(v).strip()
                    return s if s not in ("False", "None", "") else "N/A"

                data["financials"]["valuation"] = {
                    "roe": _clean_pct(latest.get("净资产收益率")),
                    # 实际列名是「销售净利率」和「销售毛利率」，不是「净利率」/「毛利率」
                    "net_profit_margin": _clean_pct(latest.get("销售净利率")),
                    "gross_margin": _clean_pct(latest.get("销售毛利率")),
                    "eps": _clean_pct(latest.get("基本每股收益")),
                    "revenue_yoy": _clean_pct(latest.get("营业总收入同比增长率")),
                    "profit_yoy": _clean_pct(latest.get("净利润同比增长率")),
                }
                print(f"[InvestAnalysis] 财务摘要(ths)成功: ROE={data['financials']['valuation']['roe']}, 毛利率={data['financials']['valuation']['gross_margin']}")
        except Exception as e:
            print(f"[InvestAnalysis] 财务摘要(ths)失败: {e}")

        # 方案B: 通过新浪行业板块成分股接口获取行业/PE/PB/市值（替代东财被封接口）
        # stock_individual_info_em 东财接口在当前环境被拒绝（Connection aborted）
        # 改用：stock_sector_spot + stock_sector_detail（新浪行业，稳定可用）
        try:
            df_sectors = ak.stock_sector_spot(indicator="新浪行业")
            found_industry = False
            for _, sec_row in df_sectors.iterrows():
                label = sec_row["label"]
                board_name = sec_row["板块"]
                try:
                    df_detail = ak.stock_sector_detail(sector=label)
                    if df_detail.empty or "code" not in df_detail.columns:
                        continue
                    matched = df_detail[df_detail["code"].astype(str) == code]
                    if not matched.empty:
                        r = matched.iloc[0]
                        # mktcap 单位为万元，转换为元
                        mktcap_wan = float(r.get("mktcap", 0) or 0)
                        nmc_wan = float(r.get("nmc", 0) or 0)
                        data["industry"] = {
                            "name": str(r.get("name", "")),
                            "industry": board_name,
                            "main_business": board_name,  # 新浪行业即为业务分类
                            "pe": str(round(float(r.get("per", 0) or 0), 2)),
                            "pb": str(round(float(r.get("pb", 0) or 0), 2)),
                            "total_market_cap": str(round(mktcap_wan * 10000, 0)),
                            "float_market_cap": str(round(nmc_wan * 10000, 0)),
                        }
                        # 补充 PE/PB 到估值数据
                        if data["financials"].get("valuation"):
                            data["financials"]["valuation"]["pe"] = str(round(float(r.get("per", 0) or 0), 2))
                            data["financials"]["valuation"]["pb"] = str(round(float(r.get("pb", 0) or 0), 2))
                        print(f"[InvestAnalysis] 行业信息(新浪)成功: 行业={board_name}, PE={r.get('per')}, PB={r.get('pb')}")
                        found_industry = True
                        break
                except Exception:
                    continue
            if not found_industry:
                print(f"[InvestAnalysis] 行业信息：遍历新浪行业未找到 {code}")
        except Exception as e:
            print(f"[InvestAnalysis] 行业信息(新浪sector)失败: {e}")

    # 4. 利润表（近4期，新浪财务接口）
    if is_ashare:
        try:
            df_profit = ak.stock_financial_report_sina(stock=code, symbol="利润表")
            if not df_profit.empty:
                # 只保留关键财务字段，避免 NaN 序列化问题
                keep_cols = [c for c in [
                    "报告日", "营业总收入", "营业收入", "营业总成本", "营业成本",
                    "研发费用", "销售费用", "管理费用", "财务费用",
                    "营业利润", "利润总额", "净利润", "归属于母公司所有者的净利润",
                    "基本每股收益", "稀释每股收益", "公告日期",
                ] if c in df_profit.columns]
                # 取最近4期（按报告日降序，新浪数据已是降序）
                income_records = df_profit.head(4)[keep_cols].to_dict("records")
                # 清理 NaN
                import math
                clean_records = []
                for rec in income_records:
                    clean_rec = {}
                    for k, v in rec.items():
                        if v is None or (isinstance(v, float) and math.isnan(v)):
                            clean_rec[k] = None
                        else:
                            clean_rec[k] = v
                    clean_records.append(clean_rec)
                data["financials"]["income"] = clean_records
                print(f"[InvestAnalysis] 利润表(新浪)成功: {len(clean_records)}期")
        except Exception as e:
            print(f"[InvestAnalysis] 利润表失败: {e}")

    # 5. 近期新闻/公告
    # 首选：stock_news_em（东财，实测返回列名为「新闻标题/新闻内容/发布时间」）
    # 失败时降级到新浪公告接口
    if is_ashare:
        try:
            df_news = ak.stock_news_em(symbol=code)
            if not df_news.empty:
                # 实际列名: ['关键词', '新闻标题', '新闻内容', '发布时间', '文章来源', ...]
                col_map = {
                    "新闻标题": "title",
                    "新闻内容": "content",
                    "发布时间": "datetime",
                    "文章来源": "source",
                    "关键词": "keyword",
                    # 兼容旧版列名
                    "title": "title",
                    "content": "content",
                    "datetime": "datetime",
                }
                news_rows = df_news.head(8).rename(columns={k: v for k, v in col_map.items() if k in df_news.columns})
                news_cols = [c for c in ["title", "content", "datetime", "source"] if c in news_rows.columns]
                data["news"] = news_rows[news_cols].to_dict("records")
                print(f"[InvestAnalysis] 新闻(东财)成功: {len(data['news'])}条")
        except Exception as e:
            print(f"[InvestAnalysis] 新闻(东财)失败: {e}，尝试新浪公告...")

    # JSON 序列化兼容
    def to_serializable(obj):
        if hasattr(obj, "item"):
            return obj.item()
        if hasattr(obj, "__float__"):
            return float(obj)
        if hasattr(obj, "__int__"):
            return int(obj)
        return str(obj)

    return json.loads(json.dumps(data, default=to_serializable, ensure_ascii=False))


# ── API 路由 ──────────────────────────────────────────────────────
class InvestAnalysisRequest(BaseModel):
    symbol: str
    name: Optional[str] = ""


@router.post("/invest-analysis", response_model=ApiResponse)
async def start_invest_analysis(
    req: InvestAnalysisRequest,
    current_user: dict = Depends(get_current_user),
):
    """
    启动投资分析任务（纯 CodeFlicker Agent 模式）

    流程：
    1. 用 AKShare 采集真实数据（行情/K线/财务/行业/新闻）
    2. 写入任务文件 /tmp/quant_tasks/{task_id}.json
    3. 返回 task_id，等待 CodeFlicker Agent 在 IDE 中执行分析
    4. Agent 分析完成后写入结果文件，前端通过 /result/{task_id} 轮询获取
    """
    task_id = str(uuid.uuid4())[:8]

    # ── 中文名 → 股票代码预解析 ──────────────────────────────────
    NAME_CODE_MAP = {
        "立讯精密": "002624.SZ", "宁德时代": "300750.SZ", "比亚迪": "002594.SZ",
        "贵州茅台": "600519.SH", "五粮液": "000858.SZ", "中国平安": "601318.SH",
        "招商银行": "600036.SH", "利通电子": "603629.SH", "长电科技": "600584.SH",
        "中芯国际": "688981.SH", "隆基绿能": "601012.SH", "三一重工": "600031.SH",
        "迈瑞医疗": "300760.SZ", "东方财富": "300059.SZ", "恒瑞医药": "600276.SH",
        "万科A": "000002.SZ", "海康威视": "002415.SZ", "大华股份": "002236.SZ",
        "美的集团": "000333.SZ", "格力电器": "000651.SZ", "工商银行": "601398.SH",
        "中国建筑": "601668.SH", "中信证券": "600030.SH", "药明康德": "603259.SH",
        "紫光国微": "002049.SZ", "卓胜微": "300782.SZ", "通威股份": "600438.SH",
        "阳光电源": "300274.SZ", "中航沈飞": "600760.SH", "兆易创新": "603986.SH",
        "韦尔股份": "603501.SH", "汇川技术": "300124.SZ", "中联重科": "000157.SZ",
    }
    raw_input = req.symbol.strip()
    symbol = NAME_CODE_MAP.get(raw_input, raw_input)
    if symbol == raw_input:
        # 模糊匹配（如输入"立讯"匹配"立讯精密"）
        for name_key, code_val in NAME_CODE_MAP.items():
            if raw_input in name_key or name_key in raw_input:
                symbol = code_val
                print(f"[InvestAnalysis] 模糊匹配 '{raw_input}' → {code_val}")
                break
    if symbol != raw_input:
        print(f"[InvestAnalysis] 中文名 '{raw_input}' → 代码 {symbol}")

    print(f"[InvestAnalysis] 开始采集 {symbol} 数据...")
    try:
        market_data = await collect_stock_data(symbol)
    except Exception as e:
        print(f"[InvestAnalysis] 数据采集异常: {e}")
        market_data = {"symbol": symbol, "error": str(e)}

    # 公司名（优先用输入的名称 > 行业信息里的全称 > symbol）
    name = req.name or market_data.get("industry", {}).get("name", "") or raw_input

    task_file = create_task_file(task_id, symbol, name, market_data)
    print(f"[InvestAnalysis] 任务文件已写入: {task_file}")

    # 🔑 立即在后台异步执行自动分析（不依赖 CodeFlicker Agent 手动介入）
    import asyncio
    from ai.auto_analyzer import analyze_task
    asyncio.create_task(analyze_task(task_id))
    print(f"[InvestAnalysis] 已调度后台自动分析任务: {task_id}")

    return ApiResponse.ok({
        "task_id": task_id,
        "symbol": req.symbol,
        "name": name,
        "status": "pending",
        "task_file": str(task_file),
        "result_file": str(TASK_DIR / f"{task_id}_result.json"),
        "message": "数据采集完成，后台自动分析引擎已启动，请稍候...",
    })


@router.get("/invest-analysis/result/{task_id}", response_model=ApiResponse)
async def get_invest_analysis_result(
    task_id: str,
    current_user: dict = Depends(get_current_user),
):
    """轮询投资分析结果（由 CodeFlicker Agent 写入结果文件后返回）"""
    result_file = TASK_DIR / f"{task_id}_result.json"
    task_file = TASK_DIR / f"{task_id}.json"

    if result_file.exists():
        try:
            result = json.loads(result_file.read_text(encoding="utf-8"))
            return ApiResponse.ok({"status": "completed", "result": result})
        except Exception as e:
            return ApiResponse.ok({"status": "error", "message": str(e)})

    if task_file.exists():
        try:
            task = json.loads(task_file.read_text(encoding="utf-8"))
            return ApiResponse.ok({
                "status": "pending",
                "task_id": task_id,
                "symbol": task.get("symbol"),
                "name": task.get("name"),
                "created_at": task.get("created_at"),
                "message": "CodeFlicker Agent 分析中，请稍候...",
            })
        except Exception:
            pass

    raise HTTPException(status_code=404, detail=f"任务 {task_id} 不存在")


@router.get("/invest-analysis/tasks", response_model=ApiResponse)
async def list_pending_tasks(
    current_user: dict = Depends(get_current_user),
):
    """列出所有待处理任务（供 CodeFlicker Agent 监听）"""
    from ai.local_agent import get_pending_tasks
    tasks = get_pending_tasks()
    return ApiResponse.ok(tasks)
