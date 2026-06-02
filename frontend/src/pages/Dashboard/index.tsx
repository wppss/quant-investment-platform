import { useState } from 'react'
import { Row, Col, Card, Typography, Space, Tag } from 'antd'
import { ArrowUpOutlined, ArrowDownOutlined, RiseOutlined, BankOutlined } from '@ant-design/icons'
import { useQuery } from '@tanstack/react-query'
import request from '@/api/request'

const { Title, Text } = Typography

interface IndexData {
  symbol: string
  name: string
  market: string
  price: number
  change: number
  pct_change: number
}

interface NorthFlowData {
  trade_date: string
  total_net: number | null    // 今日净买额（盘中有效，收盘后为 null）
  sh_net: number | null
  sz_net: number | null
  today_deal: number | null   // 今日北向总成交额（亿元，全天有数据）
  up_count: number
  down_count: number
  consecutive_days: number
  direction: 'in' | 'out'
  data_note?: string
  history: Array<{
    date: string
    deal_amt: number          // 北向总成交额（亿元，真实数据）
    net_buy: number | null    // 净买额（2024-08-16 后停止提供，为 null）
    index_close: number | null
    index_pct: number
    top_stock: string
    top_pct: number
  }>
}

const MARKET_LABEL: Record<string, { label: string; color: string }> = {
  A_SHARE:  { label: 'A股',  color: 'blue' },
  HK:       { label: '港股', color: 'cyan' },
  US_STOCK: { label: '美股', color: 'purple' },
}

// AntD 5.x styles prop（替代废弃的 bodyStyle/headStyle）
const cardStyles = {
  body: { padding: '16px 20px' } as React.CSSProperties,
  header: { borderBottom: '1px solid #334155', padding: '10px 20px' } as React.CSSProperties,
}

