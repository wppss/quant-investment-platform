import { useState, useRef, useEffect, useCallback } from 'react'
import { Input, Select, Row, Col, Table, Tag, Button, Space, Typography, Tabs, message, Tooltip } from 'antd'
import { SearchOutlined, StarOutlined, StarFilled, EyeOutlined, AreaChartOutlined, SyncOutlined } from '@ant-design/icons'
import { useQuery } from '@tanstack/react-query'
import { useNavigate } from 'react-router-dom'
import request from '@/api/request'

const { Title, Text } = Typography

interface Stock {
  symbol: string
  name: string
  market: string
  sector: string
  price?: number | null
  change?: number | null
  pct_change?: number | null
}

interface RealtimeQuote {
  price: number | null
  change: number | null
  pct_change: number | null
}

const WATCHLIST_KEY = 'market_watchlist'
const POLL_INTERVAL = 30000 // 30秒轮询

/** 从 localStorage 读取自选股（完整股票对象数组） */
function loadWatchlist(): Stock[] {
  try {
    const raw = localStorage.getItem(WATCHLIST_KEY)
    return raw ? JSON.parse(raw) : []
  } catch {
    return []
  }
}

/** 写入 localStorage */
function saveWatchlist(list: Stock[]) {
  localStorage.setItem(WATCHLIST_KEY, JSON.stringify(list))
}

const marketOptions = [
  { value: '', label: '全部市场' },
  { value: 'A_SHARE', label: 'A股' },
  { value: 'US_STOCK', label: '美股' },
]

function PriceChange({ pct, change, price, market, loading }: {
  pct?: number | null
  change?: number | null
  price?: number | null
  market?: string
  loading?: boolean
}) {
  if (loading) {
    return <Text style={{ color: '#64748b' }}><SyncOutlined spin style={{ marginRight: 4 }} />加载中</Text>
  }
  if (pct == null) return <Text style={{ color: '#64748b' }}>--</Text>
  const isUp = pct >= 0
  // A股：红涨绿跌；美股：绿涨红跌
  const color = market === 'US_STOCK'
    ? (isUp ? '#22c55e' : '#ef4444')
    : (isUp ? '#ef4444' : '#22c55e')
  return (
    <div style={{ lineHeight: 1.4 }}>
      {price != null && (
        <div style={{ color, fontWeight: 700, fontSize: 15, fontVariantNumeric: 'tabular-nums' }}>
          {price.toFixed(2)}
        </div>
      )}
      <Text style={{ color, fontWeight: 600, fontSize: 13 }}>
        {isUp ? '+' : ''}{pct.toFixed(2)}%
        {change != null && (
          <span style={{ marginLeft: 4, fontSize: 12, opacity: 0.8 }}>
            ({isUp ? '+' : ''}{change.toFixed(2)})
          </span>
        )}
      </Text>
    </div>
  )
}

