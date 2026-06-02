import { useState, useMemo } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { Row, Col, Card, Typography, Tag, Button, Space, Statistic, Modal } from 'antd'
import { ArrowLeftOutlined, StarOutlined, RobotOutlined, LineChartOutlined } from '@ant-design/icons'
import { useQuery } from '@tanstack/react-query'
import ReactECharts from 'echarts-for-react'
import request from '@/api/request'

const { Title, Text } = Typography

// ── MA 均线计算 ──────────────────────────────────────────────
function calcMA(data: number[], period: number): (number | null)[] {
  return data.map((_, i) => {
    if (i < period - 1) return null
    const sum = data.slice(i - period + 1, i + 1).reduce((a, b) => a + b, 0)
    return Math.round((sum / period) * 100) / 100
  })
}

export default function StockDetail() {
  // React Router v6 对带点号路径参数有截断问题
  const { symbol: symBase, ext } = useParams<{ symbol: string; ext?: string }>()
  const symbol = ext ? `${symBase}.${ext}` : symBase
  const navigate = useNavigate()

  // 分时 Modal 状态
  const [intradayOpen, setIntradayOpen] = useState(false)
  const [intradayDate, setIntradayDate] = useState<string>('')

  const isAShare = symbol?.endsWith('.SH') || symbol?.endsWith('.SZ')

  const { data: quoteRes } = useQuery({
    queryKey: ['quote', symbol],
    queryFn: () => request.get(`/market/quote/${symbol}`),
    refetchInterval: 15000,
    enabled: !!symbol,
    retry: false,
  })

  const { data: klineRes, isLoading: klineLoading } = useQuery({
    queryKey: ['kline', symbol, '1d'],
    queryFn: () => request.get(`/market/kline/${symbol}?frequency=1d&limit=300`),
    enabled: !!symbol,
    retry: false,
  })

  const { data: scoreRes } = useQuery({
    queryKey: ['ai-score', symbol],
    queryFn: () => request.get(`/ai/score/${symbol}`),
    staleTime: 1000 * 60 * 10,
    enabled: !!symbol,
    retry: false,
  })

  // 分时数据（仅 Modal 打开时才加载）
  const { data: intradayRes, isLoading: intradayLoading } = useQuery({
    queryKey: ['intraday', symbol, intradayDate],
    queryFn: () => request.get(`/market/intraday/${symbol}?date=${intradayDate}`),
    enabled: intradayOpen && !!symbol && !!intradayDate,
    retry: false,
    staleTime: 60000,
  })

  const quote = quoteRes?.data
  const klineData: any[] = klineRes?.data || []
  const score = scoreRes?.data
  const intradayData: any[] = intradayRes?.data || []

  // 读取投资分析助手最新分析结果（localStorage quant_invest_tasks_v2）
  const iaScore = useMemo(() => {
    try {
      const tasks = JSON.parse(localStorage.getItem('quant_invest_tasks_v2') ?? '[]')
      // 找同一标的最新 completed 任务
      const matched = tasks.find(
        (t: any) => t.symbol === symbol && t.status === 'completed' && t.overall_score !== undefined
      )
      return matched ? { overall_score: matched.overall_score as number, rating: matched.rating as string } : null
    } catch { return null }
  }, [symbol])

  const priceUp = (quote?.pct_change ?? 0) >= 0
  const priceColor = isAShare ? (priceUp ? '#ef4444' : '#22c55e') : (priceUp ? '#22c55e' : '#ef4444')

  // ── MA 均线数据 ──────────────────────────────────────────
  const closes = klineData.map((d: any) => d.close)
  const ma5  = calcMA(closes, 5)
  const ma10 = calcMA(closes, 10)
  const ma20 = calcMA(closes, 20)

  // ── K 线图配置（含均线 + 点击跳分时）──────────────────────
  const klineOption = {
    backgroundColor: 'transparent',
    grid: [
      { left: 60, right: 20, top: 20, bottom: 80 },
      { left: 60, right: 20, top: '75%', bottom: 30 },
    ],
    xAxis: [
      {
        type: 'category',
        data: klineData.map((d: any) => (d.time || d.date || '').split('T')[0]),
        gridIndex: 0,
        axisLabel: { color: '#64748b', fontSize: 11 },
        axisLine: { lineStyle: { color: '#334155' } },
        splitLine: { show: false },
      },
      {
        type: 'category',
        gridIndex: 1,
        data: klineData.map((d: any) => (d.time || d.date || '').split('T')[0]),
        show: false,
      },
    ],
    yAxis: [
      {
        type: 'value',
        gridIndex: 0,
        axisLabel: { color: '#64748b', fontSize: 11 },
        axisLine: { lineStyle: { color: '#334155' } },
        splitLine: { lineStyle: { color: '#1e293b' } },
      },
      {
        type: 'value',
        gridIndex: 1,
        axisLabel: { color: '#64748b', fontSize: 10 },
        splitLine: { lineStyle: { color: '#1e293b' } },
      },
    ],
    series: [
      // K 线蜡烛图
      {
        name: 'K线',
        type: 'candlestick',
        data: klineData.map((d: any) => [d.open, d.close, d.low, d.high]),
        xAxisIndex: 0,
        yAxisIndex: 0,
        itemStyle: {
          color: '#ef4444',        // 阳线
          color0: '#22c55e',       // 阴线
          borderColor: '#ef4444',
          borderColor0: '#22c55e',
        },
      },
      // MA5
      {
        name: 'MA5',
        type: 'line',
        data: ma5,
        xAxisIndex: 0,
        yAxisIndex: 0,
        smooth: true,
        symbol: 'none',
        lineStyle: { color: '#f59e0b', width: 1.2 },
        z: 2,
      },
      // MA10
      {
        name: 'MA10',
        type: 'line',
        data: ma10,
        xAxisIndex: 0,
        yAxisIndex: 0,
        smooth: true,
        symbol: 'none',
        lineStyle: { color: '#3b82f6', width: 1.2 },
        z: 2,
      },
      // MA20
      {
        name: 'MA20',
        type: 'line',
        data: ma20,
        xAxisIndex: 0,
        yAxisIndex: 0,
        smooth: true,
        symbol: 'none',
        lineStyle: { color: '#a855f7', width: 1.2 },
        z: 2,
      },
      // 成交量柱
      {
        name: '成交量',
        type: 'bar',
        data: klineData.map((d: any) => d.volume),
        xAxisIndex: 1,
        yAxisIndex: 1,
        itemStyle: {
          color: (params: any) => {
            const d = klineData[params.dataIndex]
            return d?.close >= d?.open ? '#ef4444' : '#22c55e'
          },
          opacity: 0.8,
        },
      },
    ],
    legend: {
      data: ['MA5', 'MA10', 'MA20'],
      top: 4,
      right: 20,
      itemHeight: 8,
      itemWidth: 20,
      textStyle: { color: '#94a3b8', fontSize: 11 },
    },
    tooltip: {
      trigger: 'axis',
      backgroundColor: '#1e293b',
      borderColor: '#334155',
      textStyle: { color: '#e2e8f0', fontSize: 12 },
      formatter: (params: any[]) => {
        const bar = params.find((p: any) => p.seriesType === 'candlestick')
        if (!bar) return ''
        const idx = bar.dataIndex
        // 直接从原始数据取值，避免 ECharts 内部 bar.data 格式不一致问题
        const d = klineData[idx]
        if (!d) return ''
        const { open, high, low, close, volume: vol } = d
        const maVals = [
          ma5[idx]  != null ? `<span style="color:#f59e0b">MA5: ${ma5[idx]}</span>` : '',
          ma10[idx] != null ? `<span style="color:#3b82f6">MA10: ${ma10[idx]}</span>` : '',
          ma20[idx] != null ? `<span style="color:#a855f7">MA20: ${ma20[idx]}</span>` : '',
        ].filter(Boolean).join('　')
        return `
          <div style="line-height:1.8">
            <div style="color:#94a3b8">${bar.name}</div>
            <div>开: ${open}　高: ${high}</div>
            <div>低: ${low}　收: <b style="color:${close >= open ? '#ef4444' : '#22c55e'}">${close}</b></div>
            <div>量: ${vol?.toLocaleString() ?? '--'}</div>
            ${maVals ? `<div style="margin-top:4px">${maVals}</div>` : ''}
            <div style="margin-top:6px;color:#00d4aa;font-size:11px;cursor:pointer">📈 点击查看分时图</div>
          </div>
        `
      },
    },
    dataZoom: [
      { type: 'inside', xAxisIndex: [0, 1], start: 60, end: 100 },
      {
        type: 'slider', xAxisIndex: [0, 1], start: 60, end: 100, height: 20, bottom: 5,
        handleStyle: { color: '#334155' }, fillerColor: 'rgba(0,212,170,0.1)',
        borderColor: '#334155', textStyle: { color: '#64748b' },
      },
    ],
  }

  // ── 分时图 ECharts 配置 ──────────────────────────────────
  const intradayOption = {
    backgroundColor: 'transparent',
    grid: [
      { left: 60, right: 20, top: 20, bottom: 80 },
      { left: 60, right: 20, top: '75%', bottom: 30 },
    ],
    xAxis: [
      {
        type: 'category',
        data: intradayData.map((d: any) => d.time.slice(11, 16)),  // HH:mm
        gridIndex: 0,
        axisLabel: { color: '#64748b', fontSize: 10 },
        axisLine: { lineStyle: { color: '#334155' } },
        splitLine: { show: false },
      },
      {
        type: 'category',
        gridIndex: 1,
        data: intradayData.map((d: any) => d.time.slice(11, 16)),
        show: false,
      },
    ],
    yAxis: [
      {
        type: 'value',
        gridIndex: 0,
        axisLabel: { color: '#64748b', fontSize: 10 },
        axisLine: { lineStyle: { color: '#334155' } },
        splitLine: { lineStyle: { color: '#1e293b' } },
        scale: true,
      },
      {
        type: 'value',
        gridIndex: 1,
        axisLabel: { color: '#64748b', fontSize: 10 },
        splitLine: { lineStyle: { color: '#1e293b' } },
      },
    ],
    series: [
      // 分时 K 线
      {
        name: '分时K',
        type: 'candlestick',
        data: intradayData.map((d: any) => [d.open, d.close, d.low, d.high]),
        xAxisIndex: 0,
        yAxisIndex: 0,
        itemStyle: {
          color: '#ef4444', color0: '#22c55e',
          borderColor: '#ef4444', borderColor0: '#22c55e',
        },
      },
      // MA5（分时内的均价线）
      {
        name: 'MA5',
        type: 'line',
        data: intradayData.map((d: any) => d.ma5 ?? null),
        xAxisIndex: 0,
        yAxisIndex: 0,
        smooth: true,
        symbol: 'none',
        lineStyle: { color: '#f59e0b', width: 1.2 },
      },
      // 分时量柱
      {
        name: '成交量',
        type: 'bar',
        data: intradayData.map((d: any) => d.volume),
        xAxisIndex: 1,
        yAxisIndex: 1,
        itemStyle: {
          color: (params: any) => {
            const d = intradayData[params.dataIndex]
            return d?.close >= d?.open ? '#ef4444' : '#22c55e'
          },
          opacity: 0.8,
        },
      },
    ],
    tooltip: {
      trigger: 'axis',
      backgroundColor: '#1e293b',
      borderColor: '#334155',
      textStyle: { color: '#e2e8f0', fontSize: 12 },
      formatter: (params: any[]) => {
        const bar = params.find((p: any) => p.seriesType === 'candlestick')
        if (!bar) return ''
        const [open, close, low, high] = bar.data
        const vol = intradayData[bar.dataIndex]?.volume
        return `
          <div style="line-height:1.8">
            <div style="color:#94a3b8">${intradayDate} ${bar.name}</div>
            <div>开: ${open}　高: ${high}</div>
            <div>低: ${low}　收: <b style="color:${close >= open ? '#ef4444' : '#22c55e'}">${close}</b></div>
            <div>量: ${vol?.toLocaleString() ?? '--'}</div>
          </div>
        `
      },
    },
    dataZoom: [
      { type: 'inside', xAxisIndex: [0, 1] },
      {
        type: 'slider', xAxisIndex: [0, 1], height: 20, bottom: 5,
        handleStyle: { color: '#334155' }, fillerColor: 'rgba(0,212,170,0.1)',
        borderColor: '#334155', textStyle: { color: '#64748b' },
      },
    ],
  }

  // ── 点击 K 线柱处理 ──────────────────────────────────────
  const onKlineClick = (params: any) => {
    if (params.seriesType === 'candlestick') {
      const date = klineData[params.dataIndex]?.time
      if (date) {
        setIntradayDate(date.slice(0, 10))
        setIntradayOpen(true)
      }
    }
  }

  return (
    <div style={{ padding: '24px 28px' }}>
      {/* 返回 */}
      <Button
        type="text"
        icon={<ArrowLeftOutlined />}
        onClick={() => navigate('/market')}
        style={{ color: '#64748b', marginBottom: 16, padding: 0 }}
      >
        返回行情列表
      </Button>

      {/* 股票标题 */}
      <div style={{ marginBottom: 20 }}>
        <Space align="center" size={12}>
          {quote?.name && (
            <Title level={3} style={{ color: '#e2e8f0', margin: 0 }}>{quote.name}</Title>
          )}
          <Title level={4} style={{ color: '#64748b', margin: 0, fontWeight: 400 }}>{symbol}</Title>
          <Tag color={isAShare ? 'blue' : 'purple'}>{isAShare ? 'A股' : '美股'}</Tag>
        </Space>
        {quote && (
          <div style={{ marginTop: 8 }}>
            <Space size={24}>
              <Text style={{ color: priceColor, fontSize: 32, fontWeight: 700 }}>
                {quote.price?.toFixed(2) ?? '--'}
              </Text>
              <Text style={{ color: priceColor, fontSize: 18 }}>
                {priceUp ? '+' : ''}{quote.change?.toFixed(2)} ({priceUp ? '+' : ''}{quote.pct_change?.toFixed(2)}%)
              </Text>
            </Space>
          </div>
        )}
      </div>

      <Row gutter={[20, 20]}>
        {/* K 线图 */}
        <Col xs={24} lg={16}>
          <Card
            title={<Text style={{ color: '#e2e8f0' }}>K线图</Text>}
            extra={
              <Space align="center">
                {/* 均线图例 */}
                <Space size={8} style={{ marginRight: 8 }}>
                  {[
                    { label: 'MA5',  color: '#f59e0b' },
                    { label: 'MA10', color: '#3b82f6' },
                    { label: 'MA20', color: '#a855f7' },
                  ].map(({ label, color }) => (
                    <Space key={label} size={4}>
                      <div style={{ width: 16, height: 2, background: color, borderRadius: 1 }} />
                      <Text style={{ color, fontSize: 11 }}>{label}</Text>
                    </Space>
                  ))}
                </Space>
                {['1d', '5m', '30m'].map(f => (
                  <Button key={f} size="small" style={{ fontSize: 12 }}>{f}</Button>
                ))}
              </Space>
            }
            style={{ background: '#1e293b', border: '1px solid #334155', borderRadius: 12 }}
            styles={{ header: { borderBottom: '1px solid #334155' } }}
          >
            {klineLoading ? (
              <div style={{ textAlign: 'center', padding: 60, color: '#64748b' }}>K线数据加载中...</div>
            ) : (
              <>
                <div style={{ color: '#475569', fontSize: 11, marginBottom: 4, textAlign: 'right' }}>
                  点击任意 K 线柱可查看当日 5 分钟分时图
                </div>
                <ReactECharts
                  option={klineOption}
                  style={{ height: 420 }}
                  onEvents={{ click: onKlineClick }}
                />
              </>
            )}
          </Card>
        </Col>

        {/* AI 评分 */}
        <Col xs={24} lg={8}>
          <Card
            title={<Space><RobotOutlined style={{ color: '#00d4aa' }} /><Text style={{ color: '#e2e8f0' }}>AI 综合评分</Text></Space>}
            style={{ background: '#1e293b', border: '1px solid #334155', borderRadius: 12, marginBottom: 20 }}
            styles={{ header: { borderBottom: '1px solid #334155' } }}
          >
            {score ? (
              <div>
                <div style={{ textAlign: 'center', marginBottom: 16 }}>
                  <div style={{ fontSize: 52, fontWeight: 700, color: '#00d4aa' }}>{score.total_score}</div>
                  <div style={{ color: '#94a3b8', fontSize: 12 }}>/ 100</div>
                  <Tag color={score.total_score >= 70 ? 'success' : score.total_score >= 50 ? 'processing' : 'error'}
                    style={{ marginTop: 8, fontSize: 14 }}>
                    {score.rating}
                  </Tag>
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>
                  {Object.entries(score.detail || {}).map(([key, val]: any) => {
                    const labels: Record<string, string> = {
                      technical: '📈 技术面', fundamental: '💰 基本面',
                      capital: '🏦 资金面', sentiment: '📰 舆情面',
                    }
                    return (
                      <div key={key} style={{ background: '#0f172a', borderRadius: 8, padding: '10px 14px' }}>
                        <Text style={{ color: '#64748b', fontSize: 11 }}>{labels[key]}</Text>
                        <div style={{ color: val >= 70 ? '#22c55e' : val >= 50 ? '#f59e0b' : '#ef4444', fontWeight: 700, fontSize: 20 }}>
                          {val}
                        </div>
                      </div>
                    )
                  })}
                </div>
                <div style={{ marginTop: 12, padding: '10px 12px', background: '#0f172a', borderRadius: 8 }}>
                  <Text style={{ color: '#00d4aa', fontSize: 13 }}>💡 {score.recommendation}</Text>
                </div>
                {/* 投资分析助手评分叠加展示 */}
                {iaScore && (
                  <div style={{ marginTop: 12, padding: '10px 14px', background: '#0f172a', borderRadius: 8, border: '1px solid #00d4aa30' }}>
                    <Text style={{ color: '#64748b', fontSize: 11, display: 'block', marginBottom: 6 }}>🤖 投资分析助手综合评分</Text>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                      <Text style={{ color: '#00d4aa', fontWeight: 700, fontSize: 26, lineHeight: 1 }}>{iaScore.overall_score}</Text>
                      <Text style={{ color: '#64748b', fontSize: 12 }}>/100</Text>
                      {iaScore.rating && (
                        <Tag
                          style={{
                            marginLeft: 4,
                            background: (() => {
                              const c: Record<string,string> = { '强烈推荐':'#22c55e','推荐':'#00d4aa','中性':'#f59e0b','谨慎':'#f97316','不推荐':'#ef4444' }
                              return `${c[iaScore.rating] ?? '#64748b'}20`
                            })(),
                            borderColor: (() => {
                              const c: Record<string,string> = { '强烈推荐':'#22c55e','推荐':'#00d4aa','中性':'#f59e0b','谨慎':'#f97316','不推荐':'#ef4444' }
                              return c[iaScore.rating] ?? '#64748b'
                            })(),
                            color: (() => {
                              const c: Record<string,string> = { '强烈推荐':'#22c55e','推荐':'#00d4aa','中性':'#f59e0b','谨慎':'#f97316','不推荐':'#ef4444' }
                              return c[iaScore.rating] ?? '#64748b'
                            })(),
                            fontSize: 12, fontWeight: 600,
                          }}
                        >
                          {iaScore.rating}
                        </Tag>
                      )}
                    </div>
                    <Text style={{ color: '#475569', fontSize: 10, display: 'block', marginTop: 5 }}>来自六维深度分析 · 点击「AI 深度分析」查看详细报告</Text>
                  </div>
                )}
              </div>
            ) : (
              <div style={{ textAlign: 'center', padding: 20, color: '#64748b', fontSize: 13 }}>
                AI 评分计算中...
              </div>
            )}
          </Card>

          {/* 操作按钮 */}
          <Card style={{ background: '#1e293b', border: '1px solid #334155', borderRadius: 12 }}>
            <Space direction="vertical" style={{ width: '100%' }} size={10}>
              <Button
                block
                icon={<RobotOutlined />}
                style={{ background: '#00d4aa', borderColor: '#00d4aa', color: '#000', fontWeight: 600 }}
                onClick={() => navigate(`/investment-analyst?symbol=${symbol}&name=${encodeURIComponent(quote?.name ?? '')}`)}
              >
                AI 深度分析
              </Button>
              <Button
                block
                icon={<LineChartOutlined />}
                style={{ borderColor: '#334155', color: '#e2e8f0' }}
                onClick={() => navigate('/strategy')}
              >
                创建策略
              </Button>
              <Button block icon={<StarOutlined />} style={{ borderColor: '#334155', color: '#f59e0b' }}>
                加入自选
              </Button>
            </Space>
          </Card>
        </Col>
      </Row>

      {/* ── 分时图 Modal ────────────────────────────────────── */}
      <Modal
        open={intradayOpen}
        onCancel={() => setIntradayOpen(false)}
        footer={null}
        width={860}
        title={
          <Space>
            <Text style={{ color: '#e2e8f0', fontSize: 15 }}>
              {symbol} · {intradayDate} · 5分钟分时图
            </Text>
          </Space>
        }
        styles={{
          content: { background: '#1e293b', border: '1px solid #334155', borderRadius: 12, padding: 0 },
          header: { background: '#1e293b', borderBottom: '1px solid #334155', borderRadius: '12px 12px 0 0', padding: '14px 20px' },
          body: { padding: '16px 20px 20px' },
          mask: { backdropFilter: 'blur(2px)' },
        }}
      >
        {intradayLoading ? (
          <div style={{ textAlign: 'center', padding: '60px 0', color: '#64748b', fontSize: 13 }}>
            分时数据加载中...
          </div>
        ) : intradayData.length > 0 ? (
          <ReactECharts option={intradayOption} style={{ height: 400 }} />
        ) : (
          <div style={{ textAlign: 'center', padding: '60px 0', color: '#64748b' }}>
            <div style={{ fontSize: 28, marginBottom: 8 }}>📉</div>
            <div>暂无 {intradayDate} 的分时数据</div>
            <div style={{ fontSize: 12, marginTop: 4 }}>（历史数据通常保留最近 3-5 个交易日）</div>
          </div>
        )}
      </Modal>
    </div>
  )
}
