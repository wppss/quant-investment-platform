import { useState, useRef, useEffect } from 'react'
import { Input, Button, Card, Tag, Spin, Space, Typography, Divider, Progress } from 'antd'
import { SendOutlined, RobotOutlined, UserOutlined, ThunderboltOutlined } from '@ant-design/icons'
import request from '@/api/request'
import ReactECharts from 'echarts-for-react'

const { Text, Title } = Typography

interface Message {
  role: 'user' | 'assistant'
  content: string
  timestamp: Date
  scoreData?: any
}

const QUICK_PROMPTS = [
  '📊 分析贵州茅台(600519)投资价值',
  '🔍 筛选A股低估消费股 PE<30 ROE>15%',
  '📈 苹果公司AAPL近期值不值得买',
  '🌍 今日美股有什么值得关注的机会',
  '📉 帮我分析当前A股大盘走势',
]

function ScoreRadar({ data }: { data: any }) {
  if (!data?.detail) return null

  const option = {
    backgroundColor: 'transparent',
    radar: {
      indicator: [
        { name: '技术面', max: 100 },
        { name: '基本面', max: 100 },
        { name: '资金面', max: 100 },
        { name: '舆情面', max: 100 },
      ],
      splitArea: { areaStyle: { color: ['rgba(0,212,170,0.05)', 'rgba(0,212,170,0.02)'] } },
      axisLine: { lineStyle: { color: '#334155' } },
      splitLine: { lineStyle: { color: '#334155' } },
    },
    series: [{
      type: 'radar',
      data: [{
        value: [
          data.detail.technical,
          data.detail.fundamental,
          data.detail.capital,
          data.detail.sentiment,
        ],
        name: data.symbol,
        areaStyle: { color: 'rgba(0,212,170,0.2)' },
        lineStyle: { color: '#00d4aa', width: 2 },
        itemStyle: { color: '#00d4aa' },
      }],
    }],
  }

  return (
    <div style={{ background: '#0f172a', borderRadius: 8, padding: '12px', marginTop: 12 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 8 }}>
        <Text style={{ color: '#e2e8f0', fontWeight: 600 }}>{data.symbol} · {data.rating}</Text>
        <Tag color={data.total_score >= 70 ? 'success' : data.total_score >= 50 ? 'processing' : 'error'}>
          综合评分 {data.total_score}/100
        </Tag>
      </div>
      <ReactECharts option={option} style={{ height: 200 }} />
      <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap', marginTop: 8 }}>
        {Object.entries(data.detail).map(([key, val]: [string, any]) => {
          const labels: Record<string, string> = {
            technical: '技术面', fundamental: '基本面', capital: '资金面', sentiment: '舆情面'
          }
          return (
            <div key={key} style={{ flex: '1 1 80px' }}>
              <Text style={{ color: '#64748b', fontSize: 11 }}>{labels[key]}</Text>
              <Progress
                percent={val}
                size="small"
                strokeColor={val >= 70 ? '#22c55e' : val >= 50 ? '#f59e0b' : '#ef4444'}
                showInfo={false}
                trailColor="#1e293b"
              />
              <Text style={{ color: '#e2e8f0', fontSize: 12 }}>{val}/100</Text>
            </div>
          )
        })}
      </div>
    </div>
  )
}

function MessageBubble({ msg }: { msg: Message }) {
  const isUser = msg.role === 'user'
  return (
    <div style={{
      display: 'flex',
      justifyContent: isUser ? 'flex-end' : 'flex-start',
      marginBottom: 16,
      gap: 10,
      alignItems: 'flex-start',
    }}>
      {!isUser && (
        <div style={{
          width: 32, height: 32, borderRadius: '50%',
          background: 'linear-gradient(135deg, #00d4aa, #0ea5e9)',
          display: 'flex', alignItems: 'center', justifyContent: 'center',
          flexShrink: 0,
        }}>
          <RobotOutlined style={{ color: '#fff', fontSize: 16 }} />
        </div>
      )}

      <div style={{ maxWidth: '78%' }}>
        <div style={{
          background: isUser ? 'linear-gradient(135deg, #0ea5e9, #6366f1)' : '#1e293b',
          border: isUser ? 'none' : '1px solid #334155',
          borderRadius: isUser ? '18px 18px 4px 18px' : '18px 18px 18px 4px',
          padding: '12px 16px',
          color: '#e2e8f0',
          fontSize: 14,
          lineHeight: '1.7',
          whiteSpace: 'pre-wrap',
        }}>
          {msg.content}
        </div>
        {msg.scoreData && <ScoreRadar data={msg.scoreData} />}
        <Text style={{ color: '#334155', fontSize: 11, marginTop: 4, display: 'block' }}>
          {msg.timestamp.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })}
        </Text>
      </div>

      {isUser && (
        <div style={{
          width: 32, height: 32, borderRadius: '50%',
          background: '#334155',
          display: 'flex', alignItems: 'center', justifyContent: 'center',
          flexShrink: 0,
        }}>
          <UserOutlined style={{ color: '#94a3b8', fontSize: 14 }} />
        </div>
      )}
    </div>
  )
}

