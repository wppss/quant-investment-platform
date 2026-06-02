import { useState } from 'react'
import {
  Row, Col, Card, Form, Input, Select, InputNumber, Button, Typography, Tag,
  Table, Tabs, Space, Modal, message, Badge, Statistic, Alert
} from 'antd'
import {
  LineChartOutlined, PlusOutlined, CloseCircleOutlined,
  BankOutlined, AlertOutlined, WalletOutlined,
} from '@ant-design/icons'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import request from '@/api/request'

const { Title, Text } = Typography

interface Order {
  order_id: string
  symbol: string
  side: string
  order_type: string
  quantity: number
  price?: number
  status: string
  filled_quantity?: number
  created_at?: string
}

interface Position {
  symbol: string
  quantity: number
  avg_cost: number
  current_price: number
  market_value: number
  unrealized_pnl: number
  pnl_percentage: number
}

interface Account {
  total_value: number
  cash: number
  market_value: number
  unrealized_pnl: number
  mode: string
}

function PnlText({ value }: { value?: number }) {
  if (!value && value !== 0) return <Text style={{ color: '#64748b' }}>--</Text>
  const color = value >= 0 ? '#ef4444' : '#22c55e'
  return <Text style={{ color, fontWeight: 600 }}>{value >= 0 ? '+' : ''}{value?.toFixed(2)}</Text>
}

