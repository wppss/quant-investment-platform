-- QuantVision 数据库初始化脚本
-- 兼容 TimescaleDB + PostgreSQL 15

-- 启用必要扩展
CREATE EXTENSION IF NOT EXISTS timescaledb;
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS pg_trgm;   -- 支持模糊搜索

-- ===== 用户表 =====
CREATE TABLE IF NOT EXISTS users (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    username VARCHAR(50) UNIQUE NOT NULL,
    email VARCHAR(100) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    plan VARCHAR(20) DEFAULT 'free' CHECK (plan IN ('free', 'pro', 'enterprise')),
    is_active BOOLEAN DEFAULT true,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- ===== 股票基础信息 =====
CREATE TABLE IF NOT EXISTS stocks (
    symbol VARCHAR(20) PRIMARY KEY,        -- 600519.SH / AAPL
    name VARCHAR(100) NOT NULL,
    name_en VARCHAR(100),
    market VARCHAR(10) NOT NULL CHECK (market IN ('A_SHARE', 'US_STOCK', 'HK')),
    sector VARCHAR(50),                    -- 行业大类
    industry VARCHAR(50),                  -- 细分行业
    exchange VARCHAR(20),                  -- SH/SZ/NASDAQ/NYSE
    list_date DATE,
    delist_date DATE,
    is_active BOOLEAN DEFAULT true,
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- 创建搜索索引（支持中英文模糊搜索）
CREATE INDEX IF NOT EXISTS idx_stocks_name_trgm ON stocks USING gin(name gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_stocks_market ON stocks(market);
CREATE INDEX IF NOT EXISTS idx_stocks_sector ON stocks(sector);

-- ===== 时序行情数据（TimescaleDB超表） =====
CREATE TABLE IF NOT EXISTS market_data (
    time TIMESTAMPTZ NOT NULL,
    symbol VARCHAR(20) NOT NULL,
    frequency VARCHAR(5) NOT NULL,          -- 1m/5m/15m/30m/60m/1d/1w
    open DECIMAL(18,4),
    high DECIMAL(18,4),
    low DECIMAL(18,4),
    close DECIMAL(18,4),
    volume BIGINT,
    turnover DECIMAL(26,4),                 -- 成交额
    adj_factor DECIMAL(12,6) DEFAULT 1.0,   -- 复权因子（A股）
    is_st BOOLEAN DEFAULT false,            -- 是否ST
    PRIMARY KEY (time, symbol, frequency)
);

-- 转换为TimescaleDB超表
SELECT create_hypertable('market_data', 'time', if_not_exists => TRUE);

-- 设置数据压缩策略（超过7天的数据自动压缩，节省80%存储空间）
SELECT add_compression_policy('market_data', INTERVAL '7 days', if_not_exists => TRUE);

-- 创建查询优化索引
CREATE INDEX IF NOT EXISTS idx_market_data_symbol_time ON market_data(symbol, time DESC);
CREATE INDEX IF NOT EXISTS idx_market_data_freq ON market_data(frequency, time DESC);

-- ===== 基本面财务数据 =====
CREATE TABLE IF NOT EXISTS fundamentals (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    symbol VARCHAR(20) NOT NULL REFERENCES stocks(symbol),
    report_period VARCHAR(10) NOT NULL,     -- 报告期：20231231
    publish_date DATE,
    -- 估值指标
    pe_ratio DECIMAL(12,4),                 -- 市盈率(TTM)
    pb_ratio DECIMAL(12,4),                 -- 市净率
    ps_ratio DECIMAL(12,4),                 -- 市销率
    ev_ebitda DECIMAL(12,4),               -- EV/EBITDA
    -- 盈利指标
    revenue DECIMAL(22,4),                  -- 营业收入（元）
    net_profit DECIMAL(22,4),              -- 归母净利润（元）
    eps DECIMAL(10,4),                      -- 每股收益
    gross_margin DECIMAL(8,4),              -- 毛利率
    net_margin DECIMAL(8,4),               -- 净利率
    roe DECIMAL(8,4),                       -- 净资产收益率
    roa DECIMAL(8,4),                       -- 资产收益率
    -- 成长指标（同比增速）
    revenue_growth DECIMAL(8,4),           -- 营收同比增速
    profit_growth DECIMAL(8,4),            -- 净利润同比增速
    -- 健康度指标
    debt_ratio DECIMAL(8,4),               -- 资产负债率
    current_ratio DECIMAL(8,4),            -- 流动比率
    quick_ratio DECIMAL(8,4),              -- 速动比率
    free_cash_flow DECIMAL(22,4),          -- 自由现金流
    -- 每股数据
    bps DECIMAL(10,4),                      -- 每股净资产
    dps DECIMAL(10,4),                      -- 每股股息
    UNIQUE(symbol, report_period)
);

CREATE INDEX IF NOT EXISTS idx_fundamentals_symbol ON fundamentals(symbol);

-- ===== 策略 =====
CREATE TABLE IF NOT EXISTS strategies (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID REFERENCES users(id) ON DELETE CASCADE,
    name VARCHAR(100) NOT NULL,
    description TEXT,
    market VARCHAR(10) NOT NULL CHECK (market IN ('A_SHARE', 'US_STOCK', 'BOTH')),
    code TEXT NOT NULL DEFAULT '',
    version INTEGER DEFAULT 1,
    status VARCHAR(20) DEFAULT 'draft' CHECK (status IN ('draft', 'backtesting', 'paper_trading', 'live', 'archived')),
    tags TEXT[],                            -- 标签数组
    is_public BOOLEAN DEFAULT false,        -- 是否公开（策略商城）
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_strategies_user ON strategies(user_id);
CREATE INDEX IF NOT EXISTS idx_strategies_market ON strategies(market);

-- ===== 回测任务 =====
CREATE TABLE IF NOT EXISTS backtest_tasks (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    strategy_id UUID REFERENCES strategies(id),
    user_id UUID REFERENCES users(id),
    start_date DATE NOT NULL,
    end_date DATE NOT NULL,
    initial_capital DECIMAL(20,4) NOT NULL DEFAULT 1000000,
    benchmark VARCHAR(20) DEFAULT '000300.SH',
    commission DECIMAL(8,6) DEFAULT 0.0003,
    slippage DECIMAL(8,6) DEFAULT 0.001,
    frequency VARCHAR(5) DEFAULT '1d',
    status VARCHAR(20) DEFAULT 'pending' CHECK (status IN ('pending', 'running', 'completed', 'failed')),
    progress INTEGER DEFAULT 0,            -- 进度 0-100
    error_message TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_backtest_tasks_user ON backtest_tasks(user_id);

-- ===== 回测结果 =====
CREATE TABLE IF NOT EXISTS backtest_results (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    task_id UUID UNIQUE REFERENCES backtest_tasks(id) ON DELETE CASCADE,
    -- 收益指标
    total_return DECIMAL(12,6),
    annual_return DECIMAL(12,6),
    benchmark_return DECIMAL(12,6),
    alpha DECIMAL(12,6),
    beta DECIMAL(12,6),
    -- 风险指标
    sharpe_ratio DECIMAL(12,6),
    sortino_ratio DECIMAL(12,6),
    max_drawdown DECIMAL(12,6),
    max_drawdown_duration INTEGER,         -- 最大回撤持续天数
    calmar_ratio DECIMAL(12,6),
    volatility DECIMAL(12,6),
    -- 交易统计
    total_trades INTEGER DEFAULT 0,
    winning_trades INTEGER DEFAULT 0,
    losing_trades INTEGER DEFAULT 0,
    win_rate DECIMAL(8,6),
    profit_loss_ratio DECIMAL(12,6),
    avg_holding_days DECIMAL(8,2),
    -- 详细数据（JSON）
    equity_curve JSONB,                    -- 资产曲线数据点列表
    monthly_returns JSONB,                 -- 月度收益矩阵
    trade_records JSONB,                   -- 交易明细记录
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- ===== 订单记录 =====
CREATE TABLE IF NOT EXISTS orders (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    strategy_id UUID REFERENCES strategies(id),
    user_id UUID NOT NULL REFERENCES users(id),
    broker_order_id VARCHAR(100),           -- 券商订单ID
    symbol VARCHAR(20) NOT NULL,
    market VARCHAR(10) NOT NULL CHECK (market IN ('A_SHARE', 'US_STOCK')),
    mode VARCHAR(10) NOT NULL CHECK (mode IN ('paper', 'live')),
    side VARCHAR(5) NOT NULL CHECK (side IN ('buy', 'sell')),
    order_type VARCHAR(15) NOT NULL CHECK (order_type IN ('market', 'limit', 'stop', 'stop_limit')),
    quantity DECIMAL(16,4) NOT NULL,
    price DECIMAL(16,4),                   -- 限价
    stop_price DECIMAL(16,4),             -- 止损价
    filled_quantity DECIMAL(16,4) DEFAULT 0,
    filled_price DECIMAL(16,4),
    status VARCHAR(15) DEFAULT 'pending' CHECK (status IN ('pending', 'partial', 'filled', 'cancelled', 'rejected')),
    broker VARCHAR(20),                    -- alpaca/qmt/ib/paper
    commission DECIMAL(12,4) DEFAULT 0,
    reject_reason TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    filled_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_orders_user ON orders(user_id);
CREATE INDEX IF NOT EXISTS idx_orders_symbol ON orders(symbol, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_orders_strategy ON orders(strategy_id);

-- ===== 持仓记录 =====
CREATE TABLE IF NOT EXISTS positions (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID NOT NULL REFERENCES users(id),
    strategy_id UUID REFERENCES strategies(id),
    mode VARCHAR(10) NOT NULL CHECK (mode IN ('paper', 'live')),
    symbol VARCHAR(20) NOT NULL,
    market VARCHAR(10) NOT NULL CHECK (market IN ('A_SHARE', 'US_STOCK')),
    quantity DECIMAL(16,4) NOT NULL DEFAULT 0,
    avg_cost DECIMAL(16,4) NOT NULL,
    current_price DECIMAL(16,4),
    market_value DECIMAL(20,4),
    unrealized_pnl DECIMAL(20,4),
    pnl_percentage DECIMAL(10,6),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(user_id, strategy_id, mode, symbol)
);

-- ===== 账户快照（每日） =====
CREATE TABLE IF NOT EXISTS account_snapshots (
    time TIMESTAMPTZ NOT NULL,
    user_id UUID NOT NULL REFERENCES users(id),
    strategy_id UUID REFERENCES strategies(id),
    mode VARCHAR(10) NOT NULL,
    total_value DECIMAL(20,4),
    cash DECIMAL(20,4),
    market_value DECIMAL(20,4),
    unrealized_pnl DECIMAL(20,4),
    day_pnl DECIMAL(20,4),
    PRIMARY KEY (time, user_id, mode)
);

SELECT create_hypertable('account_snapshots', 'time', if_not_exists => TRUE);

-- ===== AI分析记录 =====
CREATE TABLE IF NOT EXISTS ai_analysis_logs (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    user_id UUID REFERENCES users(id),
    query TEXT NOT NULL,
    intent VARCHAR(50),                    -- 意图类型
    symbols TEXT[],                        -- 涉及股票
    result TEXT,                           -- 分析结果
    score_data JSONB,                      -- 评分详情
    tokens_used INTEGER,
    latency_ms INTEGER,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_ai_logs_user ON ai_analysis_logs(user_id, created_at DESC);

-- ===== 插入示例数据 =====
-- 示例股票信息（仅用于测试）
INSERT INTO stocks (symbol, name, name_en, market, sector, industry, exchange, list_date) VALUES
    ('600519.SH', '贵州茅台', 'Kweichow Moutai', 'A_SHARE', '消费', '白酒', 'SH', '2001-08-27'),
    ('000858.SZ', '五粮液', 'Wuliangye Yibin', 'A_SHARE', '消费', '白酒', 'SZ', '1998-04-27'),
    ('600036.SH', '招商银行', 'China Merchants Bank', 'A_SHARE', '金融', '银行', 'SH', '2002-04-09'),
    ('000001.SZ', '平安银行', 'Ping An Bank', 'A_SHARE', '金融', '银行', 'SZ', '1991-04-03'),
    ('AAPL', 'Apple Inc.', 'Apple Inc.', 'US_STOCK', 'Technology', 'Consumer Electronics', 'NASDAQ', '1980-12-12'),
    ('MSFT', 'Microsoft Corporation', 'Microsoft Corporation', 'US_STOCK', 'Technology', 'Software', 'NASDAQ', '1986-03-13'),
    ('GOOGL', 'Alphabet Inc.', 'Alphabet Inc.', 'US_STOCK', 'Technology', 'Internet', 'NASDAQ', '2004-08-19'),
    ('TSLA', 'Tesla Inc.', 'Tesla Inc.', 'US_STOCK', 'Consumer Discretionary', 'Electric Vehicles', 'NASDAQ', '2010-06-29'),
    ('NVDA', 'NVIDIA Corporation', 'NVIDIA Corporation', 'US_STOCK', 'Technology', 'Semiconductors', 'NASDAQ', '1999-01-22')
ON CONFLICT (symbol) DO NOTHING;

-- 创建更新时间自动更新的触发器
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE 'plpgsql';

CREATE TRIGGER update_users_updated_at BEFORE UPDATE ON users
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_strategies_updated_at BEFORE UPDATE ON strategies
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

CREATE TRIGGER update_orders_updated_at BEFORE UPDATE ON orders
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

-- 完成提示
DO $$
BEGIN
    RAISE NOTICE 'QuantVision 数据库初始化完成！TimescaleDB超表已创建。';
END
$$;
