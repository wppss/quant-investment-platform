"""
回测 API - 提交回测任务、查询进度、获取结果（支持无DB内存模式）
"""
import uuid
import time
import asyncio
from typing import Optional
from datetime import date, datetime
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_db
from core.security import get_current_user
from core.response import ApiResponse

router = APIRouter()

# 内存回测任务存储
_mem_tasks: dict = {}


class BacktestRequest(BaseModel):
    strategy_id: str
    symbol: str = "AAPL"
    start_date: str = "2023-01-01"
    end_date: str = "2024-01-01"
    initial_cash: float = 1_000_000.0
    commission: float = 0.001
    slippage: float = 0.001


def _calc_indicators(closes: list) -> dict:
    """计算策略所需技术指标"""
    n = len(closes)

    # ── MA ──────────────────────────────────────────────────────
    def _ma(prices, period):
        result = [None] * len(prices)
        for i in range(period - 1, len(prices)):
            result[i] = sum(prices[i - period + 1:i + 1]) / period
        return result

    ma5  = _ma(closes, 5)
    ma10 = _ma(closes, 10)
    ma20 = _ma(closes, 20)
    ma60 = _ma(closes, 60)

    # ── RSI(14) ─────────────────────────────────────────────────
    rsi = [None] * n
    period = 14
    if n > period:
        gains, losses = [], []
        for i in range(1, period + 1):
            diff = closes[i] - closes[i - 1]
            gains.append(max(diff, 0))
            losses.append(max(-diff, 0))
        avg_gain = sum(gains) / period
        avg_loss = sum(losses) / period
        for i in range(period, n):
            diff = closes[i] - closes[i - 1]
            avg_gain = (avg_gain * (period - 1) + max(diff, 0)) / period
            avg_loss = (avg_loss * (period - 1) + max(-diff, 0)) / period
            rs = avg_gain / avg_loss if avg_loss > 1e-10 else 100
            rsi[i] = round(100 - 100 / (1 + rs), 2)

    # ── MACD(12,26,9) ────────────────────────────────────────────
    ema_fast = [None] * n
    ema_slow = [None] * n
    dif      = [None] * n
    dea      = [None] * n
    macd_bar = [None] * n

    k_fast, k_slow, k_sig = 2 / 13, 2 / 27, 2 / 10
    for i in range(n):
        if i == 0:
            ema_fast[i] = closes[i]
            ema_slow[i] = closes[i]
        else:
            ema_fast[i] = ema_fast[i-1] * (1 - k_fast) + closes[i] * k_fast
            ema_slow[i] = ema_slow[i-1] * (1 - k_slow) + closes[i] * k_slow
        dif[i] = round(ema_fast[i] - ema_slow[i], 4)

    # DEA（DIF 的 9 日 EMA）
    for i in range(n):
        if i == 0:
            dea[i] = dif[i]
        else:
            dea[i] = dea[i-1] * (1 - k_sig) + dif[i] * k_sig
        macd_bar[i] = round((dif[i] - dea[i]) * 2, 4)

    return {
        "ma5": ma5, "ma10": ma10, "ma20": ma20, "ma60": ma60,
        "rsi": rsi,
        "dif": dif, "dea": dea, "macd_bar": macd_bar,
    }


