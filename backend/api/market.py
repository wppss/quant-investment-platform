"""
行情 API - 股票列表、实时报价、K线数据、WebSocket 推送
"""
from typing import Optional, List
from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text

from core.database import get_db
from core.response import ApiResponse
from core.websocket_manager import ws_manager
from core.redis_client import cache_get, cache_set
from data.market_service import MarketService

router = APIRouter()
market_service = MarketService()


# ============================================================
# 股票搜索 & 列表
# ============================================================

@router.get("/stocks", response_model=ApiResponse)
async def search_stocks(
    q: Optional[str] = Query(None, description="关键词（代码/名称）"),
    market: Optional[str] = Query(None, description="市场：A_SHARE / US_STOCK"),
    sector: Optional[str] = Query(None, description="板块"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    """搜索股票列表（支持A股+美股混搜）"""
    # ===== 无DB模式：用 AKShare + 内置美股列表搜索 =====
    if db is None:
        items = await _search_stocks_no_db(q=q, market=market, page=page, page_size=page_size)
        return ApiResponse.ok({
            "total": len(items),
            "items": items,
            "page": page,
            "page_size": page_size,
        })

    # ===== 有DB模式：走数据库查询 =====
    conditions = ["is_active = true"]
    params: dict = {"offset": (page - 1) * page_size, "limit": page_size}

    if q:
        conditions.append("(symbol ILIKE :q OR name ILIKE :q OR name_en ILIKE :q)")
        params["q"] = f"%{q}%"
    if market:
        conditions.append("market = :market")
        params["market"] = market
    if sector:
        conditions.append("sector ILIKE :sector")
        params["sector"] = f"%{sector}%"

    where_clause = " AND ".join(conditions)
    count_result = await db.execute(
        text(f"SELECT COUNT(*) FROM stocks WHERE {where_clause}"), params
    )
    total = count_result.scalar()
    result = await db.execute(
        text(f"""
            SELECT symbol, name, name_en, market, sector, industry, exchange, list_date
            FROM stocks WHERE {where_clause}
            ORDER BY market, symbol
            LIMIT :limit OFFSET :offset
        """),
        params,
    )
    stocks = [dict(row._mapping) for row in result.fetchall()]
    return ApiResponse.ok({"total": total, "items": stocks, "page": page, "page_size": page_size})


# ── 股票名称快速搜索建议（无需报价，毫秒级）──────────────────────────
@router.get("/stock-suggest", response_model=ApiResponse)
async def stock_suggest(
    q: str = Query("", description="关键词（中文名 / 代码）"),
    limit: int = Query(10, ge=1, le=30),
):
    """
    根据输入的中文名称或代码，返回匹配的股票列表（仅名称+代码，不含实时报价）。
    前端 AutoComplete 搜索框 debounce 调用此接口。
    """
    q = q.strip()
    if not q:
        return ApiResponse.ok([])

    q_lower = q.lower()
    results = []

    # A 股（全量内存搜索）
    ashare = await _load_ashare()
    for s in ashare:
        if q_lower in s["symbol"].lower() or q in s["name"]:
            results.append({
                "symbol": s["symbol"],
                "name": s["name"],
                "market": "A_SHARE",
                "sector": s.get("sector", ""),
            })
            if len(results) >= limit:
                break

    # 如果 A 股结果少于 5 条，补充美股
    if len(results) < 5:
        for s in _US_STOCKS_BUILTIN:
            if (
                q_lower in s["symbol"].lower()
                or q in s["name"]
                or q_lower in s["name_en"].lower()
            ):
                results.append({
                    "symbol": s["symbol"],
                    "name": s["name"],
                    "market": "US_STOCK",
                    "sector": s.get("sector", ""),
                })
                if len(results) >= limit:
                    break

    return ApiResponse.ok(results[:limit])


# ---- 无DB模式搜索实现 ----

# A股列表缓存（避免每次请求都调 AKShare）
_ashare_cache: List[dict] = []
_ashare_loaded: bool = False

# ============================================================
# A 股行业分类内置字典（主流股票）
# ============================================================
_ASHARE_SECTOR: dict = {
    # 科技/半导体
    "603986": "电子-半导体", "688981": "电子-半导体", "002415": "电子-半导体",
    "600036": "金融-银行", "601318": "金融-保险", "600519": "消费-白酒",
    "000858": "消费-白酒", "000568": "消费-白酒", "002304": "消费-白酒",
    "000333": "家电-白色家电", "000651": "家电-白色家电", "600905": "新能源-风电",
    "601899": "采矿-有色金属", "600900": "公用事业-水电", "601088": "能源-煤炭",
    "600028": "能源-石油", "601857": "能源-石油", "600048": "房地产",
    "000002": "房地产", "601021": "交通-航空", "600585": "建材-水泥",
    "600309": "化工-基础化工", "000100": "家电-电视", "002594": "新能源车",
    "300750": "新能源-锂电", "002460": "新能源-锂电", "300014": "新能源-锂电",
    "600276": "医药-创新药", "000538": "医药-中药", "600196": "医药-创新药",
    "002230": "软件-信息安全", "300059": "互联网-金融", "002236": "电子-军工",
    "601166": "金融-银行", "601328": "金融-银行", "600016": "金融-银行",
    "601288": "金融-银行", "601398": "金融-银行", "601939": "金融-银行",
    "601988": "金融-银行", "601658": "金融-银行", "601229": "金融-银行",
    "002142": "金融-银行", "000001": "金融-银行", "600000": "金融-银行",
    "601211": "金融-证券", "600030": "金融-证券", "601688": "金融-证券",
    "000776": "金融-证券", "601878": "金融-证券", "600958": "金融-证券",
    "601601": "金融-保险", "601628": "金融-保险", "601336": "金融-保险",
    "600893": "航空航天-航空发动机", "000768": "航空航天", "002236": "军工-电子",
    "600346": "化工-氟化工", "000792": "化工-钾肥", "002648": "化工-农药",
    "000703": "化工-煤化工", "600化工": "化工",
    "600104": "汽车-乘用车", "000625": "汽车-乘用车", "601238": "汽车-乘用车",
    "002475": "电子-PCB", "002049": "电子-射频", "600745": "电子-半导体",
    "688012": "电子-半导体", "688036": "电子-半导体", "688099": "电子-半导体",
    "002371": "软件-ERP", "600570": "软件-金融IT", "300033": "软件-医疗IT",
    "002241": "电子-LED", "300450": "电力设备", "601727": "电力设备",
    "600031": "机械-工程机械", "000157": "机械-工程机械", "000425": "机械-工程机械",
    "601100": "机械-精密", "002353": "机械-精密", "300496": "机械-机器人",
    "688111": "医疗器械", "300760": "医疗器械", "300122": "医疗器械",
    "000661": "医药-疫苗", "002252": "医药-化学药", "600763": "医药-中药",
    "300015": "医药-创新药", "002001": "医药-化学原料", "600332": "医药-中药",
    "601633": "汽车-新能源车", "002055": "汽车零部件", "600887": "消费-乳制品",
    "000895": "消费-乳制品", "600298": "消费-保健品", "002372": "消费-调味品",
    "603288": "消费-调味品", "000858": "消费-白酒", "000596": "消费-白酒",
    "600809": "消费-白酒", "603369": "消费-白酒", "600702": "消费-白酒",
    "603198": "消费-白酒", "000799": "消费-白酒", "600779": "消费-白酒",
    "600694": "零售-连锁", "002024": "零售-医药连锁", "600998": "零售-医药连锁",
    "000729": "消费-啤酒", "600132": "消费-啤酒", "002507": "纺织服装",
    "601666": "能源-煤炭", "600188": "能源-煤炭", "601225": "能源-煤炭",
    "601919": "交通-航运", "601111": "交通-航空", "600029": "交通-航空",
    "601006": "交通-铁路", "601117": "交通-铁路", "600018": "交通-港口",
    "002601": "材料-钛白粉", "000878": "采矿-铜", "600362": "采矿-铁矿",
    "601600": "采矿-铝", "000060": "采矿-有色", "600111": "采矿-稀土",
    "002466": "新能源-锂", "002812": "新能源-锂", "601012": "新能源-光伏",
    "600438": "新能源-光伏", "003816": "新能源-光伏", "688223": "新能源-光伏",
    "300274": "新能源-光伏逆变器", "002202": "新能源-风机",
    "300015": "医药-创新药", "002714": "农业-饲料", "300498": "农业-养猪",
    "000876": "农业-苹果", "600298": "消费-保健品",
    "601138": "互联网-金融科技", "300347": "医疗-基因检测",
}

# 内置常用美股（网络不可用时的兜底）
_US_STOCKS_BUILTIN = [
    {"symbol": "AAPL",  "name": "苹果",          "name_en": "Apple Inc.",       "sector": "Technology"},
    {"symbol": "MSFT",  "name": "微软",          "name_en": "Microsoft Corp.",  "sector": "Technology"},
    {"symbol": "NVDA",  "name": "英伟达",         "name_en": "NVIDIA Corp.",     "sector": "Technology"},
    {"symbol": "GOOGL", "name": "谷歌",          "name_en": "Alphabet Inc.",    "sector": "Technology"},
    {"symbol": "AMZN",  "name": "亚马逊",         "name_en": "Amazon.com Inc.", "sector": "Consumer"},
    {"symbol": "META",  "name": "Meta",          "name_en": "Meta Platforms",   "sector": "Technology"},
    {"symbol": "TSLA",  "name": "特斯拉",         "name_en": "Tesla Inc.",       "sector": "Automotive"},
    {"symbol": "BRK.B", "name": "伯克希尔",        "name_en": "Berkshire Hathaway","sector": "Finance"},
    {"symbol": "JPM",   "name": "摩根大通",        "name_en": "JPMorgan Chase",   "sector": "Finance"},
    {"symbol": "V",     "name": "Visa",          "name_en": "Visa Inc.",        "sector": "Finance"},
    {"symbol": "MA",    "name": "万事达",          "name_en": "Mastercard",       "sector": "Finance"},
    {"symbol": "UNH",   "name": "联合健康",        "name_en": "UnitedHealth",     "sector": "Healthcare"},
    {"symbol": "WMT",   "name": "沃尔玛",          "name_en": "Walmart Inc.",     "sector": "Consumer"},
    {"symbol": "XOM",   "name": "埃克森美孚",       "name_en": "ExxonMobil",       "sector": "Energy"},
    {"symbol": "BAC",   "name": "美国银行",        "name_en": "Bank of America",  "sector": "Finance"},
    {"symbol": "PG",    "name": "宝洁",           "name_en": "Procter & Gamble", "sector": "Consumer"},
    {"symbol": "HD",    "name": "家得宝",          "name_en": "Home Depot",       "sector": "Consumer"},
    {"symbol": "CVX",   "name": "雪佛龙",          "name_en": "Chevron Corp.",    "sector": "Energy"},
    {"symbol": "MRK",   "name": "默克",           "name_en": "Merck & Co.",      "sector": "Healthcare"},
    {"symbol": "ABBV",  "name": "艾伯维",          "name_en": "AbbVie Inc.",      "sector": "Healthcare"},
    {"symbol": "KO",    "name": "可口可乐",         "name_en": "Coca-Cola",        "sector": "Consumer"},
    {"symbol": "COST",  "name": "好市多",          "name_en": "Costco",           "sector": "Consumer"},
    {"symbol": "AMD",   "name": "超微半导体",       "name_en": "AMD",              "sector": "Technology"},
    {"symbol": "INTC",  "name": "英特尔",          "name_en": "Intel Corp.",      "sector": "Technology"},
    {"symbol": "NFLX",  "name": "奈飞",           "name_en": "Netflix Inc.",     "sector": "Media"},
    {"symbol": "DIS",   "name": "迪士尼",          "name_en": "Walt Disney",      "sector": "Media"},
    {"symbol": "BABA",  "name": "阿里巴巴",        "name_en": "Alibaba Group",    "sector": "Technology"},
    {"symbol": "PDD",   "name": "拼多多",          "name_en": "PDD Holdings",     "sector": "Technology"},
    {"symbol": "JD",    "name": "京东",           "name_en": "JD.com Inc.",      "sector": "Technology"},
    {"symbol": "BIDU",  "name": "百度",           "name_en": "Baidu Inc.",       "sector": "Technology"},
    {"symbol": "NIO",   "name": "蔚来",           "name_en": "NIO Inc.",         "sector": "Automotive"},
    {"symbol": "XPEV",  "name": "小鹏汽车",        "name_en": "XPeng Inc.",       "sector": "Automotive"},
    {"symbol": "LI",    "name": "理想汽车",        "name_en": "Li Auto Inc.",     "sector": "Automotive"},
    {"symbol": "SPY",   "name": "标普500 ETF",    "name_en": "S&P 500 ETF",      "sector": "ETF"},
    {"symbol": "QQQ",   "name": "纳指100 ETF",   "name_en": "Nasdaq 100 ETF",   "sector": "ETF"},
]


async def _load_ashare() -> List[dict]:
    """懒加载 A 股股票列表（AKShare，带缓存）"""
    global _ashare_cache, _ashare_loaded
    if _ashare_loaded:
        return _ashare_cache
    try:
        import akshare as ak
        df = ak.stock_info_a_code_name()
        result = []
        for _, row in df.iterrows():
            code = str(row["code"])
            # SH: 6xxxxx / 688xxx(科创) / 9xxxxx；其余 SZ
            if code.startswith("6") or code.startswith("9"):
                suffix = ".SH"
            elif code.startswith("688") or code.startswith("689"):
                suffix = ".SH"
            else:
                suffix = ".SZ"
            sector = _ASHARE_SECTOR.get(code, "")
            result.append({
                "symbol": code + suffix,
                "name": str(row["name"]),
                "name_en": "",
                "market": "A_SHARE",
                "sector": sector,
                "price": None,
                "pct_change": None,
                "change": None,
            })
        _ashare_cache = result
        _ashare_loaded = True
        print(f"[Search] A股列表已加载: {len(result)} 条")
    except Exception as e:
        print(f"[Search] AKShare 加载失败: {e}")
        _ashare_cache = []
    return _ashare_cache


async def _fetch_quote_ashare(symbol: str) -> dict:
    """获取 A股 实时报价（新浪实时接口：当日 price/change/pct_change）"""
    try:
        import requests, re
        code = symbol.replace(".SH", "").replace(".SZ", "")
        prefix = "sh" if symbol.endswith(".SH") else "sz"
        ak_symbol = f"{prefix}{code}"

        url = f"https://hq.sinajs.cn/list={ak_symbol}"
        headers = {
            "Referer": "https://finance.sina.com.cn",
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
        }
        r = requests.get(url, headers=headers, timeout=5)
        m = re.search(r'"(.+?)"', r.text)
        if not m:
            return {"price": None, "change": None, "pct_change": None}

        parts = m.group(1).split(",")
        # 新浪格式: 股票名,今开,昨收,当前价,最高,最低,...
        if len(parts) < 4 or not parts[3]:
            return {"price": None, "change": None, "pct_change": None}

        name = parts[0].strip()      # 股票名称（新浪格式第0位）
        current = float(parts[3])   # 当前价（实时）
        prev_close = float(parts[2])  # 昨收
        change = round(current - prev_close, 2)
        pct = round(change / prev_close * 100, 2) if prev_close else 0.0
        return {"name": name, "price": current, "change": change, "pct_change": pct}

    except Exception:
        pass
    return {"name": None, "price": None, "change": None, "pct_change": None}


async def _fetch_quote_us(symbol: str) -> dict:
    """获取美股最新涨跌幅（yfinance）"""
    try:
        import yfinance as yf
        from datetime import datetime, timedelta
        t = yf.Ticker(symbol)
        hist = t.history(period="5d")
        if len(hist) >= 2:
            close = float(hist["Close"].iloc[-1])
            prev_close = float(hist["Close"].iloc[-2])
            change = round(close - prev_close, 2)
            pct = round((close - prev_close) / prev_close * 100, 2) if prev_close else 0.0
            return {"price": round(close, 2), "change": change, "pct_change": pct}
    except Exception:
        pass
    return {"price": None, "change": None, "pct_change": None}


async def _search_stocks_no_db(
    q: Optional[str],
    market: Optional[str],
    page: int,
    page_size: int,
) -> List[dict]:
    """无DB模式：在内存中搜索股票，并为结果补充实时涨跌幅"""
    import asyncio
    results: List[dict] = []
    q_lower = q.lower().strip() if q else ""

    # A 股搜索
    if not market or market == "A_SHARE":
        ashare = await _load_ashare()
        for s in ashare:
            if not q_lower or q_lower in s["symbol"].lower() or q_lower in s["name"].lower():
                results.append(dict(s))  # 复制避免污染缓存

    # 美股搜索
    if not market or market == "US_STOCK":
        for s in _US_STOCKS_BUILTIN:
            if not q_lower or (
                q_lower in s["symbol"].lower()
                or q_lower in s["name"].lower()
                or q_lower in s["name_en"].lower()
            ):
                results.append({**s, "market": "US_STOCK", "price": None, "change": None, "pct_change": None})

    # 分页
    offset = (page - 1) * page_size
    page_items = results[offset: offset + page_size]

    # 并发获取涨跌幅（限制并发数=5，避免过多网络请求导致超时）
    if page_items:
        sem = asyncio.Semaphore(5)

        async def fetch_with_sem(item: dict) -> dict:
            async with sem:
                try:
                    if item["market"] == "A_SHARE":
                        q_data = await asyncio.wait_for(_fetch_quote_ashare(item["symbol"]), timeout=8.0)
                    else:
                        q_data = await asyncio.wait_for(_fetch_quote_us(item["symbol"]), timeout=8.0)
                    return q_data
                except Exception:
                    return {"price": None, "change": None, "pct_change": None}

        quotes = await asyncio.gather(*[fetch_with_sem(item) for item in page_items], return_exceptions=True)
        for item, q_data in zip(page_items, quotes):
            if isinstance(q_data, dict):
                item.update(q_data)

    return page_items


@router.get("/indices", response_model=ApiResponse)
async def get_market_indices():
    """获取主要指数行情（大盘看板用）"""
    cache_key = "market:indices"
    cached = await cache_get(cache_key)
    if cached:
        return ApiResponse.ok(cached)

    data = await market_service.get_indices()
    await cache_set(cache_key, data, expire=60)  # 1分钟缓存
    return ApiResponse.ok(data)


# ============================================================
# 实时报价
# ============================================================

@router.get("/quote/{symbol:path}", response_model=ApiResponse)
async def get_quote(symbol: str):
    """
    获取单只股票实时报价
    symbol 格式: A股 -> 600519.SH，美股 -> AAPL
    使用 :path 类型匹配含点号的参数（如 603629.SH）
    """
    cache_key = f"quote:{symbol}"
    cached = await cache_get(cache_key)
    if cached:
        return ApiResponse.ok(cached)

    data = await market_service.get_realtime_quote(symbol)
    if data is None:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail=f"未找到股票 {symbol}")

    await cache_set(cache_key, data, expire=10)  # 10秒缓存
    return ApiResponse.ok(data)


@router.get("/quotes", response_model=ApiResponse)
async def get_quotes(
    symbols: str = Query(..., description="逗号分隔的股票代码列表，例如: AAPL,MSFT,600519.SH")
):
    """批量获取实时报价，返回以 symbol 为 key 的字典"""
    import asyncio
    symbol_list = [s.strip() for s in symbols.split(",") if s.strip()]
    if len(symbol_list) > 50:
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail="单次最多查询50只股票")

    sem = asyncio.Semaphore(5)

    async def fetch_one(symbol: str):
        async with sem:
            try:
                raw = await asyncio.wait_for(
                    market_service.get_realtime_quote(symbol), timeout=8.0
                )
                if raw is None:
                    return symbol, {"price": None, "change": None, "pct_change": None}
                price = raw.get("price")
                change = raw.get("change")
                pct_change = raw.get("pct_change")
                # 美股 yfinance 返回 pre_close 而不是 change/pct_change，需手动计算
                if change is None or pct_change is None:
                    pre_close = raw.get("pre_close") or raw.get("prev_close")
                    if price and pre_close:
                        change = round(float(price) - float(pre_close), 2)
                        pct_change = round(change / float(pre_close) * 100, 2)
                return symbol, {
                    "price": float(price) if price is not None else None,
                    "change": float(change) if change is not None else None,
                    "pct_change": float(pct_change) if pct_change is not None else None,
                }
            except Exception as ex:
                print(f"[Quotes] {symbol} 获取失败: {ex}")
                return symbol, {"price": None, "change": None, "pct_change": None}

    results = await asyncio.gather(*[fetch_one(s) for s in symbol_list])
    data = {sym: quote for sym, quote in results}
    return ApiResponse.ok(data)


