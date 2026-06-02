import { useState } from 'react'
import { Row, Col, Card, Button, Tag, Typography, Space, Modal, Form, Input, Select, Empty, message, Badge } from 'antd'
import {
  PlusOutlined, PlayCircleOutlined, EditOutlined, DeleteOutlined,
  CodeOutlined, CopyOutlined, CheckCircleOutlined,
} from '@ant-design/icons'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { useNavigate } from 'react-router-dom'
import request from '@/api/request'

const { Title, Text, Paragraph } = Typography

const STRATEGY_TEMPLATES = [
  {
    id: 'ma_cross',
    name: '双均线交叉策略',
    description: '经典技术指标策略，短期均线上穿长期均线买入，下穿卖出',
    tags: ['趋势跟随', '技术指标', '适合新手'],
    color: '#0ea5e9',
  },
  {
    id: 'rsi_reversal',
    name: 'RSI 超买超卖策略',
    description: 'RSI<30 超卖区域买入，RSI>70 超买区域卖出，适合震荡行情',
    tags: ['均值回归', '短线交易'],
    color: '#8b5cf6',
  },
  {
    id: 'macd_cross',
    name: 'MACD 金叉死叉策略',
    description: 'MACD DIF上穿SIGNAL金叉买入，死叉卖出，结合趋势判断',
    tags: ['MACD', '趋势', '动量'],
    color: '#f59e0b',
  },
]

function TemplateCard({ tpl, onUse }: { tpl: typeof STRATEGY_TEMPLATES[0]; onUse: () => void }) {
  return (
    <Card
      hoverable
      style={{
        background: '#1e293b',
        border: '1px solid #334155',
        borderRadius: 12,
        height: '100%',
      }}
      bodyStyle={{ padding: 20 }}
    >
      <div style={{ marginBottom: 12 }}>
        <div style={{ width: 36, height: 36, borderRadius: 8, background: `${tpl.color}20`, display: 'flex', alignItems: 'center', justifyContent: 'center', marginBottom: 10 }}>
          <CodeOutlined style={{ color: tpl.color, fontSize: 18 }} />
        </div>
        <Text style={{ color: '#e2e8f0', fontWeight: 600, fontSize: 15 }}>{tpl.name}</Text>
      </div>
      <Paragraph style={{ color: '#94a3b8', fontSize: 13, marginBottom: 12 }}>
        {tpl.description}
      </Paragraph>
      <div style={{ marginBottom: 16 }}>
        {tpl.tags.map(tag => (
          <Tag key={tag} style={{ fontSize: 11, marginBottom: 4, background: '#0f172a', borderColor: '#334155', color: '#64748b' }}>
            {tag}
          </Tag>
        ))}
      </div>
      <Button
        type="primary"
        block
        icon={<CopyOutlined />}
        onClick={onUse}
        style={{ background: tpl.color, borderColor: tpl.color, fontWeight: 600 }}
      >
        使用此模板
      </Button>
    </Card>
  )
}

interface Strategy {
  strategy_id: string
  name: string
  description?: string
  market: string
  status: string
  created_at?: string
}

function StrategyCard({ strategy, onRun }: { strategy: Strategy; onRun: () => void }) {
  const qc = useQueryClient()

  const deleteMut = useMutation({
    mutationFn: (id: string) => request.delete(`/strategy/${id}`),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['strategies'] })
      message.success('策略已删除')
    },
  })

  return (
    <Card
      style={{ background: '#1e293b', border: '1px solid #334155', borderRadius: 12 }}
      bodyStyle={{ padding: 20 }}
    >
      <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 8 }}>
        <Text style={{ color: '#e2e8f0', fontWeight: 600, fontSize: 15 }}>{strategy.name}</Text>
        <Badge
          status={strategy.status === 'active' ? 'success' : 'default'}
          text={<Text style={{ color: '#64748b', fontSize: 12 }}>{strategy.status === 'active' ? '运行中' : '未激活'}</Text>}
        />
      </div>
      <Text style={{ color: '#64748b', fontSize: 13, display: 'block', marginBottom: 12 }}>
        {strategy.description || '无描述'}
      </Text>
      <Tag color={strategy.market === 'A_SHARE' ? 'blue' : 'purple'} style={{ fontSize: 11 }}>
        {strategy.market === 'A_SHARE' ? 'A股' : '美股'}
      </Tag>
      <div style={{ display: 'flex', gap: 8, marginTop: 14 }}>
        <Button size="small" icon={<PlayCircleOutlined />} type="primary" onClick={onRun}
          style={{ background: '#00d4aa', borderColor: '#00d4aa', color: '#000', flex: 1 }}>
          回测
        </Button>
        <Button size="small" icon={<EditOutlined />} style={{ borderColor: '#334155', color: '#e2e8f0' }}>
          编辑
        </Button>
        <Button size="small" icon={<DeleteOutlined />} danger
          onClick={() => deleteMut.mutate(strategy.strategy_id)}>
        </Button>
      </div>
    </Card>
  )
}

