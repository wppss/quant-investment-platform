"""
AKQuant 真实回测引擎
流程：AKShare 拉取真实历史数据 → AKQuant 运行策略 → 转换为前端所需格式
"""
import math
from typing import Optional


def run_akquant_backtest(
    strategy_id: str,
    strategy_name: str,
    symbol: str,
    start_date: str,
    end_date: str,
    initial_cash: float = 1_000_000.0,
    commission: float = 0.001,
) -> dict:
    """
    使用 AKQuant + AKShare 执行真实回测
    返回与 _generate_mock_result 完全兼容的格式，前端无需改动
    """
    import akquant as aq
    import akshare as ak
    import pandas as pd
    from backtest.akquant_strategies import get_strategy_class

    # ── 1. 解析标的代码 ─────────────────────────────────────────
    # 支持格式：600584.SH / 000001.SZ / 600584 / SH600584
    raw = symbol.strip().upper()
    if "." in raw:
        code, exchange = raw.split(".", 1)
        ak_symbol = ("sh" if exchange == "SH" else "sz") + code
    elif raw.startswith("SH") or raw.startswith("SZ"):
        prefix = raw[:2].lower()
        code = raw[2:]
        ak_symbol = prefix + code
    else:
        # 默认：6开头上海，其余深圳
        code = raw
        ak_symbol = ("sh" if code.startswith("6") else "sz") + code

    # ── 2. AKShare 拉取真实日线数据 ──────────────────────────
    # 优先用新浪接口（stock_zh_a_daily），列名直接是 date/open/high/low/close/volume
    # 备用东财接口（stock_zh_a_hist），需要列名重命名

    sd = start_date.replace("-", "")
    ed = end_date.replace("-", "")

    df = None
    errors = []

    # 方式1：新浪接口（稳定，列名已是英文）
    try:
        df_raw = ak.stock_zh_a_daily(
            symbol=ak_symbol,
            start_date=sd,
            end_date=ed,
        )
        if df_raw is not None and not df_raw.empty:
            df = df_raw[["date", "open", "high", "low", "close", "volume"]].copy()
            df["date"] = pd.to_datetime(df["date"])
            df[["open", "high", "low", "close"]] = df[["open", "high", "low", "close"]].astype(float)
            df["volume"] = df["volume"].astype(float)
            df = df.sort_values("date").reset_index(drop=True)
    except Exception as e:
        errors.append(f"新浪: {e}")

    # 方式2：东财接口（备用，需列名转换）
    if df is None or df.empty:
        try:
            df_raw2 = ak.stock_zh_a_hist(
                symbol=code,
                period="daily",
                start_date=sd,
                end_date=ed,
                adjust="qfq",
            )
            if df_raw2 is not None and not df_raw2.empty:
                df = df_raw2.rename(columns={
                    "日期": "date", "开盘": "open", "收盘": "close",
                    "最高": "high", "最低": "low",   "成交量": "volume",
                })[["date", "open", "high", "low", "close", "volume"]].copy()
                df["date"] = pd.to_datetime(df["date"])
                df[["open", "high", "low", "close"]] = df[["open", "high", "low", "close"]].astype(float)
                df["volume"] = df["volume"].astype(float)
                df = df.sort_values("date").reset_index(drop=True)
        except Exception as e:
            errors.append(f"东财: {e}")

    if df is None or df.empty:
        raise ValueError(f"AKShare 所有接口均失败 [{symbol} {start_date}~{end_date}]：{'; '.join(errors)}")

    # ── 4. 选择策略类 ──────────────────────────────────────────
    strategy_cls = get_strategy_class(strategy_id, strategy_name)

    # ── 5. 运行 AKQuant 回测 ───────────────────────────────────
    result = aq.run_backtest(
        data=df,
        strategy=strategy_cls,
        initial_cash=initial_cash,
        symbols=ak_symbol,
        commission_rate=commission,
        t_plus_one=True,          # A 股 T+1
        show_progress=False,
    )

    # ── 6. 转换结果为前端格式 ───────────────────────────────────
    return _convert_result(result, df, ak_symbol, strategy_id, initial_cash)


