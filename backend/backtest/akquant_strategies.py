"""
AKQuant 策略实现
包含三种内置策略：MA 金叉死叉、RSI 超买超卖、MACD 金叉死叉
所有策略继承自 akquant.Strategy，使用 on_bar 回调驱动
"""
from akquant import Strategy


class MACrossStrategy(Strategy):
    """
    双均线交叉策略
    - MA5 上穿 MA20（金叉）→ 买入
    - MA5 下穿 MA20（死叉）→ 清仓卖出
    A 股 T+1 规则由 AKQuant 引擎层处理
    """
    fast_period: int = 5
    slow_period: int = 20

    def __init__(self):
        self._fast_buf: list = []
        self._slow_buf: list = []
        self._prev_fast = None
        self._prev_slow = None

    def on_bar(self, bar):
        self._fast_buf.append(bar.close)
        self._slow_buf.append(bar.close)
        if len(self._fast_buf) > self.fast_period:
            self._fast_buf.pop(0)
        if len(self._slow_buf) > self.slow_period:
            self._slow_buf.pop(0)

        if len(self._slow_buf) < self.slow_period:
            return

        ma_fast = sum(self._fast_buf) / len(self._fast_buf)
        ma_slow = sum(self._slow_buf) / len(self._slow_buf)
        pos = self.get_position(bar.symbol)

        # 金叉：快线从下方穿越慢线 → 买入
        if (self._prev_fast is not None
                and self._prev_fast <= self._prev_slow
                and ma_fast > ma_slow
                and pos == 0):
            qty = int(self.get_cash() * 0.95 // (bar.close * 100)) * 100
            if qty >= 100:
                self.buy(symbol=bar.symbol, quantity=qty)

        # 死叉：快线从上方跌破慢线 → 清仓
        elif (self._prev_fast is not None
              and self._prev_fast >= self._prev_slow
              and ma_fast < ma_slow
              and pos > 0):
            self.close_position(symbol=bar.symbol)

        self._prev_fast = ma_fast
        self._prev_slow = ma_slow


class RSIStrategy(Strategy):
    """
    RSI 超买超卖策略
    - RSI 从超卖区（<30）向上穿越 30 → 买入
    - RSI 从超买区（>70）向下穿越 70 → 卖出
    """
    rsi_period: int = 14
    oversold: float = 30.0
    overbought: float = 70.0

    def __init__(self):
        self._prices: list = []
        self._avg_gain: float = 0.0
        self._avg_loss: float = 0.0
        self._prev_rsi = None
        self._initialized: bool = False

    def _calc_rsi(self, price: float):
        self._prices.append(price)
        n = self.rsi_period

        if len(self._prices) < n + 1:
            return None

        if not self._initialized:
            gains, losses = [], []
            for i in range(1, n + 1):
                diff = self._prices[i] - self._prices[i - 1]
                gains.append(max(diff, 0))
                losses.append(max(-diff, 0))
            self._avg_gain = sum(gains) / n
            self._avg_loss = sum(losses) / n
            self._initialized = True
        else:
            diff = self._prices[-1] - self._prices[-2]
            self._avg_gain = (self._avg_gain * (n - 1) + max(diff, 0)) / n
            self._avg_loss = (self._avg_loss * (n - 1) + max(-diff, 0)) / n

        rs = self._avg_gain / self._avg_loss if self._avg_loss > 1e-10 else 100.0
        rsi = 100.0 - 100.0 / (1.0 + rs)
        if len(self._prices) > n + 2:
            self._prices.pop(0)
        return round(rsi, 2)

    def on_bar(self, bar):
        rsi = self._calc_rsi(bar.close)
        if rsi is None or self._prev_rsi is None:
            self._prev_rsi = rsi
            return

        pos = self.get_position(bar.symbol)

        # 超卖反弹 → 买入
        if self._prev_rsi < self.oversold and rsi >= self.oversold and pos == 0:
            qty = int(self.get_cash() * 0.95 // (bar.close * 100)) * 100
            if qty >= 100:
                self.buy(symbol=bar.symbol, quantity=qty)

        # 超买回落 → 卖出
        elif self._prev_rsi > self.overbought and rsi <= self.overbought and pos > 0:
            self.close_position(symbol=bar.symbol)

        self._prev_rsi = rsi


class MACDStrategy(Strategy):
    """
    MACD 金叉死叉策略
    - DIF 从下方上穿 DEA（金叉）→ 买入
    - DIF 从上方下穿 DEA（死叉）→ 卖出
    MACD(12, 26, 9)
    """
    fast: int = 12
    slow: int = 26
    signal: int = 9

    def __init__(self):
        self._ema_fast = None
        self._ema_slow = None
        self._dea = None
        self._prev_dif = None
        self._prev_dea = None
        # EMA 系数（在 __init__ 里用固定值，不依赖 self.fast/slow/signal 防止类变量访问问题）
        self._k_fast = 2.0 / (12 + 1)
        self._k_slow = 2.0 / (26 + 1)
        self._k_sig  = 2.0 / (9 + 1)

    def _update(self, price: float):
        if self._ema_fast is None:
            self._ema_fast = price
            self._ema_slow = price
            self._dea = 0.0
        else:
            self._ema_fast = self._ema_fast * (1 - self._k_fast) + price * self._k_fast
            self._ema_slow = self._ema_slow * (1 - self._k_slow) + price * self._k_slow
        dif = self._ema_fast - self._ema_slow
        self._dea = self._dea * (1 - self._k_sig) + dif * self._k_sig
        return dif, self._dea

    def on_bar(self, bar):
        dif, dea = self._update(bar.close)

        if self._prev_dif is None or self._prev_dea is None:
            self._prev_dif = dif
            self._prev_dea = dea
            return

        pos = self.get_position(bar.symbol)

        # 金叉：DIF 从下方穿越 DEA → 买入
        if self._prev_dif <= self._prev_dea and dif > dea and pos == 0:
            qty = int(self.get_cash() * 0.95 // (bar.close * 100)) * 100
            if qty >= 100:
                self.buy(symbol=bar.symbol, quantity=qty)

        # 死叉：DIF 从上方跌破 DEA → 卖出
        elif self._prev_dif >= self._prev_dea and dif < dea and pos > 0:
            self.close_position(symbol=bar.symbol)

        self._prev_dif = dif
        self._prev_dea = dea


def get_strategy_class(strategy_id: str, strategy_name: str = "") -> type:
    """
    根据策略 ID 或名称返回对应的 AKQuant Strategy 类
    """
    key = (strategy_id + " " + strategy_name).lower()

    if "rsi" in key:
        return RSIStrategy
    elif "macd" in key:
        return MACDStrategy
    else:
        # 默认：双均线（覆盖 ma_cross / 均线 / 双均线）
        return MACrossStrategy