# ============================================================
# K线数据
# ============================================================

@router.get("/kline/{symbol}", response_model=ApiResponse)
async def get_kline(
    symbol: str,
    frequency: str = Query("1d", description="周期: 1m/5m/15m/30m/60m/1d/1w"),
    start_date: Optional[str] = Query(None, description="开始日期 YYYY-MM-DD"),
    end_date: Optional[str] = Query(None, description="结束日期 YYYY-MM-DD"),
    limit: int = Query(300, ge=1, le=2000, description="返回条数"),
    adjust: str = Query("qfq", description="复权: qfq前复权 hfq后复权 none不复权"),
    db: AsyncSession = Depends(get_db),
):
    """
    获取K线历史数据
    返回: [{time, open, high, low, close, volume, turnover}, ...]
    """
    data = await market_service.get_kline(
        symbol=symbol,
        frequency=frequency,
        start_date=start_date,
        end_date=end_date,
        limit=limit,
        adjust=adjust,
        db=db,
    )
    return ApiResponse.ok(data)


# ============================================================
# 基本面数据
# ============================================================

@router.get("/fundamental/{symbol}", response_model=ApiResponse)
async def get_fundamental(symbol: str, db: AsyncSession = Depends(get_db)):
    """获取股票基本面财务数据（最新一期）"""
    result = await db.execute(
        text("""
            SELECT * FROM fundamentals
            WHERE symbol = :symbol
            ORDER BY report_period DESC
            LIMIT 1
        """),
        {"symbol": symbol},
    )
    row = result.fetchone()
    if not row:
        return ApiResponse.ok(None)
    return ApiResponse.ok(dict(row._mapping))


