# QuantVision - AI 驱动的量化投资平台

> **首个同时支持 A 股 + 美股的 AI 量化投资平台**
> 从策略研发 → 历史回测 → 模拟交易 → 实盘对接，全流程 Web 化

[![Python](https://img.shields.io/badge/Python-3.11+-blue.svg)](https://python.org)
[![React](https://img.shields.io/badge/React-18.x-61DAFB.svg)](https://reactjs.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.110+-009688.svg)](https://fastapi.tiangolo.com)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED.svg)](https://docker.com)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

---

## ✨ 核心特性

| 功能 | 说明 |
|------|------|
| 📊 **双市场行情** | 同时支持 A 股（沪深）+ 美股（纳斯达克/纽交所）实时行情 |
| 🤖 **AI 智能分析** | 自然语言问答，技术面+基本面+资金面+舆情 多维度综合评分 |
| 📈 **策略回测** | 基于 Backtrader，支持 A 股 T+1、涨跌停规则，美股 T+2 规则 |
| 🔬 **在线策略 IDE** | Monaco Editor（VSCode 内核），Python 策略在线编写调试 |
| 📋 **模拟交易** | Paper Trading，零风险验证策略 |
| 💹 **实盘交易** | 美股接入 Alpaca Markets，A 股接入 QMT/XtQuant |
| 🛡️ **四层风控** | 仓位控制 / 止损规则 / 市场风控 / 黑天鹅保护 |
| 🐳 **Docker 一键启动** | 参考 MBATS 架构，5 分钟内完成全栈部署 |

---

## 🏗️ 系统架构

```
前端（React + TypeScript + TradingView）
        │
API Gateway（FastAPI + Nginx）
        │
┌───────┼───────┬───────┬───────┬──────┐
│       │       │       │       │      │
数据服务  策略引擎  回测引擎  AI引擎  订单引擎  风控引擎
│       │       │       │       │
TimescaleDB  PostgreSQL  Redis  MinIO  Airflow
│                               │
AKShare/Tushare           Alpaca/QMT/IB
（A股数据）              （美股/A股实盘）
yfinance/Alpaca
（美股数据）
```

详细架构见 [系统架构设计文档](docs/02_系统架构设计.md)

---

## 📁 项目结构

```
quant-investment-platform/
├── README.md
├── docker-compose.yml          # Docker 编排
├── .env.example                # 环境变量模板
│
├── docs/                       # 设计文档
│   ├── 01_项目概述.md
│   ├── 02_系统架构设计.md
│   ├── 03_数据采集方案.md
│   ├── 04_AI分析引擎设计.md
│   ├── 05_回测引擎设计.md
│   ├── 06_实盘交易对接.md
│   ├── 07_前端界面设计.md
│   └── 08_MVP开发计划.md
│
├── backend/                    # Python 后端
│   ├── api/                    # FastAPI 路由
│   │   ├── market.py           # 行情接口
│   │   ├── strategy.py         # 策略管理
│   │   ├── backtest.py         # 回测接口
│   │   ├── ai.py               # AI分析接口
│   │   └── trading.py          # 交易接口
│   ├── data/                   # 数据层
│   │   ├── collectors/         # 数据采集器
│   │   │   ├── base.py
│   │   │   ├── akshare_collector.py
│   │   │   ├── tushare_collector.py
│   │   │   ├── yfinance_collector.py
│   │   │   └── alpaca_collector.py
│   │   ├── technical/          # 技术指标计算
│   │   └── storage/            # 数据存储层
│   ├── backtest/               # 回测引擎
│   │   ├── engine.py
│   │   ├── rules/              # 市场规则
│   │   │   ├── ashare_rules.py
│   │   │   └── us_rules.py
│   │   └── analyzers/          # 绩效分析器
│   ├── ai/                     # AI分析引擎
│   │   ├── agent.py            # LangChain Agent
│   │   ├── tools.py            # 工具函数定义
│   │   ├── scorer.py           # 多维度评分器
│   │   └── models/             # ML模型
│   ├── trading/                # 交易执行层
│   │   ├── brokers/            # 券商适配器
│   │   │   ├── base.py
│   │   │   ├── paper_broker.py
│   │   │   ├── alpaca_broker.py
│   │   │   └── qmt_broker.py
│   │   └── risk/               # 风控引擎
│   │       └── risk_manager.py
│   ├── requirements.txt
│   └── main.py
│
├── frontend/                   # React 前端
│   ├── src/
│   │   ├── pages/              # 页面组件
│   │   │   ├── Dashboard/      # 行情看板
│   │   │   ├── Market/         # 市场行情
│   │   │   ├── AIAnalyst/      # AI分析助手
│   │   │   ├── Strategy/       # 策略管理
│   │   │   ├── Backtest/       # 回测报告
│   │   │   └── Trading/        # 交易中心
│   │   ├── components/         # 公共组件
│   │   │   ├── KLineChart/     # K线图（TradingView）
│   │   │   ├── AIScoreCard/    # AI评分卡片
│   │   │   └── StrategyEditor/ # Monaco策略编辑器
│   │   ├── hooks/              # 自定义Hook
│   │   │   └── useRealTimeQuote.ts
│   │   ├── store/              # Zustand状态
│   │   └── api/                # API请求封装
│   ├── package.json
│   └── vite.config.ts
│
├── data/                       # 数据存储（挂载卷）
│   ├── timescaledb/
│   ├── redis/
│   └── minio/
│
├── scripts/                    # 工具脚本
│   ├── init_db.sql             # 数据库初始化
│   ├── import_ashare_history.py # A股历史数据导入
│   └── import_us_history.py    # 美股历史数据导入
│
└── docker/                     # Docker配置
    ├── backend.Dockerfile
    ├── frontend.Dockerfile
    └── airflow/
        └── dags/               # Airflow DAG定义
```

---

## 🚀 快速启动（开发环境）

### 前置条件

- Docker & Docker Compose（必须）
- Python 3.11+（本地开发）
- Node.js 20+（本地开发）
- Tushare Pro Token（A股数据，免费申请）
- OpenAI API Key（AI分析功能）
- Alpaca API Key（美股实盘/纸交易，免费申请）

### 1. 克隆项目

```bash
git clone https://github.com/yourname/quant-investment-platform.git
cd quant-investment-platform
```

### 2. 配置环境变量

```bash
cp .env.example .env
# 编辑 .env 文件，填入以下 Key：
# TUSHARE_TOKEN=你的Tushare Token
# OPENAI_API_KEY=你的OpenAI API Key
# ALPACA_API_KEY=你的Alpaca API Key
# ALPACA_API_SECRET=你的Alpaca Secret
```

### 3. 启动所有服务

```bash
docker-compose up -d --build
```

### 4. 初始化数据库

```bash
docker-compose exec backend python scripts/init_db.py
```

### 5. 导入历史数据（可选，首次启动需要）

```bash
# 导入近3年A股日线数据
docker-compose exec backend python scripts/import_ashare_history.py --years 3

# 导入近3年美股主要标的日线数据
docker-compose exec backend python scripts/import_us_history.py --years 3
```

### 6. 访问应用

| 服务 | 地址 |
|------|------|
| 前端应用 | http://localhost:3000 |
| 后端 API 文档 | http://localhost:8000/docs |
| Airflow 调度 | http://localhost:8080 |
| MinIO 存储 | http://localhost:9001 |

---

## 📖 设计文档

| 文档 | 内容 |
|------|------|
| [01_项目概述](docs/01_项目概述.md) | 项目背景、定位、核心功能、MVP规划 |
| [02_系统架构设计](docs/02_系统架构设计.md) | 整体架构、服务拆分、数据库设计、API设计、技术栈 |
| [03_数据采集方案](docs/03_数据采集方案.md) | A股/美股数据源、采集器设计、调度配置、数据清洗 |
| [04_AI分析引擎设计](docs/04_AI分析引擎设计.md) | LangChain架构、工具函数、评分模型、ML模型管理 |
| [05_回测引擎设计](docs/05_回测引擎设计.md) | Backtrader扩展、市场规则、绩效分析、策略模板库 |
| [06_实盘交易对接](docs/06_实盘交易对接.md) | 统一Broker接口、Alpaca接入、QMT接入、模拟撮合引擎 |
| [07_前端界面设计](docs/07_前端界面设计.md) | 技术栈、页面结构、核心页面线框图、关键组件 |
| [08_MVP开发计划](docs/08_MVP开发计划.md) | 4个Phase、15周详细任务清单 |

---

## ⚠️ 免责声明

本平台仅供学习研究使用，不构成任何投资建议。量化投资存在市场风险，历史回测表现不代表未来实盘收益。实盘交易请充分了解风险，谨慎操作。

---

## 📄 开源协议

MIT License - 详见 [LICENSE](LICENSE)