def _convert_result(result, df, ak_symbol: str, strategy_id: str, initial_cash: float) -> dict:
    """
    把 AKQuant BacktestResult 转换为前端兼容格式
    基于真实字段名（通过 result.metrics_df 确认）：
      total_return_pct, annualized_return, max_drawdown_pct, sharpe_ratio,
      win_rate, trade_count, profit_factor, sortino_ratio, calmar_ratio,
      kelly_criterion, var_95, sqn
    """
    import pandas as pd

    # ── 6.1 从 metrics_df 读取所有绩效指标（最可靠的方式）──────
    metrics: dict = {}
    try:
        mdf = result.metrics_df
        # metrics_df 格式：index=指标名, columns=['value']
        metrics = mdf["value"].to_dict()
    except Exception:
        pass

    def _m(key, default=0.0):
        """从 metrics 字典安全取值"""
        v = metrics.get(key, default)
        if v is None:
            return default
        try:
            f = float(v)
            return default if math.isnan(f) or math.isinf(f) else f
        except Exception:
            return default

    # metrics_df 里 total_return_pct 已是百分比（32.75 而不是 0.3275）
    total_return  = round(_m("total_return_pct", 0.0), 2)
    # annualized_return 是小数（0.328559），需乘以 100
    annual_return = round(_m("annualized_return", 0.0) * 100, 2)
    # max_drawdown_pct 是百分比（18.39）
    max_dd        = round(abs(_m("max_drawdown_pct", 0.0)), 2)
    sharpe        = _m("sharpe_ratio", 0.0)
    win_rate      = _m("win_rate", 0.0)         # 已是百分比（60.0）
    trade_count   = int(_m("trade_count", 0))
    profit_factor = _m("profit_factor", 0.0)
    sortino       = _m("sortino_ratio", None)
    calmar        = _m("calmar_ratio", None)
    kelly         = _m("kelly_criterion", None)
    var95         = _m("var_95", None)
    sqn           = _m("sqn", None)

    # ── 6.2 资金曲线（result.equity_curve 是 pd.Series）─────────
    equity_curve = []
    try:
        ec = result.equity_curve    # pandas Series，index=DatetimeTZDtype
        if ec is not None and len(ec) > 0:
            for ts, val in ec.items():
                # ts 是 pandas Timestamp，格式化为 YYYY-MM-DD
                d = ts.strftime("%Y-%m-%d") if hasattr(ts, "strftime") else str(ts)[:10]
                equity_curve.append({"date": d, "value": round(float(val), 2)})
    except Exception:
        pass

    # ── 6.3 K 线数据（来自真实行情 df）────────────────────────
    kline_data = []
    kline_close = []
    for _, row in df.iterrows():
        d = row["date"].strftime("%Y-%m-%d") if hasattr(row["date"], "strftime") else str(row["date"])[:10]
        kline_data.append({
            "date":   d,
            "open":   round(float(row["open"]),   2),
            "high":   round(float(row["high"]),   2),
            "low":    round(float(row["low"]),    2),
            "close":  round(float(row["close"]),  2),
            "volume": int(row["volume"]),
        })
        kline_close.append(float(row["close"]))

    # ── 6.4 均线 MA5 / MA20 / MA60 ─────────────────────────────
    def _ma(closes, n):
        out = []
        for i in range(len(closes)):
            if i < n - 1:
                out.append(None)
            else:
                out.append(round(sum(closes[i - n + 1:i + 1]) / n, 2))
        return out

    ma5  = _ma(kline_close, 5)
    ma20 = _ma(kline_close, 20)
    ma60 = _ma(kline_close, 60)

    # ── 6.5 成交记录（result.executions 是 Trade 对象列表）────────
    trade_records  = []
    trade_signals  = []
    kline_date_map = {bar["date"]: i for i, bar in enumerate(kline_data)}
    buy_price_map: dict = {}

    try:
        executions = result.executions  # list of Trade objects
        for ex in executions:
            # side: OrderSide.Buy / OrderSide.Sell
            side_str = str(ex.side).lower()
            side = "buy" if "buy" in side_str else "sell"

            # timestamp: nanoseconds since epoch（int）
            ts_ns = int(ex.timestamp)
            import datetime
            dt = datetime.datetime.fromtimestamp(ts_ns / 1e9, tz=datetime.timezone.utc)
            ex_date = dt.strftime("%Y-%m-%d")

            ex_price = round(float(ex.price), 2)
            ex_qty   = int(abs(ex.quantity))

            pnl = None
            if side == "buy":
                buy_price_map[ex.symbol] = ex_price
            else:
                bp = buy_price_map.get(ex.symbol, ex_price)
                pnl = round((ex_price - bp) * ex_qty, 2)

            trade_records.append({
                "date":     ex_date,
                "side":     side,
                "price":    ex_price,
                "quantity": ex_qty,
                "pnl":      pnl,
            })

            # 映射到 K 线索引
            idx = kline_date_map.get(ex_date, -1)
            # 若当天 K 线不存在（T+1 成交日偏移），找最近的下一个交易日
            if idx < 0:
                for offset in range(1, 5):
                    try:
                        next_d = (dt + datetime.timedelta(days=offset)).strftime("%Y-%m-%d")
                        idx = kline_date_map.get(next_d, -1)
                        if idx >= 0:
                            ex_date = next_d
                            break
                    except Exception:
                        break

            if idx >= 0:
                trade_signals.append({
                    "date":  ex_date,
                    "side":  side,
                    "price": kline_data[idx]["low"] if side == "buy" else kline_data[idx]["high"],
                    "index": idx,
                })
    except Exception as exc:
        print(f"[akquant_engine] 解析 executions 失败: {exc}")

    # ── 6.6 返回最终格式 ──────────────────────────────────────
    return {
        "total_return":  total_return,
        "annual_return": annual_return,
        "max_drawdown":  max_dd,
        "sharpe_ratio":  round(sharpe, 3),
        "win_rate":      round(win_rate, 1),
        "total_trades":  trade_count,
        "profit_factor": round(profit_factor, 2),
        "equity_curve":  equity_curve,
        "trade_records": trade_records,
        "kline_data":    kline_data,
        "kline_ma":      {"ma5": ma5, "ma20": ma20, "ma60": ma60},
        "trade_signals": trade_signals,
        # 扩展指标
        "extra_metrics": {
            "sortino_ratio":   round(sortino, 3)      if sortino is not None else None,
            "calmar_ratio":    round(calmar, 3)        if calmar  is not None else None,
            "kelly_criterion": round(kelly * 100, 1)  if kelly   is not None else None,  # 转为百分比
            "var_95":          round(var95 * 100, 2)  if var95   is not None else None,  # 转为百分比
            "sqn":             round(sqn, 3)           if sqn     is not None else None,
        },
        "data_source": "real",
    }


def _safe_float(obj, attr: str, default=0.0):
    """安全地从对象获取数值属性（通用辅助）"""
    try:
        v = getattr(obj, attr) if hasattr(obj, attr) else default
        if v is None:
            return default
        f = float(v)
        return default if math.isnan(f) or math.isinf(f) else f
    except Exception:
        return default