# ============================================================
# 分时图数据
# ============================================================

@router.get("/intraday/{symbol}", response_model=ApiResponse)
async def get_intraday(symbol: str, date: str = ""):
    """
    获取分时数据（新浪5分钟K线接口）
    - symbol: 如 603629.SH / AAPL
    - date: 可选，YYYY-MM-DD，默认今日
    """
    cache_key = f"market:intraday:{symbol}:{date}"
    cached = await cache_get(cache_key)
    if cached:
        return ApiResponse.ok(cached)

    try:
        import requests
        import re
        import json

        code = symbol.replace(".SH", "").replace(".SZ", "")
        prefix = "sh" if symbol.endswith(".SH") else "sz"
        ak_symbol = f"{prefix}{code}"

        # 新浪5分钟分时接口（已确认可用）
        url = (
            f"https://quotes.sina.cn/cn/api/jsonp_v2.php/"
            f"var%20_{ak_symbol}_line=/"
            f"CN_MarketDataService.getKLineData"
            f"?symbol={ak_symbol}&scale=5&ma=5&datalen=300"
        )
        headers = {
            "Referer": "https://finance.sina.com.cn",
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
        }
        resp = requests.get(url, headers=headers, timeout=8)
        text = resp.text

        # 解析 JSONP: var _sh603629_line=([...]);
        m = re.search(r'\(\[(.+?)\]\)', text, re.DOTALL)
        if not m:
            return ApiResponse.ok([])

        raw = json.loads(f"[{m.group(1)}]")

        # 过滤指定日期
        if date:
            raw = [item for item in raw if item.get("day", "").startswith(date)]
        else:
            # 默认取最近一个交易日的数据
            if raw:
                last_day = raw[-1]["day"][:10]
                raw = [item for item in raw if item["day"].startswith(last_day)]

        result = []
        for item in raw:
            try:
                result.append({
                    "time": item["day"],
                    "open": float(item["open"]),
                    "high": float(item["high"]),
                    "low": float(item["low"]),
                    "close": float(item["close"]),
                    "volume": int(item["volume"]),
                    "ma5": float(item["ma_price5"]) if item.get("ma_price5") else None,
                })
            except (ValueError, KeyError):
                continue

        expire = 60 if date else 120  # 历史数据缓存更久
        await cache_set(cache_key, result, expire=expire)
        return ApiResponse.ok(result)

    except Exception as e:
        print(f"[Intraday] {symbol} 分时数据获取失败: {e}")
        return ApiResponse.ok([])