function IndexCard({ data }: { data: IndexData }) {
  const isUp = data.pct_change >= 0
  const color = data.market === 'US_STOCK'
    ? (isUp ? '#22c55e' : '#ef4444')
    : (isUp ? '#ef4444' : '#22c55e')

  const marketInfo = MARKET_LABEL[data.market] ?? { label: data.market, color: 'default' }

  return (
    <Card
      style={{
        background: '#1e293b',
        border: `1px solid ${isUp ? 'rgba(239,68,68,0.25)' : 'rgba(34,197,94,0.25)'}`,
        borderRadius: 12,
        cursor: 'pointer',
        transition: 'all 0.2s',
      }}
      styles={{ body: { padding: '14px 18px' } }}
      hoverable
    >
      <div style={{ marginBottom: 6, display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <Text style={{ color: '#94a3b8', fontSize: 13 }}>{data.name}</Text>
        <Tag color={marketInfo.color} style={{ fontSize: 10, margin: 0, lineHeight: '18px' }}>
          {marketInfo.label}
        </Tag>
      </div>
      <Title level={3} style={{ color: '#e2e8f0', margin: 0, fontSize: 24, fontVariantNumeric: 'tabular-nums' }}>
        {data.price?.toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) ?? '--'}
      </Title>
      <Space style={{ marginTop: 4 }}>
        <Text style={{ color, fontSize: 13, fontWeight: 600 }}>
          {isUp ? <ArrowUpOutlined /> : <ArrowDownOutlined />}
          {' '}{data.change > 0 ? '+' : ''}{data.change?.toFixed(2) ?? '--'}
        </Text>
        <Text style={{ color, fontSize: 13 }}>
          {data.pct_change > 0 ? '+' : ''}{data.pct_change?.toFixed(2) ?? '--'}%
        </Text>
      </Space>
    </Card>
  )
}

export default function Dashboard() {
  const { data: indicesRes, isLoading } = useQuery({
    queryKey: ['indices'],
    queryFn: () => request.get('/market/indices'),
    refetchInterval: 60000,
    retry: false,
  })

  const indices: IndexData[] = indicesRes?.data || []

  return (
    <div style={{ padding: '24px 28px' }}>
      <div style={{ marginBottom: 24 }}>
        <Title level={4} style={{ color: '#e2e8f0', margin: 0 }}>
          <RiseOutlined style={{ color: '#00d4aa', marginRight: 8 }} />
          行情看板
        </Title>
        <Text style={{ color: '#64748b', fontSize: 12 }}>实时行情数据 · 自动刷新</Text>
      </div>

      {/* 大盘指数卡片 */}
      <div style={{ marginBottom: 32 }}>
        <Text style={{ color: '#94a3b8', fontSize: 14, fontWeight: 600, display: 'block', marginBottom: 12 }}>
          主要指数
        </Text>
        {isLoading ? (
          <div style={{ textAlign: 'center', padding: 40, color: '#64748b', fontSize: 13 }}>
            指数数据加载中...
          </div>
        ) : (
          <Row gutter={[16, 16]}>
            {(indices.length > 0 ? indices : [
              { symbol: 'sh000001', name: '上证指数',    market: 'A_SHARE',  price: 3248.50, change: 23.50,  pct_change: 0.73  },
              { symbol: 'sh000300', name: '沪深300',     market: 'A_SHARE',  price: 3786.20, change: 18.30,  pct_change: 0.49  },
              { symbol: 'SPY',      name: '标普500 ETF', market: 'US_STOCK', price: 534.18,  change: -1.22,  pct_change: -0.23 },
              { symbol: 'QQQ',      name: '纳指100 ETF', market: 'US_STOCK', price: 462.50,  change: 2.10,   pct_change: 0.46  },
            ] as IndexData[]).map((idx) => (
              <Col key={idx.symbol} xs={24} sm={12} md={8} lg={6}>
                <IndexCard data={idx} />
              </Col>
            ))}
          </Row>
        )}
      </div>

      {/* AI 晨报 + 北向资金 */}
      <Row gutter={[20, 20]}>
        <Col xs={24} lg={14}>
          <AIMarketReport />
        </Col>
        <Col xs={24} lg={10}>
          <NorthFlowCard />
        </Col>
      </Row>
    </div>
  )
}

// ===================== AI 市场解读 =====================
function AIMarketReport() {
  const [triggered, setTriggered] = useState(false)

  const { data: reportRes, isFetching, refetch } = useQuery({
    queryKey: ['daily-report'],
    queryFn: () => request.get('/ai/report/daily?market=A_SHARE'),
    staleTime: 1000 * 60 * 30,
    retry: false,
    enabled: false,  // 禁止自动请求，手动点击触发
  })

  const report = reportRes?.data

  const handleGenerate = () => {
    setTriggered(true)
    refetch()
  }

  return (
    <Card
      title={
        <Space>
          <span style={{ color: '#00d4aa' }}>🤖</span>
          <span style={{ color: '#e2e8f0', fontSize: 14 }}>AI 今日市场解读</span>
        </Space>
      }
      style={{ background: '#1e293b', border: '1px solid #334155', borderRadius: 12, height: '100%' }}
      styles={cardStyles}
    >
      {isFetching ? (
        <div style={{ textAlign: 'center', padding: '48px 0', color: '#64748b' }}>
          <div style={{ fontSize: 28, marginBottom: 12 }}>🤖</div>
          <div style={{ marginBottom: 4 }}>AI 正在分析市场...</div>
          <div style={{ fontSize: 12 }}>预计需要 10-30 秒</div>
        </div>
      ) : report ? (
        <div style={{
          color: '#cbd5e1',
          fontSize: 14,
          lineHeight: '1.8',
          whiteSpace: 'pre-wrap',
          maxHeight: 340,
          overflow: 'auto',
        }}>
          {report.result || String(report)}
        </div>
      ) : (
        <div style={{ color: '#64748b', textAlign: 'center', padding: '40px 0' }}>
          <div style={{ fontSize: 36, marginBottom: 12 }}>🤖</div>
          <div style={{ marginBottom: 20, fontSize: 14 }}>点击生成今日 AI 市场解读</div>
          <button
            onClick={handleGenerate}
            disabled={triggered && isFetching}
            style={{
              background: 'linear-gradient(135deg, #00d4aa, #0ea5e9)',
              border: 'none',
              borderRadius: 8,
              color: '#fff',
              padding: '8px 28px',
              fontSize: 14,
              cursor: 'pointer',
              fontWeight: 600,
            }}
          >
            生成 AI 解读
          </button>
          <div style={{ fontSize: 11, marginTop: 10, color: '#475569' }}>由 Claude AI 驱动</div>
        </div>
      )}
    </Card>
  )
}

// ===================== 北向资金动态 =====================
function NorthFlowCard() {
  const { data: res, isLoading } = useQuery({
    queryKey: ['north-flow'],
    queryFn: () => request.get('/market/north-flow'),
    refetchInterval: 5 * 60 * 1000,
    staleTime: 4 * 60 * 1000,
    retry: false,
  })

  const flow: NorthFlowData | null = res?.data || null

  // 今日净买额：盘中有值，收盘后为 null
  const hasLiveNet = flow?.total_net != null
  const isIn = (flow?.total_net ?? 0) >= 0
  const flowColor = isIn ? '#ef4444' : '#22c55e'
  const flowLabel = isIn ? '净流入' : '净流出'

  return (
    <Card
      title={
        <Space>
          <BankOutlined style={{ color: '#f59e0b' }} />
          <span style={{ color: '#e2e8f0', fontSize: 14 }}>北向资金动态</span>
          {flow?.trade_date && (
            <Text style={{ color: '#475569', fontSize: 11 }}>{flow.trade_date}</Text>
          )}
        </Space>
      }
      style={{ background: '#1e293b', border: '1px solid #334155', borderRadius: 12 }}
      styles={cardStyles}
    >
      {isLoading ? (
        <div style={{ textAlign: 'center', padding: '32px 0', color: '#64748b', fontSize: 13 }}>
          北向资金数据加载中...
        </div>
      ) : flow ? (
        <div>
          {/* 今日合计净买额（盘中实时；收盘后显示今日成交总额） */}
          <div style={{ textAlign: 'center', paddingBottom: 16, borderBottom: '1px solid #1e3a5f' }}>
            {hasLiveNet ? (
              <>
                <div style={{ fontSize: 38, color: flowColor, fontWeight: 700, fontVariantNumeric: 'tabular-nums', lineHeight: 1.2 }}>
                  {`${(flow.total_net! > 0) ? '+' : ''}${flow.total_net!.toFixed(2)}`}
                  <span style={{ fontSize: 16, marginLeft: 4 }}>亿</span>
                </div>
                <div style={{ color: '#94a3b8', fontSize: 13, marginTop: 4 }}>今日北向资金{flowLabel}</div>
              </>
            ) : (
              <>
                <div style={{ fontSize: 32, color: '#e2e8f0', fontWeight: 700, fontVariantNumeric: 'tabular-nums', lineHeight: 1.2 }}>
                  {flow.today_deal != null ? flow.today_deal.toFixed(2) : '--'}
                  <span style={{ fontSize: 16, marginLeft: 4, color: '#94a3b8' }}>亿</span>
                </div>
                <div style={{ color: '#94a3b8', fontSize: 13, marginTop: 4 }}>今日北向成交总额</div>
                <div style={{ color: '#475569', fontSize: 11, marginTop: 2 }}>净买额收盘后不可用（东方财富政策）</div>
              </>
            )}
          </div>

          {/* 沪/深分拆（盘中显示净买额，收盘后显示 -- ） */}
          <Row gutter={16} style={{ marginTop: 14, marginBottom: 14 }}>
            <Col span={12}>
              <div style={{ background: '#0f172a', borderRadius: 8, padding: '10px 14px', textAlign: 'center' }}>
                <div style={{ color: '#64748b', fontSize: 11, marginBottom: 4 }}>沪股通</div>
                <div style={{
                  color: hasLiveNet && flow.sh_net != null ? (flow.sh_net >= 0 ? '#ef4444' : '#22c55e') : '#64748b',
                  fontWeight: 700, fontSize: 16, fontVariantNumeric: 'tabular-nums',
                }}>
                  {hasLiveNet && flow.sh_net != null
                    ? `${flow.sh_net > 0 ? '+' : ''}${flow.sh_net.toFixed(2)}亿`
                    : '--'}
                </div>
              </div>
            </Col>
            <Col span={12}>
              <div style={{ background: '#0f172a', borderRadius: 8, padding: '10px 14px', textAlign: 'center' }}>
                <div style={{ color: '#64748b', fontSize: 11, marginBottom: 4 }}>深股通</div>
                <div style={{
                  color: hasLiveNet && flow.sz_net != null ? (flow.sz_net >= 0 ? '#ef4444' : '#22c55e') : '#64748b',
                  fontWeight: 700, fontSize: 16, fontVariantNumeric: 'tabular-nums',
                }}>
                  {hasLiveNet && flow.sz_net != null
                    ? `${flow.sz_net > 0 ? '+' : ''}${flow.sz_net.toFixed(2)}亿`
                    : '--'}
                </div>
              </div>
            </Col>
          </Row>

          {/* 近5日历史（展示北向成交总额，这是真实数据） */}
          {flow.history && flow.history.length > 0 && (
            <div>
              <Text style={{ color: '#64748b', fontSize: 12, display: 'block', marginBottom: 8 }}>
                近5日成交额（亿元）
              </Text>
              {[...flow.history].reverse().map((h, i) => {
                const val = h.deal_amt
                const maxVal = Math.max(...flow.history.map(x => x.deal_amt), 1)
                const barWidth = `${Math.round(val / maxVal * 100)}%`
                const barColor = '#3b82f6'  // 成交总额用蓝色（中性）
                return (
                  <div key={i} style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 6 }}>
                    <Text style={{ color: '#64748b', fontSize: 11, width: 40, flexShrink: 0 }}>
                      {h.date.slice(5)}
                    </Text>
                    <div style={{ flex: 1, background: '#0f172a', borderRadius: 3, height: 14, overflow: 'hidden' }}>
                      <div style={{ width: barWidth, height: '100%', background: barColor, borderRadius: 3, opacity: 0.75 }} />
                    </div>
                    <Text style={{ color: '#94a3b8', fontSize: 11, width: 54, textAlign: 'right', flexShrink: 0, fontVariantNumeric: 'tabular-nums' }}>
                      {val.toFixed(1)}
                    </Text>
                    {h.top_stock && (
                      <Text style={{ color: '#475569', fontSize: 10, width: 56, flexShrink: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                        {h.top_stock}
                      </Text>
                    )}
                  </div>
                )
              })}
            </div>
          )}

          <div style={{ marginTop: 12, borderTop: '1px solid #1e293b', paddingTop: 8 }}>
            <Text style={{ color: '#334155', fontSize: 11 }}>
              数据来源：东方财富 · 沪深港通 · {hasLiveNet ? '实时净买额' : '历史成交额'}
            </Text>
          </div>
        </div>
      ) : (
        <div style={{ textAlign: 'center', padding: '32px 0', color: '#64748b' }}>
          <div style={{ fontSize: 28, marginBottom: 8 }}>🏦</div>
          <div>暂无北向资金数据</div>
        </div>
      )}
    </Card>
  )
}
