import { useState, useEffect } from 'react'
import {
  Row, Col, Card, Form, Input, Select, DatePicker, InputNumber,
  Button, Typography, Tag, Table, Alert, Progress, message, Tabs
} from 'antd'
import {
  ExperimentOutlined, PlayCircleOutlined, CheckCircleOutlined,
  ClockCircleOutlined, WarningOutlined, LineChartOutlined, AreaChartOutlined,
} from '@ant-design/icons'
import { useQuery, useMutation } from '@tanstack/react-query'
import { useLocation } from 'react-router-dom'
import ReactECharts from 'echarts-for-react'
import dayjs from 'dayjs'
import request from '@/api/request'

const { Title, Text } = Typography
const { RangePicker } = DatePicker

// ── 类型 ────────────────────────────────────────────────────────────
interface KlineBar { date: string; open: number; high: number; low: number; close: number; volume: number }
interface TradeSignal { date: string; side: 'buy' | 'sell'; price: number; index: number }

interface ExtraMetrics {
  sortino_ratio?: number | null
  calmar_ratio?: number | null
  kelly_criterion?: number | null
  var_95?: number | null
  sqn?: number | null
}

interface BacktestResult {
  task_id: string
  status: 'pending' | 'running' | 'completed' | 'failed'
  progress?: number
  result?: {
    total_return: number
    annual_return: number
    max_drawdown: number
    sharpe_ratio: number
    win_rate: number
    total_trades: number
    profit_factor: number
    equity_curve: Array<{ date: string; value: number }>
    trade_records: any[]
    kline_data?: KlineBar[]
    kline_ma?: { ma5: (number | null)[]; ma20: (number | null)[]; ma60: (number | null)[] }
    trade_signals?: TradeSignal[]
    extra_metrics?: ExtraMetrics
    data_source?: 'real' | 'simulated'
  }
  error?: string
}

// ── 状态标签 ──────────────────────────────────────────────────────
function StatusBadge({ status }: { status: string }) {
  const map: Record<string, { color: string; icon: React.ReactNode; label: string }> = {
    pending: { color: '#f59e0b', icon: <ClockCircleOutlined />, label: '排队中' },
    running: { color: '#0ea5e9', icon: <PlayCircleOutlined />, label: '运行中' },
    completed: { color: '#22c55e', icon: <CheckCircleOutlined />, label: '已完成' },
    failed: { color: '#ef4444', icon: <WarningOutlined />, label: '失败' },
  }
  const cfg = map[status] || map.pending
  return (
    <Tag icon={cfg.icon} style={{ color: cfg.color, borderColor: cfg.color, background: `${cfg.color}15` }}>
      {cfg.label}
    </Tag>
  )
}