def _run_strategy_signals(strategy_id: str, kline_data: list, indicators: dict) -> list:
    """
    根据策略类型，遍历全部 K 线计算买卖信号（不限笔数）。
    策略名中包含关键词识别（兼容模板ID 和用户自建策略名）：
      - ma_cross / 均线 / 双均线  → MA5 金叉/死叉 MA20
      - rsi / RSI              → RSI<30 买，RSI>70 卖
      - macd / MACD            → MACD DIF 金叉/死叉 DEA
      - 默认                    → MA5 金叉/死叉 MA20
    返回 [{"date", "side", "price", "index"}, ...]
    """
    sid = strategy_id.lower()
    closes = [bar["close"] for bar in kline_data]
    n = len(kline_data)
    signals = []
    in_position = False  # 持仓状态（同一策略同一时刻只允许一次持仓）

    # ── 双均线策略（MA5 金叉 MA20）───────────────────────────────
    if "ma_cross" in sid or "均线" in sid or "ma" in sid:
        ma5  = indicators["ma5"]
        ma20 = indicators["ma20"]
        for i in range(1, n):
            if ma5[i] is None or ma20[i] is None or ma5[i-1] is None or ma20[i-1] is None:
                continue
            bar = kline_data[i]
            # 金叉：MA5 从下方穿过 MA20 → 买入
            if not in_position and ma5[i-1] <= ma20[i-1] and ma5[i] > ma20[i]:
                signals.append({"date": bar["date"], "side": "buy",
                                 "price": bar["close"], "index": i})
                in_position = True
            # 死叉：MA5 从上方跌破 MA20 → 卖出
            elif in_position and ma5[i-1] >= ma20[i-1] and ma5[i] < ma20[i]:
                signals.append({"date": bar["date"], "side": "sell",
                                 "price": bar["close"], "index": i})
                in_position = False

    # ── RSI 超买超卖策略 ─────────────────────────────────────────
    elif "rsi" in sid:
        rsi = indicators["rsi"]
        for i in range(1, n):
            if rsi[i] is None or rsi[i-1] is None:
                continue
            bar = kline_data[i]
            # RSI 从超卖区（<30）向上穿越 → 买入
            if not in_position and rsi[i-1] < 30 and rsi[i] >= 30:
                signals.append({"date": bar["date"], "side": "buy",
                                 "price": bar["close"], "index": i})
                in_position = True
            # RSI 从超买区（>70）向下穿越 → 卖出
            elif in_position and rsi[i-1] > 70 and rsi[i] <= 70:
                signals.append({"date": bar["date"], "side": "sell",
                                 "price": bar["close"], "index": i})
                in_position = False

    # ── MACD 金叉死叉策略 ────────────────────────────────────────
    elif "macd" in sid:
        dif = indicators["dif"]
        dea = indicators["dea"]
        for i in range(1, n):
            if dif[i] is None or dea[i] is None or dif[i-1] is None or dea[i-1] is None:
                continue
            bar = kline_data[i]
            # 金叉：DIF 上穿 DEA → 买入
            if not in_position and dif[i-1] <= dea[i-1] and dif[i] > dea[i]:
                signals.append({"date": bar["date"], "side": "buy",
                                 "price": bar["close"], "index": i})
                in_position = True
            # 死叉：DIF 下穿 DEA → 卖出
            elif in_position and dif[i-1] >= dea[i-1] and dif[i] < dea[i]:
                signals.append({"date": bar["date"], "side": "sell",
                                 "price": bar["close"], "index": i})
                in_position = False

    # ── 默认：双均线 MA5/MA20 ────────────────────────────────────
    else:
        ma5  = indicators["ma5"]
        ma20 = indicators["ma20"]
        for i in range(1, n):
            if ma5[i] is None or ma20[i] is None or ma5[i-1] is None or ma20[i-1] is None:
                continue
            bar = kline_data[i]
            if not in_position and ma5[i-1] <= ma20[i-1] and ma5[i] > ma20[i]:
                signals.append({"date": bar["date"], "side": "buy",
                                 "price": bar["close"], "index": i})
                in_position = True
            elif in_position and ma5[i-1] >= ma20[i-1] and ma5[i] < ma20[i]:
                signals.append({"date": bar["date"], "side": "sell",
                                 "price": bar["close"], "index": i})
                in_position = False

    return signals