export default function StrategyList() {
  const navigate = useNavigate()
  const qc = useQueryClient()
  const [modalOpen, setModalOpen] = useState(false)
  const [form] = Form.useForm()

  const { data, isLoading } = useQuery({
    queryKey: ['strategies'],
    queryFn: () => request.get('/strategy/'),
  })
  const strategies: Strategy[] = data?.data?.items || []

  const createMut = useMutation({
    mutationFn: (values: any) => request.post('/strategy/', values),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['strategies'] })
      message.success('策略创建成功')
      setModalOpen(false)
      form.resetFields()
    },
    onError: (err: any) => message.error(err?.detail || '创建失败'),
  })

  const handleUseTemplate = async (tplId: string) => {
    try {
      const res: any = await request.post('/strategy/from-template', { template_id: tplId })
      qc.invalidateQueries({ queryKey: ['strategies'] })
      message.success('策略已从模板创建')
    } catch (err: any) {
      message.error(err?.detail || '创建失败')
    }
  }

  return (
    <div style={{ padding: '24px 28px' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: 24 }}>
        <div>
          <Title level={4} style={{ color: '#e2e8f0', margin: 0 }}>
            <CodeOutlined style={{ color: '#00d4aa', marginRight: 8 }} />
            策略管理
          </Title>
          <Text style={{ color: '#64748b', fontSize: 12 }}>创建、管理量化交易策略，并提交回测</Text>
        </div>
        <Button
          type="primary"
          icon={<PlusOutlined />}
          onClick={() => setModalOpen(true)}
          style={{ background: '#00d4aa', borderColor: '#00d4aa', color: '#000', fontWeight: 600 }}
        >
          新建策略
        </Button>
      </div>

      {/* 策略模板 */}
      <div style={{ marginBottom: 32 }}>
        <Text style={{ color: '#94a3b8', fontSize: 14, fontWeight: 600, display: 'block', marginBottom: 14 }}>
          📋 内置策略模板
        </Text>
        <Row gutter={[16, 16]}>
          {STRATEGY_TEMPLATES.map(tpl => (
            <Col key={tpl.id} xs={24} sm={12} md={8}>
              <TemplateCard tpl={tpl} onUse={() => handleUseTemplate(tpl.id)} />
            </Col>
          ))}
        </Row>
      </div>

      {/* 我的策略 */}
      <div>
        <Text style={{ color: '#94a3b8', fontSize: 14, fontWeight: 600, display: 'block', marginBottom: 14 }}>
          🗂️ 我的策略 ({strategies.length})
        </Text>
        {strategies.length === 0 && !isLoading ? (
          <Empty
            description={<Text style={{ color: '#64748b' }}>还没有策略，从模板创建或新建一个吧</Text>}
            style={{ padding: 40 }}
          />
        ) : (
          <Row gutter={[16, 16]}>
            {strategies.map(s => (
              <Col key={s.strategy_id} xs={24} sm={12} md={8}>
                <StrategyCard
                  strategy={s}
                  onRun={() => navigate(`/backtest?strategy_id=${s.strategy_id}`)}
                />
              </Col>
            ))}
          </Row>
        )}
      </div>

      {/* 新建策略弹窗 */}
      <Modal
        title={<Text style={{ color: '#e2e8f0' }}>新建量化策略</Text>}
        open={modalOpen}
        onCancel={() => setModalOpen(false)}
        onOk={() => form.submit()}
        okText="创建"
        okButtonProps={{ style: { background: '#00d4aa', borderColor: '#00d4aa', color: '#000' } }}
        styles={{ content: { background: '#1e293b', padding: 24 }, header: { background: '#1e293b', borderBottom: '1px solid #334155' } }}
      >
        <Form form={form} layout="vertical" onFinish={v => createMut.mutate(v)}>
          <Form.Item name="name" label={<Text style={{ color: '#94a3b8' }}>策略名称</Text>} rules={[{ required: true }]}>
            <Input style={{ background: '#0f172a', borderColor: '#334155' }} placeholder="例：我的双均线策略" />
          </Form.Item>
          <Form.Item name="market" label={<Text style={{ color: '#94a3b8' }}>适用市场</Text>} initialValue="A_SHARE">
            <Select options={[{ value: 'A_SHARE', label: 'A股' }, { value: 'US_STOCK', label: '美股' }]} />
          </Form.Item>
          <Form.Item name="description" label={<Text style={{ color: '#94a3b8' }}>策略描述</Text>}>
            <Input.TextArea style={{ background: '#0f172a', borderColor: '#334155' }} rows={3} />
          </Form.Item>
          <Form.Item name="code" label={<Text style={{ color: '#94a3b8' }}>策略代码（Python / Backtrader）</Text>} initialValue={`class MyStrategy(bt.Strategy):\n    def next(self):\n        if not self.position:\n            self.buy()\n`}>
            <Input.TextArea
              style={{ background: '#0f172a', borderColor: '#334155', fontFamily: 'monospace', fontSize: 13 }}
              rows={8}
            />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  )
}