export default function Trading() {
  const qc = useQueryClient()
  const [form] = Form.useForm()
  const [mode, setMode] = useState<'paper' | 'live'>('paper')
  const [orderModalOpen, setOrderModalOpen] = useState(false)

  // 账户信息
  const { data: accountRes, isLoading: accountLoading } = useQuery<any>({
    queryKey: ['account', mode],
    queryFn: () => request.get(`/trading/account?mode=${mode}`),
    refetchInterval: 30000,
  })
  const account: Account = accountRes?.data || {}

  // 持仓
  const { data: positionsRes, isLoading: positionsLoading } = useQuery<any>({
    queryKey: ['positions', mode],
    queryFn: () => request.get(`/trading/positions?mode=${mode}`),
    refetchInterval: 30000,
  })
  const positions: Position[] = positionsRes?.data || []

  // 订单
  const { data: ordersRes } = useQuery<any>({
    queryKey: ['orders', mode],
    queryFn: () => request.get(`/trading/orders?mode=${mode}&page_size=50`),
    refetchInterval: 10000,
  })
  const orders: Order[] = ordersRes?.data?.items || []

  // 下单
  const submitOrderMut = useMutation({
    mutationFn: (values: any) => request.post('/trading/order', { ...values, mode }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['orders', mode] })
      qc.invalidateQueries({ queryKey: ['positions', mode] })
      qc.invalidateQueries({ queryKey: ['account', mode] })
      message.success('订单已提交')
      setOrderModalOpen(false)
      form.resetFields()
    },
    onError: (err: any) => message.error(err?.detail || '下单失败'),
  })

  // 撤单
  const cancelMut = useMutation({
    mutationFn: (orderId: string) => request.delete(`/trading/order/${orderId}`),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['orders', mode] })
      message.success('撤单成功')
    },
  })

  const positionColumns = [
    {
      title: '代码',
      dataIndex: 'symbol',
      render: (v: string) => <Text style={{ color: '#e2e8f0', fontWeight: 600 }}>{v}</Text>,
    },
    { title: '持仓量', dataIndex: 'quantity', render: (v: number) => <Text style={{ color: '#e2e8f0' }}>{v}</Text> },
    {
      title: '成本价',
      dataIndex: 'avg_cost',
      render: (v: number) => <Text style={{ color: '#94a3b8' }}>{v?.toFixed(3)}</Text>,
    },
    {
      title: '现价',
      dataIndex: 'current_price',
      render: (v: number) => <Text style={{ color: '#e2e8f0' }}>{v?.toFixed(3)}</Text>,
    },
    {
      title: '市值',
      dataIndex: 'market_value',
      render: (v: number) => <Text style={{ color: '#e2e8f0' }}>¥{v?.toFixed(2)}</Text>,
    },
    {
      title: '浮动盈亏',
      key: 'pnl',
      render: (_: any, r: Position) => (
        <div>
          <PnlText value={r.unrealized_pnl} />
          <br />
          <Text style={{ color: r.pnl_percentage >= 0 ? '#ef4444' : '#22c55e', fontSize: 11 }}>
            {r.pnl_percentage >= 0 ? '+' : ''}{r.pnl_percentage?.toFixed(2)}%
          </Text>
        </div>
      ),
    },
    {
      title: '操作',
      key: 'action',
      render: (_: any, r: Position) => (
        <Button
          size="small"
          danger
          onClick={() => {
            form.setFieldsValue({ symbol: r.symbol, side: 'sell', quantity: r.quantity })
            setOrderModalOpen(true)
          }}
        >
          平仓
        </Button>
      ),
    },
  ]

  const orderColumns = [
    {
      title: '代码',
      dataIndex: 'symbol',
      render: (v: string) => <Text style={{ color: '#e2e8f0' }}>{v}</Text>,
    },
    {
      title: '方向',
      dataIndex: 'side',
      render: (v: string) => <Tag color={v === 'buy' ? 'success' : 'error'}>{v === 'buy' ? '买入' : '卖出'}</Tag>,
    },
    { title: '数量', dataIndex: 'quantity', render: (v: number) => <Text style={{ color: '#e2e8f0' }}>{v}</Text> },
    {
      title: '价格',
      dataIndex: 'price',
      render: (v?: number) => <Text style={{ color: '#94a3b8' }}>{v ? v.toFixed(3) : '市价'}</Text>,
    },
    {
      title: '状态',
      dataIndex: 'status',
      render: (v: string) => {
        const map: Record<string, string> = {
          pending: 'processing', filled: 'success', partial: 'warning', cancelled: 'default', rejected: 'error',
        }
        const labels: Record<string, string> = {
          pending: '待成交', filled: '已成交', partial: '部分成交', cancelled: '已撤单', rejected: '已拒绝',
        }
        return <Badge status={map[v] as any} text={<Text style={{ color: '#94a3b8', fontSize: 12 }}>{labels[v] || v}</Text>} />
      },
    },
    {
      title: '操作',
      key: 'action',
      render: (_: any, r: Order) => (
        r.status === 'pending' ? (
          <Button
            size="small"
            type="text"
            icon={<CloseCircleOutlined />}
            onClick={() => cancelMut.mutate(r.order_id)}
            style={{ color: '#ef4444' }}
          >
            撤单
          </Button>
        ) : null
      ),
    },
  ]

  return (
    <div style={{ padding: '24px 28px' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: 24 }}>
        <div>
          <Title level={4} style={{ color: '#e2e8f0', margin: 0 }}>
            <LineChartOutlined style={{ color: '#00d4aa', marginRight: 8 }} />
            交易中心
          </Title>
          <Text style={{ color: '#64748b', fontSize: 12 }}>模拟交易 & 实盘交易（Alpaca）</Text>
        </div>
        <Space>
          <Select
            value={mode}
            onChange={setMode}
            options={[
              { value: 'paper', label: '📋 模拟交易' },
              { value: 'live', label: '⚡ 实盘交易' },
            ]}
            style={{ width: 140 }}
          />
          <Button
            type="primary"
            icon={<PlusOutlined />}
            onClick={() => setOrderModalOpen(true)}
            style={{ background: '#00d4aa', borderColor: '#00d4aa', color: '#000', fontWeight: 600 }}
          >
            新建订单
          </Button>
        </Space>
      </div>

      {/* 实盘模式提示 */}
      {mode === 'live' && (
        <Alert
          message="实盘交易模式"
          description="当前为实盘交易，操作将通过 Alpaca API 提交至真实市场。请确认已配置 ALPACA_API_KEY。"
          type="warning"
          showIcon
          icon={<AlertOutlined />}
          style={{ marginBottom: 20, background: '#1e293b', borderColor: '#f59e0b' }}
        />
      )}

      {/* 账户概览 */}
      <Row gutter={[16, 16]} style={{ marginBottom: 20 }}>
        {[
          { label: '总资产', value: account.total_value, prefix: '¥', icon: <WalletOutlined />, color: '#00d4aa' },
          { label: '可用资金', value: account.cash, prefix: '¥', icon: <BankOutlined />, color: '#0ea5e9' },
          { label: '持仓市值', value: account.market_value, prefix: '¥', icon: <LineChartOutlined />, color: '#8b5cf6' },
          { label: '浮动盈亏', value: account.unrealized_pnl, prefix: '¥', icon: null, color: account.unrealized_pnl >= 0 ? '#ef4444' : '#22c55e' },
        ].map(m => (
          <Col key={m.label} xs={12} sm={6}>
            <Card style={{ background: '#1e293b', border: '1px solid #334155', borderRadius: 12 }} bodyStyle={{ padding: '16px 20px' }}>
              <div style={{ color: '#64748b', fontSize: 12, marginBottom: 6 }}>{m.label}</div>
              <div style={{ color: m.color, fontSize: 22, fontWeight: 700, fontVariantNumeric: 'tabular-nums' }}>
                {m.prefix}{(m.value || 0).toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
              </div>
            </Card>
          </Col>
        ))}
      </Row>

      {/* 持仓 & 订单 */}
      <Tabs
        defaultActiveKey="positions"
        items={[
          {
            key: 'positions',
            label: `持仓 (${positions.length})`,
            children: (
              <Table
                dataSource={positions}
                columns={positionColumns}
                rowKey="symbol"
                loading={positionsLoading}
                pagination={{ pageSize: 10 }}
                size="small"
                style={{ background: '#1e293b', borderRadius: 8 }}
              />
            ),
          },
          {
            key: 'orders',
            label: `订单记录 (${orders.length})`,
            children: (
              <Table
                dataSource={orders}
                columns={orderColumns}
                rowKey="order_id"
                pagination={{ pageSize: 15 }}
                size="small"
                style={{ background: '#1e293b', borderRadius: 8 }}
              />
            ),
          },
        ]}
      />

      {/* 下单弹窗 */}
      <Modal
        title={<Text style={{ color: '#e2e8f0' }}>新建订单</Text>}
        open={orderModalOpen}
        onCancel={() => { setOrderModalOpen(false); form.resetFields() }}
        onOk={() => form.submit()}
        okText="提交订单"
        okButtonProps={{ style: { background: '#00d4aa', borderColor: '#00d4aa', color: '#000', fontWeight: 600 } }}
        styles={{ content: { background: '#1e293b' }, header: { background: '#1e293b', borderBottom: '1px solid #334155' } }}
      >
        <Form form={form} layout="vertical" onFinish={v => submitOrderMut.mutate(v)}
          initialValues={{ side: 'buy', order_type: 'market', quantity: 100 }}>
          <Row gutter={12}>
            <Col span={14}>
              <Form.Item name="symbol" label={<Text style={{ color: '#94a3b8' }}>标的代码</Text>} rules={[{ required: true }]}>
                <Input placeholder="AAPL / 600519.SH" style={{ background: '#0f172a', borderColor: '#334155' }} />
              </Form.Item>
            </Col>
            <Col span={10}>
              <Form.Item name="side" label={<Text style={{ color: '#94a3b8' }}>方向</Text>}>
                <Select options={[{ value: 'buy', label: '🟢 买入' }, { value: 'sell', label: '🔴 卖出' }]} />
              </Form.Item>
            </Col>
          </Row>
          <Row gutter={12}>
            <Col span={12}>
              <Form.Item name="order_type" label={<Text style={{ color: '#94a3b8' }}>订单类型</Text>}>
                <Select options={[
                  { value: 'market', label: '市价单' },
                  { value: 'limit', label: '限价单' },
                ]} />
              </Form.Item>
            </Col>
            <Col span={12}>
              <Form.Item name="quantity" label={<Text style={{ color: '#94a3b8' }}>数量（股）</Text>} rules={[{ required: true }]}>
                <InputNumber min={1} style={{ width: '100%', background: '#0f172a' }} />
              </Form.Item>
            </Col>
          </Row>
          <Form.Item
            noStyle
            shouldUpdate={(prev, curr) => prev.order_type !== curr.order_type}
          >
            {({ getFieldValue }) => getFieldValue('order_type') === 'limit' ? (
              <Form.Item name="price" label={<Text style={{ color: '#94a3b8' }}>限价</Text>} rules={[{ required: true }]}>
                <InputNumber min={0.01} style={{ width: '100%', background: '#0f172a' }} step={0.01} />
              </Form.Item>
            ) : null}
          </Form.Item>
          {mode === 'paper' && (
            <div style={{ padding: '8px 12px', background: '#0f172a', borderRadius: 6, marginTop: 4 }}>
              <Text style={{ color: '#64748b', fontSize: 12 }}>📋 当前为模拟交易，不涉及真实资金</Text>
            </div>
          )}
        </Form>
      </Modal>
    </div>
  )
}