# ============================================================
# 板块行情
# ============================================================

@router.get("/north-flow", response_model=ApiResponse)
async def get_north_flow():
    """
    获取北向资金实时数据（沪深港通）

    数据说明：
    - 今日净买额：来自东方财富 push2 kamt 接口（交易时段实时更新；收盘后归零为 0，届时显示 '--'）
    - 今日成交总额：来自 RPT_MUTUAL_DEAL_HISTORY（DEAL_AMT，真实，全天有数据）
    - 历史数据：来自 RPT_MUTUAL_DEAL_HISTORY，包含近5日总成交额、沪深300、领涨股
    - 上涨/下跌数：来自 RPT_MUTUAL_QUOTA 的 f104/f105 字段（实时）

    注意：东方财富自 2024-08-16 起停止提供 NET_DEAL_AMT（历史净买额）字段，
    因此历史条形图改为展示"北向总成交额（亿元）"。
    """
    cache_key = "market:north_flow"
    cached = await cache_get(cache_key)
    if cached:
        return ApiResponse.ok(cached)

    try:
        import requests as req
        from datetime import datetime

        headers = {
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            "Referer": "https://data.eastmoney.com/hsgt/index.html",
        }

        trade_date = datetime.now().strftime("%Y-%m-%d")

        # ── 1. 今日实时净买额（交易时段有效，收盘后为 0） ──────────────────
        total_net = None   # None 表示暂无数据（收盘后）
        sh_net = None
        sz_net = None
        up_count = 0
        down_count = 0
        try:
            kamt_url = "https://push2.eastmoney.com/api/qt/kamt/get"
            kamt_params = {
                "fields1": "f1,f2,f3,f4",
                "fields2": "f51,f52,f53,f54,f55,f56",
                "ut": "b2884a393a59ad64002292a3e90d46a5",
            }
            r_kamt = req.get(kamt_url, params=kamt_params, headers=headers, timeout=6)
            kamt_data = r_kamt.json().get("data", {})
            hk2sh = kamt_data.get("hk2sh", {})
            hk2sz = kamt_data.get("hk2sz", {})

            # status: 0=盘前 1=盘中 2=午休 3=收盘
            sh_status = hk2sh.get("status", 3)
            sz_status = hk2sz.get("status", 3)

            # dayNetAmtIn 单位：万元（收盘后归零为 0.0）
            # 只在盘中状态（status=1）才显示实时净买额
            if sh_status == 1 or sz_status == 1:
                sh_net_raw = hk2sh.get("dayNetAmtIn", 0.0) or 0.0
                sz_net_raw = hk2sz.get("dayNetAmtIn", 0.0) or 0.0
                sh_net = round(sh_net_raw / 10000, 2)   # 万元 → 亿元
                sz_net = round(sz_net_raw / 10000, 2)
                total_net = round(sh_net + sz_net, 2)

            # 获取上涨/下跌股票数（来自 RPT_MUTUAL_QUOTA 的 f104/f105 字段）
            try:
                quota_url = "https://datacenter-web.eastmoney.com/api/data/v1/get"
                quota_params = {
                    "reportName": "RPT_MUTUAL_QUOTA",
                    "columns": "BOARD_TYPE,FUNDS_DIRECTION,BOARD_CODE",
                    "quoteColumns": "f104~07~BOARD_CODE,f105~07~BOARD_CODE,f106~07~BOARD_CODE",
                    "quoteType": "0",
                    "pageNumber": "1",
                    "pageSize": "2000",
                    "source": "WEB",
                    "client": "WEB",
                }
                r_quota = req.get(quota_url, params=quota_params, headers=headers, timeout=6)
                quota_rows = r_quota.json()["result"]["data"]
                for row in quota_rows:
                    if row.get("FUNDS_DIRECTION") == "北向":
                        up_count += int(row.get("f104") or 0)
                        down_count += int(row.get("f105") or 0)
            except Exception as e2:
                print(f"[NorthFlow] 上涨/下跌数获取失败: {e2}")

            # 获取今日交易日期
            if hk2sh.get("date2"):
                trade_date = hk2sh["date2"]

        except Exception as e:
            print(f"[NorthFlow] kamt 实时接口失败: {e}")

        # ── 2. 今日+近5日历史数据（成交总额 + 沪深300 + 领涨股） ────────────
        hist_data = []
        today_deal = None   # 今日北向总成交额（亿元）
        try:
            hist_url = "https://datacenter-web.eastmoney.com/api/data/v1/get"
            hist_params = {
                "sortColumns": "TRADE_DATE",
                "sortTypes": "-1",
                "pageSize": "6",
                "pageNumber": "1",
                "reportName": "RPT_MUTUAL_DEAL_HISTORY",
                "columns": "TRADE_DATE,DEAL_AMT,LEAD_STOCKS_NAME,LS_CHANGE_RATE,INDEX_CLOSE_PRICE,INDEX_CHANGE_RATE,DEAL_NUM",
                "source": "WEB",
                "client": "WEB",
                "filter": '(MUTUAL_TYPE="005")',  # 北向合计
            }
            r_hist = req.get(hist_url, params=hist_params, headers=headers, timeout=8)
            hist_rows = r_hist.json()["result"]["data"]

            for i, row in enumerate(hist_rows):
                date_str = str(row.get("TRADE_DATE", ""))[:10]
                deal_amt_wan = float(row.get("DEAL_AMT") or 0)
                deal_amt_yi = round(deal_amt_wan / 10000, 2)  # 万元 → 亿元
                lead_stock = str(row.get("LEAD_STOCKS_NAME") or "")
                lead_pct = float(row.get("LS_CHANGE_RATE") or 0)
                idx_close = float(row.get("INDEX_CLOSE_PRICE") or 0)
                idx_pct = float(row.get("INDEX_CHANGE_RATE") or 0)

                if i == 0:
                    today_deal = deal_amt_yi
                    if date_str:
                        trade_date = date_str
                else:
                    hist_data.append({
                        "date": date_str,
                        "deal_amt": deal_amt_yi,    # 北向总成交额（亿元，真实数据）
                        "net_buy": None,            # 净买额已停止提供，置为 None
                        "index_close": idx_close,
                        "index_pct": idx_pct,
                        "top_stock": lead_stock,
                        "top_pct": lead_pct,
                    })
            # 历史按日期正序排列（最旧在前）
            hist_data.reverse()
        except Exception as e:
            print(f"[NorthFlow] 历史数据获取失败: {e}")

        result = {
            "trade_date": trade_date,
            "total_net": total_net,          # 今日北向合计净买额（亿元，盘中有效；收盘后为 None）
            "sh_net": sh_net,                # 沪股通净买额（同上）
            "sz_net": sz_net,                # 深股通净买额（同上）
            "today_deal": today_deal,        # 今日北向总成交额（亿元，全天有数据）
            "up_count": up_count,            # 上涨股票数
            "down_count": down_count,        # 下跌股票数
            "consecutive_days": 0,
            "direction": "in" if (total_net or 0) >= 0 else "out",
            "history": hist_data,            # 近5日历史（成交总额+沪深300+领涨股）
            "data_note": "净买额仅交易时段有效；历史图表展示北向总成交额（东方财富2024-08-16后停止提供净买额）",
        }
        await cache_set(cache_key, result, expire=180)  # 3分钟缓存（盘中更快更新）
        return ApiResponse.ok(result)

    except Exception as e:
        print(f"[NorthFlow] 获取失败: {e}")
        return ApiResponse.ok(None)