// ── K 线趋势图（含均线 + 买卖点标注）────────────────────────────
function KlineChart({ klineData, ma, signals }: {
  klineData: KlineBar[]
  ma: { ma5: (number | null)[]; ma20: (number | null)[]; ma60: (number | null)[] }
  signals: TradeSignal[]
}) {
  if (!klineData.length) return <div style={{ color: '#475569', textAlign: 'center', padding: 40 }}>暂无K线数据</div>

  const dates = klineData.map(d => d.date)
  // ECharts candlestick 数据格式：[open, close, low, high]
  const ohlc = klineData.map(d => [d.open, d.close, d.low, d.high])

  // 买卖点 markPoint 数据
  const buyPoints = signals
    .filter(s => s.side === 'buy')
    .map(s => ({
      coord: [s.date, s.price],
      value: '买',
      itemStyle: { color: '#ef4444' },
      label: { color: '#fff', fontSize: 10, fontWeight: 700 },
    }))
  const sellPoints = signals
    .filter(s => s.side === 'sell')
    .map(s => ({
      coord: [s.date, s.price],
      value: '卖',
      itemStyle: { color: '#22c55e' },
      label: { color: '#fff', fontSize: 10, fontWeight: 700 },
    }))

  const option = {
    backgroundColor: 'transparent',
    animation: false,
    legend: {
      data: ['K线', 'MA5', 'MA20', 'MA60'],
      textStyle: { color: '#94a3b8', fontSize: 11 },
      top: 4,
    },
    grid: [
      { left: 60, right: 16, top: 40, bottom: 80 },
      { left: 60, right: 16, height: 40, bottom: 30 },
    ],
    xAxis: [
      {
        type: 'category',
        data: dates,
        scale: true,
        boundaryGap: false,
        axisLine: { lineStyle: { color: '#334155' } },
        axisLabel: { color: '#64748b', fontSize: 10, rotate: 30 },
        splitLine: { show: false },
        gridIndex: 0,
      },
      {
        type: 'category',
        data: dates,
        scale: true,
        boundaryGap: false,
        axisLine: { lineStyle: { color: '#334155' } },
        axisLabel: { show: false },
        gridIndex: 1,
      },
    ],
    yAxis: [
      {
        scale: true,
        splitLine: { lineStyle: { color: '#1e293b' } },
        axisLabel: { color: '#64748b', fontSize: 10 },
        gridIndex: 0,
      },
      {
        scale: true,
        splitLine: { show: false },
        axisLabel: { color: '#64748b', fontSize: 10 },
        gridIndex: 1,
      },
    ],
    dataZoom: [
      { type: 'inside', xAxisIndex: [0, 1], start: 0, end: 100 },
      { type: 'slider', xAxisIndex: [0, 1], bottom: 0, height: 20, borderColor: '#334155', fillerColor: 'rgba(0,212,170,0.1)', textStyle: { color: '#64748b', fontSize: 10 } },
    ],
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'cross' },
      backgroundColor: '#1e293b',
      borderColor: '#334155',
      textStyle: { color: '#e2e8f0', fontSize: 11 },
      formatter: (params: any[]) => {
        const kp = params.find(p => p.seriesName === 'K线')
        if (!kp) return ''
        // kp.data 格式为 [dataIndex, open, close, low, high]，第0位是行号，从第1位起取值
        const raw = kp.data as number[]
        const o = raw[1], c = raw[2], l = raw[3], h = raw[4]
        const color = c >= o ? '#ef4444' : '#22c55e'
        let html = `<div style="font-weight:600;margin-bottom:4px">${kp.axisValue}</div>`
        html += `<div>开: <span style="color:${color}">${o?.toFixed(2)}</span> &nbsp; 高: <span style="color:${color}">${h?.toFixed(2)}</span></div>`
        html += `<div>低: <span style="color:${color}">${l?.toFixed(2)}</span> &nbsp; 收: <span style="color:${color}">${c?.toFixed(2)}</span></div>`
        params.filter(p => ['MA5', 'MA20', 'MA60'].includes(p.seriesName)).forEach(p => {
          if (p.data != null) html += `<div>${p.seriesName}: ${p.data}</div>`
        })
        return html
      },
    },
    series: [
      {
        name: 'K线',
        type: 'candlestick',
        xAxisIndex: 0,
        yAxisIndex: 0,
        data: ohlc,
        itemStyle: {
          color: '#ef4444',        // 阳线：红色
          color0: '#22c55e',       // 阴线：绿色
          borderColor: '#ef4444',
          borderColor0: '#22c55e',
        },
        markPoint: {
          symbol: 'pin',
          symbolSize: 32,
          data: [...buyPoints, ...sellPoints],
        },
      },
      {
        name: 'MA5',
        type: 'line',
        xAxisIndex: 0,
        yAxisIndex: 0,
        data: ma.ma5,
        smooth: true,
        lineStyle: { color: '#f59e0b', width: 1.5 },
        showSymbol: false,
        connectNulls: true,
      },
      {
        name: 'MA20',
        type: 'line',
        xAxisIndex: 0,
        yAxisIndex: 0,
        data: ma.ma20,
        smooth: true,
        lineStyle: { color: '#0ea5e9', width: 1.5 },
        showSymbol: false,
        connectNulls: true,
      },
      {
        name: 'MA60',
        type: 'line',
        xAxisIndex: 0,
        yAxisIndex: 0,
        data: ma.ma60,
        smooth: true,
        lineStyle: { color: '#a78bfa', width: 1.5 },
        showSymbol: false,
        connectNulls: true,
      },
      {
        name: '成交量',
        type: 'bar',
        xAxisIndex: 1,
        yAxisIndex: 1,
        data: klineData.map((d, i) => ({
          value: d.volume,
          itemStyle: { color: d.close >= d.open ? '#ef444466' : '#22c55e66' },
        })),
        barMaxWidth: 8,
      },
    ],
  }

  return <ReactECharts option={option} style={{ height: 380 }} notMerge />
}