def _generate_mock_result(strategy_id: str, symbol: str, start: str, end: str, initial: float) -> dict:
    """
    生成回测结果：
    1. 模拟真实 OHLC K 线
    2. 计算策略技术指标
    3. 按策略信号逐根 K 线扫描买卖点（不限笔数）
    4. 模拟资金曲线（按实际交易结果）
    """
    import random
    from datetime import datetime, timedelta

    random.seed(hash(strategy_id + symbol))

    start_dt = datetime.strptime(start, "%Y-%m-%d")
    end_dt   = datetime.strptime(end,   "%Y-%m-%d")
    days     = (end_dt - start_dt).days

    # ── 1. 生成 K 线（OHLC）────────────────────────────────────
    kline_data   = []
    kline_dates  = []
    kline_close  = []
    price_now    = round(random.uniform(60, 150), 2)

    for i in range(0, days, 3):
        dt = start_dt + timedelta(days=i)
        if dt > end_dt:
            break
        open_p  = round(price_now, 2)
        change  = random.gauss(0.0003, 0.018)
        close_p = round(max(open_p * (1 + change), 0.01), 2)
        high_p  = round(max(open_p, close_p) * (1 + abs(random.gauss(0, 0.007))), 2)
        low_p   = round(min(open_p, close_p) * (1 - abs(random.gauss(0, 0.007))), 2)
        vol     = random.randint(500_000, 8_000_000)
        kline_data.append({
            "date": dt.strftime("%Y-%m-%d"),
            "open": open_p, "high": high_p,
            "low": low_p,   "close": close_p,
            "volume": vol,
        })
        kline_dates.append(dt.strftime("%Y-%m-%d"))
        kline_close.append(close_p)
        price_now = close_p

    # ── 2. 计算技术指标 ──────────────────────────────────────────
    indicators = _calc_indicators(kline_close)
    ma5  = [round(v, 2) if v is not None else None for v in indicators["ma5"]]
    ma20 = [round(v, 2) if v is not None else None for v in indicators["ma20"]]
    ma60 = [round(v, 2) if v is not None else None for v in indicators["ma60"]]

    # ── 3. 按策略信号扫描买卖点 ───────────────────────────────────
    trade_signals = _run_strategy_signals(strategy_id, kline_data, indicators)

    # ── 4. 模拟资金曲线 & 交易记录 ──────────────────────────────
    cash      = initial
    shares    = 0
    buy_price = 0.0
    trade_records = []
    equity_curve  = []

    # 每5天记录一次净值
    for i, bar in enumerate(kline_data):
        # 检查是否有信号触发
        sig = next((s for s in trade_signals if s["index"] == i), None)
        if sig:
            if sig["side"] == "buy" and cash >= bar["close"] * 100:
                qty   = int(cash * 0.95 // (bar["close"] * 100)) * 100  # 9成仓位，手为单位
                qty   = max(qty, 100)
                cost  = qty * bar["close"]
                if cost <= cash:
                    cash      -= cost
                    shares    += qty
                    buy_price  = bar["close"]
                    trade_records.append({
                        "date": bar["date"], "side": "buy",
                        "price": bar["close"], "quantity": qty, "pnl": None,
                    })
            elif sig["side"] == "sell" and shares > 0:
                proceeds = shares * bar["close"]
                pnl      = round((bar["close"] - buy_price) * shares, 2)
                cash    += proceeds
                trade_records.append({
                    "date": bar["date"], "side": "sell",
                    "price": bar["close"], "quantity": shares, "pnl": pnl,
                })
                shares = 0

        # 每5根K线记录一次净值（约每15天）
        if i % 5 == 0:
            nav = cash + shares * bar["close"]
            equity_curve.append({"date": bar["date"], "value": round(nav, 2)})

    # 最后一根K线记录终值
    if kline_data:
        last = kline_data[-1]
        final_nav = cash + shares * last["close"]
        if not equity_curve or equity_curve[-1]["date"] != last["date"]:
            equity_curve.append({"date": last["date"], "value": round(final_nav, 2)})
    else:
        final_nav = initial

    # ── 5. 计算统计指标 ──────────────────────────────────────────
    total_return  = round((final_nav / initial - 1) * 100, 2)
    years         = days / 365.0
    annual_return = round(((final_nav / initial) ** (1 / years) - 1) * 100, 2) if years > 0 else 0

    peak   = initial
    max_dd = 0.0
    for pt in equity_curve:
        peak  = max(peak, pt["value"])
        dd    = (peak - pt["value"]) / peak * 100
        max_dd = max(max_dd, dd)

    win_trades  = [t for t in trade_records if t.get("pnl") and t["pnl"] > 0]
    total_sell  = [t for t in trade_records if t["side"] == "sell"]
    win_rate    = round(len(win_trades) / len(total_sell) * 100, 1) if total_sell else 0.0

    total_profit = sum(t["pnl"] for t in trade_records if t.get("pnl") and t["pnl"] > 0)
    total_loss   = abs(sum(t["pnl"] for t in trade_records if t.get("pnl") and t["pnl"] < 0))
    profit_factor = round(total_profit / total_loss, 2) if total_loss > 0 else round(total_profit, 2)

    # Sharpe（简化版：年化收益 / 日收益标准差 * sqrt(252)）
    if len(equity_curve) > 1:
        daily_rets = [(equity_curve[i]["value"] / equity_curve[i-1]["value"] - 1)
                      for i in range(1, len(equity_curve))]
        import math
        avg_r = sum(daily_rets) / len(daily_rets)
        std_r = math.sqrt(sum((r - avg_r) ** 2 for r in daily_rets) / len(daily_rets))
        sharpe = round(avg_r / std_r * math.sqrt(252), 2) if std_r > 1e-10 else 0.0
    else:
        sharpe = 0.0

    return {
        "total_return":  total_return,
        "annual_return": annual_return,
        "max_drawdown":  round(max_dd, 2),
        "sharpe_ratio":  sharpe,
        "win_rate":      win_rate,
        "total_trades":  len(trade_records),
        "profit_factor": profit_factor,
        "equity_curve":  equity_curve,
        "trade_records": trade_records,
        "kline_data":    kline_data,
        "kline_ma":      {"ma5": ma5, "ma20": ma20, "ma60": ma60},
        "trade_signals": trade_signals,
    }


async def _run_backtest_async(task_id: str, strategy_code: str, params: dict):
    """
    异步执行回测
    优先顺序：
    1. AKQuant + AKShare 真实引擎（真实历史数据 + 策略信号）
    2. 降级：本地模拟引擎（随机K线 + 策略信号）
    """
    task = _mem_tasks.get(task_id)
    if not task:
        return

    try:
        # ── 阶段1：启动中 ────────────────────────────────────────
        task["status"] = "running"
        task["progress"] = 10

        # ── 阶段2：尝试 AKQuant 真实引擎 ─────────────────────────
        from backtest.akquant_engine import run_akquant_backtest
        import concurrent.futures

        loop = asyncio.get_event_loop()

        def _run():
            return run_akquant_backtest(
                strategy_id=task["strategy_id"],
                strategy_name=task.get("strategy_name", ""),
                symbol=params.get("symbol", "600519.SH"),
                start_date=params.get("start_date", "2025-01-01"),
                end_date=params.get("end_date", "2026-01-01"),
                initial_cash=params.get("initial_cash", 1_000_000),
                commission=params.get("commission", 0.001),
            )

        # 在线程池里跑（避免阻塞 async 事件循环）
        task["progress"] = 30
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
            future = loop.run_in_executor(executor, _run)
            # 每秒更新一次进度（模拟进度条）
            for pct in [50, 70, 85]:
                try:
                    await asyncio.wait_for(asyncio.shield(future), timeout=2.0)
                    break
                except asyncio.TimeoutError:
                    task["progress"] = pct
            result = await future

        task["result"] = result
        task["progress"] = 100

    except Exception as e:
        # ── 降级：本地模拟引擎（兜底，始终可用）──────────────────
        import traceback
        print(f"[Backtest] AKQuant 引擎失败，降级到模拟引擎: {e}")
        traceback.print_exc()

        task["progress"] = 50
        mock = _generate_mock_result(
            task["strategy_id"],
            params.get("symbol", "DEMO"),
            params.get("start_date", "2025-01-01"),
            params.get("end_date", "2026-01-01"),
            params.get("initial_cash", 1_000_000),
        )
        mock["data_source"] = "simulated"   # 标记为模拟数据
        task["result"] = mock
        task["progress"] = 100

    task["status"] = "completed"
    task["completed_at"] = datetime.utcnow().isoformat()


@router.post("/submit", response_model=ApiResponse)
async def submit_backtest(
    req: BacktestRequest,
    db: Optional[AsyncSession] = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """提交回测任务（异步执行）"""
    # 查找策略代码（内存或DB）
    from api.strategy import _mem_strategies, STRATEGY_TEMPLATES
    strategy = _mem_strategies.get(req.strategy_id)
    if not strategy:
        # 尝试从模板获取
        if req.strategy_id in STRATEGY_TEMPLATES:
            strategy = STRATEGY_TEMPLATES[req.strategy_id]
        else:
            # 使用演示策略
            strategy = {"name": "演示策略", "code": ""}

    task_id = str(uuid.uuid4())
    task = {
        "task_id": task_id,
        "strategy_id": req.strategy_id,
        "strategy_name": strategy.get("name", "未知策略"),
        "user_id": current_user["user_id"],
        "symbol": req.symbol,
        "start_date": req.start_date,
        "end_date": req.end_date,
        "initial_cash": req.initial_cash,
        "status": "pending",
        "progress": 0,
        "result": None,
        "created_at": datetime.utcnow().isoformat(),
        "completed_at": None,
    }
    _mem_tasks[task_id] = task

    # 后台异步执行回测
    asyncio.create_task(_run_backtest_async(
        task_id,
        strategy.get("code", ""),
        {"symbol": req.symbol, "start_date": req.start_date, "end_date": req.end_date,
         "initial_cash": req.initial_cash, "commission": req.commission},
    ))

    return ApiResponse.ok({"task_id": task_id, "status": "pending"}, "回测任务已提交")


@router.get("/result/{task_id}", response_model=ApiResponse)
async def get_backtest_result(
    task_id: str,
    db: Optional[AsyncSession] = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """获取回测结果（含进度和最终报告）"""
    task = _mem_tasks.get(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="回测任务不存在")

    response = {
        "task_id": task_id,
        "status": task["status"],
        "progress": task["progress"],
        "strategy_name": task.get("strategy_name"),
        "symbol": task.get("symbol"),
        "result": task.get("result"),
    }
    return ApiResponse.ok(response)


@router.get("/list", response_model=ApiResponse)
async def list_backtests(
    strategy_id: Optional[str] = None,
    page: int = 1,
    page_size: int = 20,
    db: Optional[AsyncSession] = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    """获取回测历史列表"""
    tasks = [
        t for t in _mem_tasks.values()
        if t["user_id"] == current_user["user_id"]
    ]
    if strategy_id:
        tasks = [t for t in tasks if t["strategy_id"] == strategy_id]
    tasks.sort(key=lambda x: x["created_at"], reverse=True)
    total = len(tasks)
    start = (page - 1) * page_size
    # 不返回完整结果，只返回摘要
    items = [{k: v for k, v in t.items() if k != "result"} for t in tasks[start:start + page_size]]
    return ApiResponse.ok({"total": total, "items": items, "page": page})