@router.get("/sectors", response_model=ApiResponse)
async def get_sectors():
    """获取A股板块涨跌热力图数据"""
    cache_key = "market:sectors"
    cached = await cache_get(cache_key)
    if cached:
        return ApiResponse.ok(cached)

    data = await market_service.get_sector_heatmap()
    await cache_set(cache_key, data, expire=120)
    return ApiResponse.ok(data)


# ============================================================
# WebSocket - 实时行情推送
# ============================================================

@router.websocket("/ws/quote")
async def websocket_quote(websocket: WebSocket):
    """
    WebSocket 实时行情推送
    客户端消息格式:
      订阅: {"action": "subscribe", "symbol": "AAPL"}
      取消: {"action": "unsubscribe", "symbol": "AAPL"}
    服务端推送格式:
      {"type": "quote", "symbol": "AAPL", "price": 185.5, "change": 1.2, ...}
    """
    await ws_manager.connect(websocket)
    try:
        while True:
            data = await websocket.receive_json()
            action = data.get("action")
            symbol = data.get("symbol", "").upper()

            if not symbol:
                continue

            if action == "subscribe":
                ws_manager.subscribe(websocket, symbol)
                await websocket.send_json({
                    "type": "subscribed",
                    "symbol": symbol,
                    "message": f"已订阅 {symbol} 实时行情"
                })
            elif action == "unsubscribe":
                ws_manager.unsubscribe(websocket, symbol)
                await websocket.send_json({
                    "type": "unsubscribed",
                    "symbol": symbol,
                })
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