export default function Market() {
  const navigate = useNavigate()
  const [keyword, setKeyword] = useState('')
  const [debouncedKeyword, setDebouncedKeyword] = useState('')
  const [market, setMarket] = useState('')
  const debounceRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null)

  // ── 自选股：独立维护完整股票数据，持久化到 localStorage ──────────
  const [watchlist, setWatchlist] = useState<Stock[]>(loadWatchlist)

  // ── 实时行情：symbol -> {price, change, pct_change} ──────────────
  const [realtimeQuotes, setRealtimeQuotes] = useState<Record<string, RealtimeQuote>>({})
  const [quotesLoading, setQuotesLoading] = useState(false)
  const [lastUpdated, setLastUpdated] = useState<Date | null>(null)

  const watchlistSymbols = new Set(watchlist.map(s => s.symbol))

  // ── 批量拉取自选股实时报价 ────────────────────────────────────────
  const fetchWatchlistQuotes = useCallback(async (stocks: Stock[]) => {
    if (stocks.length === 0) return
    const symbols = stocks.map(s => s.symbol).join(',')
    setQuotesLoading(true)
    try {
      const res = await request.get(`/market/quotes?symbols=${encodeURIComponent(symbols)}`)
      const quotesData: Record<string, RealtimeQuote> = res?.data || {}
      setRealtimeQuotes(prev => ({ ...prev, ...quotesData }))
      setLastUpdated(new Date())
    } catch (e) {
      console.warn('[Market] 实时报价获取失败', e)
    } finally {
      setQuotesLoading(false)
    }
  }, [])

  // ── 挂载 & watchlist 变化时立即拉取 ──────────────────────────────
  useEffect(() => {
    fetchWatchlistQuotes(watchlist)
  }, [watchlist, fetchWatchlistQuotes])

  // ── 30s 定时轮询 ──────────────────────────────────────────────────
  useEffect(() => {
    if (pollRef.current) clearInterval(pollRef.current)
    if (watchlist.length > 0) {
      pollRef.current = setInterval(() => {
        fetchWatchlistQuotes(watchlist)
      }, POLL_INTERVAL)
    }
    return () => {
      if (pollRef.current) clearInterval(pollRef.current)
    }
  }, [watchlist, fetchWatchlistQuotes])

  const toggleWatch = (stock: Stock) => {
    setWatchlist(prev => {
      let next: Stock[]
      if (watchlistSymbols.has(stock.symbol)) {
        next = prev.filter(s => s.symbol !== stock.symbol)
        message.info(`已从自选股移除：${stock.name || stock.symbol}`)
      } else {
        next = [...prev, stock]
        message.success(`已添加到自选股：${stock.name || stock.symbol}`)
      }
      saveWatchlist(next)
      return next
    })
  }

  // ── 搜索防抖 ──────────────────────────────────────────────────────
  const handleSearch = (val: string) => {
    setKeyword(val)
    if (debounceRef.current) clearTimeout(debounceRef.current)
    debounceRef.current = setTimeout(() => setDebouncedKeyword(val.trim()), 500)
  }

  const { data, isLoading } = useQuery({
    queryKey: ['stocks', debouncedKeyword, market],
    queryFn: () => {
      const params = new URLSearchParams()
      if (debouncedKeyword) params.set('q', debouncedKeyword)
      if (market) params.set('market', market)
      params.set('page_size', '50')
      return request.get(`/market/stocks?${params.toString()}`)
    },
    staleTime: 60000,
    enabled: debouncedKeyword.length >= 1,
  })

  const searchResults: Stock[] = data?.data?.items || []

  // ── 表格列定义（可复用）────────────────────────────────────────────
  const buildColumns = (isWatchlistTab = false) => [
    {
      title: '代码/名称',
      key: 'stock',
      render: (_: any, r: Stock) => (
        <div>
          <Text style={{ color: '#e2e8f0', fontWeight: 600, fontSize: 15 }}>{r.symbol}</Text>
          <br />
          <Text style={{ color: '#64748b', fontSize: 12 }}>{r.name}</Text>
        </div>
      ),
    },
    {
      title: '市场',
      key: 'market',
      render: (_: any, r: Stock) => (
        <Tag color={r.market === 'A_SHARE' ? 'blue' : 'purple'} style={{ fontSize: 11 }}>
          {r.market === 'A_SHARE' ? 'A股' : '美股'}
        </Tag>
      ),
    },
    {
      title: '板块',
      dataIndex: 'sector',
      key: 'sector',
      render: (v: string) => (
        v
          ? <Tag style={{ fontSize: 11, background: 'rgba(100,116,139,0.15)', border: '1px solid #334155', color: '#94a3b8', borderRadius: 4 }}>{v}</Tag>
          : <Text style={{ color: '#475569' }}>--</Text>
      ),
    },
    {
      title: '现价 / 涨跌幅',
      key: 'pct',
      render: (_: any, r: Stock) => {
        if (isWatchlistTab) {
          // 自选股 tab：优先使用实时报价，首次加载时显示 loading
          const rt = realtimeQuotes[r.symbol]
          const isFirstLoad = quotesLoading && rt == null
          return (
            <PriceChange
              pct={rt?.pct_change ?? r.pct_change}
              change={rt?.change ?? r.change}
              price={rt?.price ?? r.price}
              market={r.market}
              loading={isFirstLoad}
            />
          )
        }
        // 搜索结果 tab：直接用接口返回的数据
        return <PriceChange pct={r.pct_change} change={r.change} price={r.price} market={r.market} />
      },
    },
    {
      title: '操作',
      key: 'action',
      render: (_: any, r: Stock) => (
        <Space>
          <Button
            size="small"
            type="text"
            icon={
              watchlistSymbols.has(r.symbol)
                ? <StarFilled style={{ color: '#f59e0b' }} />
                : <StarOutlined style={{ color: '#64748b' }} />
            }
            onClick={() => toggleWatch(r)}
            title={watchlistSymbols.has(r.symbol) ? '取消自选' : '加入自选'}
          />
          <Button
            size="small"
            type="text"
            icon={<EyeOutlined />}
            onClick={() => navigate(`/market/${r.symbol}`)}
            style={{ color: '#64748b' }}
          >
            详情
          </Button>
          <Button
            size="small"
            type="text"
            icon={<AreaChartOutlined />}
            onClick={() => navigate(`/investment-analyst?symbol=${r.symbol}&name=${encodeURIComponent(r.name || '')}`)}
            style={{ color: '#00d4aa' }}
          >
            AI分析
          </Button>
        </Space>
      ),
    },
  ]

  // ── 自选股 tab 标题（含刷新图标 + 上次更新时间 tooltip）──────────
  const watchlistTabLabel = (
    <Space size={6}>
      <span>⭐ 自选股 ({watchlist.length})</span>
      {watchlist.length > 0 && (
        <Tooltip title={lastUpdated ? `上次更新：${lastUpdated.toLocaleTimeString()}` : '点击刷新行情'}>
          <SyncOutlined
            spin={quotesLoading}
            style={{ color: quotesLoading ? '#00d4aa' : '#64748b', fontSize: 12, cursor: 'pointer' }}
            onClick={e => { e.stopPropagation(); fetchWatchlistQuotes(watchlist) }}
          />
        </Tooltip>
      )}
    </Space>
  )

  return (
    <div style={{ padding: '24px 28px' }}>
      <div style={{ marginBottom: 20 }}>
        <Title level={4} style={{ color: '#e2e8f0', margin: 0 }}>
          市场行情
        </Title>
        <Text style={{ color: '#64748b', fontSize: 12 }}>A股 + 美股统一行情视图</Text>
      </div>

      {/* 搜索栏 */}
      <Row gutter={12} style={{ marginBottom: 16 }}>
        <Col flex="300px">
          <Input
            prefix={<SearchOutlined style={{ color: '#64748b' }} />}
            placeholder="搜索股票代码或名称..."
            value={keyword}
            onChange={e => handleSearch(e.target.value)}
            style={{ background: '#1e293b', borderColor: '#334155' }}
          />
        </Col>
        <Col flex="160px">
          <Select
            value={market}
            onChange={v => { setMarket(v); setDebouncedKeyword(keyword.trim()) }}
            options={marketOptions}
            style={{ width: '100%' }}
          />
        </Col>
      </Row>

      <Tabs
        defaultActiveKey="watchlist"
        items={[
          {
            key: 'watchlist',
            label: watchlistTabLabel,
            children: (
              <Table
                dataSource={watchlist}
                columns={buildColumns(true)}
                rowKey="symbol"
                loading={false}
                pagination={{ pageSize: 20, showSizeChanger: false }}
                size="small"
                style={{ background: '#1e293b', borderRadius: 8 }}
                locale={{
                  emptyText: (
                    <div style={{ color: '#64748b', padding: '32px 0', textAlign: 'center' }}>
                      <StarOutlined style={{ fontSize: 28, marginBottom: 8, display: 'block', color: '#334155' }} />
                      暂无自选股，在「全部」列表中点击 ★ 添加
                    </div>
                  ),
                }}
              />
            ),
          },
          {
            key: 'all',
            label: `全部 (${searchResults.length})`,
            children: (
              <Table
                dataSource={searchResults}
                columns={buildColumns(false)}
                rowKey="symbol"
                loading={isLoading}
                pagination={{ pageSize: 20, showSizeChanger: false }}
                size="small"
                style={{ background: '#1e293b', borderRadius: 8 }}
                locale={{
                  emptyText: debouncedKeyword
                    ? <div style={{ color: '#64748b', padding: '20px 0' }}>未找到匹配结果</div>
                    : <div style={{ color: '#64748b', padding: '20px 0' }}>请输入股票代码或名称进行搜索</div>,
                }}
              />
            ),
          },
        ]}
      />
    </div>
  )
}