export default function AIAnalyst() {
  const [messages, setMessages] = useState<Message[]>([
    {
      role: 'assistant',
      content: '你好！我是 QuantVision AI 投资分析师 🤖\n\n我可以帮你：\n📊 **个股分析** - 技术面+基本面+资金面综合评分\n🔍 **智能选股** - 按条件筛选，AI评分排序\n📈 **市场解读** - 大盘走势、板块轮动\n💡 **策略建议** - 根据市场情况推荐合适策略\n\n请选择快捷问题或直接输入你的问题！',
      timestamp: new Date(),
    },
  ])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const messagesEndRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  const sendMessage = async (text: string) => {
    if (!text.trim() || loading) return

    const userMsg: Message = { role: 'user', content: text, timestamp: new Date() }
    setMessages(prev => [...prev, userMsg])
    setInput('')
    setLoading(true)

    try {
      const res: any = await request.post('/ai/analyze', { query: text, context_symbols: [] })
      const data = res.data || res

      const assistantMsg: Message = {
        role: 'assistant',
        content: data.result || data || '分析完成',
        timestamp: new Date(),
        scoreData: data.score_data,
      }
      setMessages(prev => [...prev, assistantMsg])
    } catch (err: any) {
      setMessages(prev => [...prev, {
        role: 'assistant',
        content: `❌ 分析失败: ${err?.detail || err?.message || '请检查 API 配置'}\n\n提示：需要配置 OPENAI_API_KEY 才能使用 AI 分析功能`,
        timestamp: new Date(),
      }])
    } finally {
      setLoading(false)
    }
  }

  return (
    <div style={{ padding: '24px 28px', height: 'calc(100vh - 56px)', display: 'flex', flexDirection: 'column' }}>
      <div style={{ marginBottom: 16, flexShrink: 0 }}>
        <Title level={4} style={{ color: '#e2e8f0', margin: 0 }}>
          <RobotOutlined style={{ color: '#00d4aa', marginRight: 8 }} />
          AI 投资分析助手
        </Title>
        <Text style={{ color: '#64748b', fontSize: 12 }}>
          基于 GPT-4o · 多维度综合评分 · A股+美股全覆盖
        </Text>
      </div>

      {/* 快捷问题 */}
      <div style={{ marginBottom: 16, flexShrink: 0 }}>
        <Space wrap>
          {QUICK_PROMPTS.map(prompt => (
            <Tag
              key={prompt}
              style={{
                cursor: 'pointer',
                background: '#1e293b',
                borderColor: '#334155',
                color: '#94a3b8',
                padding: '4px 12px',
                borderRadius: 16,
                fontSize: 13,
                transition: 'all 0.2s',
              }}
              onClick={() => sendMessage(prompt.replace(/^[^\s]+ /, ''))}
            >
              {prompt}
            </Tag>
          ))}
        </Space>
      </div>

      {/* 消息区 */}
      <div style={{
        flex: 1,
        overflow: 'auto',
        padding: '16px 0',
        borderTop: '1px solid #1e293b',
        borderBottom: '1px solid #1e293b',
      }}>
        {messages.map((msg, idx) => (
          <MessageBubble key={idx} msg={msg} />
        ))}
        {loading && (
          <div style={{ display: 'flex', gap: 10, marginBottom: 16 }}>
            <div style={{
              width: 32, height: 32, borderRadius: '50%',
              background: 'linear-gradient(135deg, #00d4aa, #0ea5e9)',
              display: 'flex', alignItems: 'center', justifyContent: 'center',
            }}>
              <RobotOutlined style={{ color: '#fff', fontSize: 16 }} />
            </div>
            <div style={{
              background: '#1e293b',
              border: '1px solid #334155',
              borderRadius: '18px 18px 18px 4px',
              padding: '12px 20px',
            }}>
              <Spin size="small" />
              <Text style={{ color: '#64748b', marginLeft: 10, fontSize: 13 }}>AI 正在分析中...</Text>
            </div>
          </div>
        )}
        <div ref={messagesEndRef} />
      </div>

      {/* 输入框 */}
      <div style={{ paddingTop: 16, flexShrink: 0 }}>
        <div style={{ display: 'flex', gap: 12 }}>
          <Input
            value={input}
            onChange={e => setInput(e.target.value)}
            onPressEnter={() => sendMessage(input)}
            placeholder="输入问题，例如：分析贵州茅台最新投资价值，帮我选A股消费板块低估股..."
            style={{ flex: 1, background: '#1e293b', borderColor: '#334155', height: 46 }}
            disabled={loading}
          />
          <Button
            type="primary"
            icon={<SendOutlined />}
            onClick={() => sendMessage(input)}
            loading={loading}
            style={{ background: '#00d4aa', borderColor: '#00d4aa', height: 46, minWidth: 80 }}
          >
            发送
          </Button>
        </div>
        <Text style={{ color: '#475569', fontSize: 11, marginTop: 6, display: 'block' }}>
          ⚠️ AI 分析仅供参考，不构成投资建议。投资有风险，请谨慎决策。
        </Text>
      </div>
    </div>
  )
}