// ── 主页面 ──────────────────────────────────────────────────────────
export default function BacktestReport() {
  const location = useLocation()
  const [form] = Form.useForm()
  const [taskId, setTaskId] = useState<string | null>(null)
  const [polling, setPolling] = useState(false)

  // 从 URL 获取 strategy_id
  const params = new URLSearchParams(location.search)
  const presetStrategyId = params.get('strategy_id')

  // 获取策略列表（含中文名）
  const { data: strategiesRes } = useQuery({
    queryKey: ['strategies-simple'],
    queryFn: () => request.get('/strategy/?page_size=100'),
  })
  const strategies = strategiesRes?.data?.items || []

  // Select options：label = 中文名称，value = strategy_id
  const strategyOptions = strategies.map((s: any) => ({
    value: s.strategy_id,
    label: s.name,           // 中文名如「双均线交叉策略」
    title: s.strategy_id,   // hover 时显示 ID
  }))

  // 提交回测
  const submitMut = useMutation({
    mutationFn: (values: any) => request.post('/backtest/submit', {
      strategy_id: values.strategy_id,
      symbol: values.symbol,
      start_date: values.dateRange?.[0]?.format('YYYY-MM-DD') || '2025-01-01',
      end_date: values.dateRange?.[1]?.format('YYYY-MM-DD') || '2026-01-01',
      initial_cash: values.initial_cash || 1000000,
      commission: values.commission || 0.001,
    }),
    onSuccess: (res: any) => {
      const id = res.data?.task_id
      if (id) { setTaskId(id); setPolling(true); message.success('回测任务已提交！') }
    },
    onError: (err: any) => message.error(err?.detail || '提交失败'),
  })

  // 轮询结果
  const { data: backtestRes } = useQuery<any>({
    queryKey: ['backtest-result', taskId],
    queryFn: () => request.get(`/backtest/result/${taskId}`),
    enabled: !!taskId && polling,
    refetchInterval: (data: any) => {
      const status = data?.data?.status
      if (status === 'completed' || status === 'failed') { setPolling(false); return false }
      return 2000
    },
  })

  const result: BacktestResult | null = backtestRes?.data || null

  useEffect(() => {
    if (presetStrategyId) form.setFieldValue('strategy_id', presetStrategyId)
  }, [presetStrategyId])

  // ── 资金曲线 ECharts option ────────────────────────────────────
  const equityOption = result?.result?.equity_curve ? {
    backgroundColor: 'transparent',
    grid: { left: 60, right: 20, top: 20, bottom: 40 },
    xAxis: {
      type: 'category',
      data: result.result.equity_curve.map(d => d.date),
      axisLabel: { color: '#64748b', fontSize: 11 },
      axisLine: { lineStyle: { color: '#334155' } },
    },
    yAxis: {
      type: 'value',
      axisLabel: {
        color: '#64748b', fontSize: 11,
        formatter: (v: number) => `${((v / (result.result!.equity_curve[0]?.value || 1000000) - 1) * 100).toFixed(1)}%`,
      },
      splitLine: { lineStyle: { color: '#1e293b' } },
    },
    series: [{
      type: 'line',
      data: result.result.equity_curve.map(d => d.value),
      smooth: true,
      lineStyle: { color: '#00d4aa', width: 2 },
      areaStyle: {
        color: { type: 'linear', x: 0, y: 0, x2: 0, y2: 1,
          colorStops: [{ offset: 0, color: 'rgba(0,212,170,0.3)' }, { offset: 1, color: 'rgba(0,212,170,0.02)' }] },
      },
      itemStyle: { color: '#00d4aa' },
    }],
    tooltip: {
      trigger: 'axis',
      backgroundColor: '#1e293b',
      borderColor: '#334155',
      textStyle: { color: '#e2e8f0' },
      formatter: (params: any[]) => {
        const p = params[0]
        const base = result.result!.equity_curve[0]?.value || 1000000
        const pct = ((p.data / base - 1) * 100).toFixed(2)
        return `${p.name}<br/>净值: ${(p.data / base).toFixed(4)}<br/>收益: ${pct}%`
      },
    },
  } : null

  const tradeColumns = [
    { title: '日期', dataIndex: 'date', key: 'date', render: (v: string) => <Text style={{ color: '#94a3b8', fontSize: 12 }}>{v}</Text> },
    { title: '方向', dataIndex: 'side', key: 'side', render: (v: string) => <Tag color={v === 'buy' ? 'success' : 'error'}>{v === 'buy' ? '买入' : '卖出'}</Tag> },
    { title: '价格', dataIndex: 'price', key: 'price', render: (v: number) => <Text style={{ color: '#e2e8f0' }}>{v?.toFixed(2)}</Text> },
    { title: '数量', dataIndex: 'quantity', key: 'qty', render: (v: number) => <Text style={{ color: '#e2e8f0' }}>{v}</Text> },
    { title: '盈亏', dataIndex: 'pnl', key: 'pnl', render: (v: number) => v != null ? <Text style={{ color: v >= 0 ? '#ef4444' : '#22c55e' }}>{v >= 0 ? '+' : ''}{v?.toFixed(2)}</Text> : <Text style={{ color: '#475569' }}>--</Text> },
  ]

  return (
    <div style={{ padding: '24px 28px' }}>
      <div style={{ marginBottom: 24 }}>
        <Title level={4} style={{ color: '#e2e8f0', margin: 0 }}>
          <ExperimentOutlined style={{ color: '#00d4aa', marginRight: 8 }} />
          策略回测
        </Title>
        <Text style={{ color: '#64748b', fontSize: 12 }}>历史数据回测验证策略效果</Text>
      </div>

      <Row gutter={[20, 20]}>
        {/* ── 左侧：配置面板 ── */}
        <Col xs={24} lg={8}>
          <Card
            title={<Text style={{ color: '#e2e8f0' }}>回测配置</Text>}
            style={{ background: '#1e293b', border: '1px solid #334155', borderRadius: 12 }}
            headStyle={{ borderBottom: '1px solid #334155' }}
          >
            <Form
              form={form}
              layout="vertical"
              onFinish={v => submitMut.mutate(v)}
              initialValues={{
                symbol: '600584.SH',
                dateRange: [dayjs('2025-01-01'), dayjs('2026-05-15')],
                initial_cash: 1000000,
                commission: 0.001,
              }}
            >
              <Form.Item
                name="strategy_id"
                label={<Text style={{ color: '#94a3b8' }}>选择策略</Text>}
                rules={[{ required: true, message: '请选择策略' }]}
              >
                <Select
                  placeholder="请选择策略"
                  showSearch
                  optionFilterProp="label"
                  options={
                    strategyOptions.length > 0
                      ? strategyOptions
                      : [
                          { value: 'ma_cross', label: '双均线交叉策略' },
                          { value: 'rsi_reversal', label: 'RSI 超买超卖策略' },
                          { value: 'macd_cross', label: 'MACD 金叉死叉策略' },
                        ]
                  }
                  // optionRender 让 Select 选中后显示中文名（而非 UUID）
                  optionRender={(opt) => (
                    <div>
                      <div style={{ fontWeight: 600, color: '#e2e8f0' }}>{opt.data.label}</div>
                      <div style={{ fontSize: 11, color: '#475569', fontFamily: 'monospace' }}>
                        {String(opt.data.value).slice(0, 18)}{String(opt.data.value).length > 18 ? '…' : ''}
                      </div>
                    </div>
                  )}
                />
              </Form.Item>

              <Form.Item name="symbol" label={<Text style={{ color: '#94a3b8' }}>标的代码</Text>} rules={[{ required: true }]}>
                <Input placeholder="例：600584.SH 或 AAPL" style={{ background: '#0f172a', borderColor: '#334155', color: '#e2e8f0' }} />
              </Form.Item>

              <Form.Item name="dateRange" label={<Text style={{ color: '#94a3b8' }}>回测区间</Text>} rules={[{ required: true }]}>
                <RangePicker style={{ width: '100%', background: '#0f172a', borderColor: '#334155' }} />
              </Form.Item>

              <Form.Item name="initial_cash" label={<Text style={{ color: '#94a3b8' }}>初始资金（元）</Text>}>
                <InputNumber
                  min={10000} max={100000000} step={100000}
                  style={{ width: '100%', background: '#0f172a' }}
                  formatter={v => `¥ ${v}`.replace(/\B(?=(\d{3})+(?!\d))/g, ',')}
                />
              </Form.Item>

              <Form.Item name="commission" label={<Text style={{ color: '#94a3b8' }}>手续费率</Text>}>
                <InputNumber
                  min={0} max={0.01} step={0.0001}
                  style={{ width: '100%', background: '#0f172a' }}
                  formatter={v => `${((v as number) * 100).toFixed(3)}%`}
                />
              </Form.Item>

              <Button
                type="primary" htmlType="submit" block
                loading={submitMut.isPending}
                icon={<PlayCircleOutlined />}
                style={{ background: '#00d4aa', borderColor: '#00d4aa', color: '#000', fontWeight: 600, height: 44 }}
              >
                开始回测
              </Button>
            </Form>
          </Card>
        </Col>

        {/* ── 右侧：结果展示 ── */}
        <Col xs={24} lg={16}>
          {!taskId && (
            <Card
              style={{ background: '#1e293b', border: '1px solid #334155', borderRadius: 12, textAlign: 'center' }}
              styles={{ body: { padding: 60 } }}
            >
              <ExperimentOutlined style={{ fontSize: 48, color: '#334155' }} />
              <div style={{ color: '#64748b', marginTop: 16 }}>配置参数后点击「开始回测」</div>
              <div style={{ color: '#475569', fontSize: 12, marginTop: 8 }}>
                支持双均线 / RSI / MACD 等策略，A股 T+1 规则内置
              </div>
            </Card>
          )}

          {taskId && result && (
            <>
              {/* 状态 */}
              <div style={{ marginBottom: 16 }}>
                <StatusBadge status={result.status} />
                {result.status === 'running' && (
                  <Progress percent={result.progress || 0} strokeColor="#00d4aa" trailColor="#1e293b" style={{ marginTop: 8 }} />
                )}
                {result.status === 'failed' && (
                  <Alert message={result.error} type="error" style={{ marginTop: 8, background: '#1e293b', borderColor: '#ef4444' }} />
                )}
              </div>

              {result.status === 'completed' && result.result && (
                <>
                  {/* 数据来源标签 */}
                  <div style={{ marginBottom: 12 }}>
                    {result.result.data_source === 'real' ? (
                      <Tag color="#00d4aa" style={{ color: '#000', fontWeight: 600 }}>真实行情数据 · AKQuant 引擎</Tag>
                    ) : (
                      <Tag color="#f59e0b" style={{ color: '#000', fontWeight: 600 }}>模拟数据（AKShare 连接失败，降级）</Tag>
                    )}
                  </div>

                  {/* 指标卡片 */}
                  <Row gutter={[12, 12]} style={{ marginBottom: 16 }}>
                    {[
                      { label: '总收益率', value: result.result.total_return, suffix: '%', color: result.result.total_return >= 0 ? '#ef4444' : '#22c55e' },
                      { label: '年化收益', value: result.result.annual_return, suffix: '%', color: result.result.annual_return >= 0 ? '#ef4444' : '#22c55e' },
                      { label: '最大回撤', value: result.result.max_drawdown, suffix: '%', color: '#f59e0b' },
                      { label: 'Sharpe', value: result.result.sharpe_ratio, suffix: '', color: result.result.sharpe_ratio >= 1 ? '#22c55e' : '#f59e0b' },
                      { label: '胜率', value: result.result.win_rate, suffix: '%', color: '#0ea5e9' },
                      { label: '交易次数', value: result.result.total_trades, suffix: '笔', color: '#94a3b8' },
                      ...(result.result.profit_factor ? [{ label: '盈亏比', value: result.result.profit_factor, suffix: '', color: result.result.profit_factor >= 1.5 ? '#22c55e' : '#f59e0b' }] : []),
                      ...(result.result.extra_metrics?.sortino_ratio != null ? [{ label: 'Sortino', value: result.result.extra_metrics.sortino_ratio, suffix: '', color: '#a78bfa' }] : []),
                      ...(result.result.extra_metrics?.calmar_ratio != null ? [{ label: 'Calmar', value: result.result.extra_metrics.calmar_ratio, suffix: '', color: '#a78bfa' }] : []),
                      ...(result.result.extra_metrics?.kelly_criterion != null ? [{ label: 'Kelly %', value: Number((result.result.extra_metrics.kelly_criterion * 100).toFixed(1)), suffix: '%', color: '#0ea5e9' }] : []),
                    ].map(m => (
                      <Col key={m.label} xs={12} sm={8} md={4}>
                        <Card
                          style={{ background: '#0f172a', border: '1px solid #334155', borderRadius: 8 }}
                          styles={{ body: { padding: '12px 14px' } }}
                        >
                          <div style={{ color: '#64748b', fontSize: 11, marginBottom: 4 }}>{m.label}</div>
                          <div style={{ color: m.color, fontSize: 20, fontWeight: 700, fontVariantNumeric: 'tabular-nums' }}>
                            {typeof m.value === 'number' ? m.value.toFixed(2) : '--'}{m.suffix}
                          </div>
                        </Card>
                      </Col>
                    ))}
                  </Row>

                  {/* 图表：资金曲线 + K线趋势 */}
                  <Card
                    style={{ background: '#1e293b', border: '1px solid #334155', borderRadius: 12, marginBottom: 16 }}
                    styles={{ body: { padding: '0 16px 16px' } }}
                    headStyle={{ borderBottom: '1px solid #334155' }}
                    title={null}
                  >
                    <Tabs
                      defaultActiveKey="equity"
                      size="small"
                      tabBarStyle={{ marginBottom: 8, color: '#94a3b8' }}
                      items={[
                        {
                          key: 'equity',
                          label: (
                            <span><AreaChartOutlined style={{ marginRight: 4 }} />资金曲线</span>
                          ),
                          children: equityOption
                            ? <ReactECharts option={equityOption} style={{ height: 280 }} />
                            : <div style={{ color: '#475569', textAlign: 'center', padding: 40 }}>暂无数据</div>,
                        },
                        {
                          key: 'kline',
                          label: (
                            <span><LineChartOutlined style={{ marginRight: 4 }} />K线趋势</span>
                          ),
                          children: result.result.kline_data?.length ? (
                            <KlineChart
                              klineData={result.result.kline_data}
                              ma={result.result.kline_ma || { ma5: [], ma20: [], ma60: [] }}
                              signals={result.result.trade_signals || []}
                            />
                          ) : (
                            <div style={{ color: '#475569', textAlign: 'center', padding: 40 }}>暂无K线数据</div>
                          ),
                        },
                      ]}
                    />
                  </Card>

                  {/* 交易记录 */}
                  <Card
                    title={<Text style={{ color: '#e2e8f0' }}>交易记录</Text>}
                    style={{ background: '#1e293b', border: '1px solid #334155', borderRadius: 12 }}
                    headStyle={{ borderBottom: '1px solid #334155' }}
                  >
                    <Table
                      dataSource={result.result.trade_records || []}
                      columns={tradeColumns}
                      rowKey={(_, idx) => String(idx)}
                      size="small"
                      pagination={{ pageSize: 10 }}
                      style={{ background: '#1e293b' }}
                    />
                  </Card>
                </>
              )}
            </>
          )}
        </Col>
      </Row>
    </div>
  )
}
