import { useState, useEffect, useRef, useCallback } from 'react'
import { useSearchParams } from 'react-router-dom'

import {
  Row, Col, Card, Button, Typography, Tag, Input, AutoComplete,
  Steps, Progress, Collapse, Space, message, Alert, Badge, Tooltip,
  Empty, Divider,
} from 'antd'
import {
  RobotOutlined, SearchOutlined, ThunderboltOutlined,
  FileTextOutlined, BarChartOutlined, FundOutlined, DollarOutlined,
  TeamOutlined,
  CheckCircleOutlined, LoadingOutlined, ClockCircleOutlined,
  ReloadOutlined, WarningOutlined, ArrowUpOutlined, ArrowDownOutlined,
  InfoCircleOutlined, HistoryOutlined, DeleteOutlined, EyeOutlined,
  PlusOutlined,
} from '@ant-design/icons'
import request from '@/api/request'

const { Title, Text, Paragraph } = Typography

// ── 类型定义 ─────────────────────────────────────────────────────
interface TaskRecord {
  task_id: string
  symbol: string
  name: string
  status: 'pending' | 'completed' | 'error'
  created_at: string
  result?: any
  error?: string
  rating?: string
  overall_score?: number
}

const STORAGE_KEY = 'quant_invest_tasks_v2'

// ── 任务持久化工具 ────────────────────────────────────────────────
function loadTasks(): TaskRecord[] {
  try {
    return JSON.parse(localStorage.getItem(STORAGE_KEY) ?? '[]')
  } catch {
    return []
  }
}
function saveTasks(tasks: TaskRecord[]) {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(tasks.slice(0, 30))) // 最多保留30条
}

// ── 常用股票快选（含名称→代码映射，支持中文搜索）─────────────────
const QUICK_SYMBOLS = [
  { symbol: '600519.SH', name: '贵州茅台', tag: '消费' },
  { symbol: '000858.SZ', name: '五粮液', tag: '消费' },
  { symbol: '601318.SH', name: '中国平安', tag: '金融' },
  { symbol: '600036.SH', name: '招商银行', tag: '银行' },
  { symbol: '603629.SH', name: '利通电子', tag: '科技' },
  { symbol: '600584.SH', name: '长电科技', tag: '半导体' },
  { symbol: '688981.SH', name: '中芯国际', tag: '半导体' },
  { symbol: 'AAPL', name: 'Apple', tag: '美股' },
  { symbol: 'NVDA', name: 'NVIDIA', tag: '美股' },
]

// 扩展的名称→代码字典（用于搜索时提示正确代码）
const NAME_TO_SYMBOL: Record<string, { symbol: string; name: string; tag: string }> = {
  '立讯精密': { symbol: '002624.SZ', name: '立讯精密', tag: '电子' },
  '宁德时代': { symbol: '300750.SZ', name: '宁德时代', tag: '新能源' },
  '比亚迪': { symbol: '002594.SZ', name: '比亚迪', tag: '新能源' },
  '隆基绿能': { symbol: '601012.SH', name: '隆基绿能', tag: '光伏' },
  '三一重工': { symbol: '600031.SH', name: '三一重工', tag: '机械' },
  '迈瑞医疗': { symbol: '300760.SZ', name: '迈瑞医疗', tag: '医疗' },
  '东方财富': { symbol: '300059.SZ', name: '东方财富', tag: '金融' },
  '恒瑞医药': { symbol: '600276.SH', name: '恒瑞医药', tag: '医药' },
  '万科A': { symbol: '000002.SZ', name: '万科A', tag: '地产' },
  '腾讯控股': { symbol: '00700.HK', name: '腾讯控股', tag: '港股' },
  '阿里巴巴': { symbol: 'BABA', name: '阿里巴巴', tag: '美股' },
  '中联重科': { symbol: '000157.SZ', name: '中联重科', tag: '机械' },
  '汇川技术': { symbol: '300124.SZ', name: '汇川技术', tag: '工控' },
  '兆易创新': { symbol: '603986.SH', name: '兆易创新', tag: '半导体' },
  '韦尔股份': { symbol: '603501.SH', name: '韦尔股份', tag: '半导体' },
  '海康威视': { symbol: '002415.SZ', name: '海康威视', tag: '安防' },
  '大华股份': { symbol: '002236.SZ', name: '大华股份', tag: '安防' },
  '美的集团': { symbol: '000333.SZ', name: '美的集团', tag: '家电' },
  '格力电器': { symbol: '000651.SZ', name: '格力电器', tag: '家电' },
  '工商银行': { symbol: '601398.SH', name: '工商银行', tag: '银行' },
  '中国建筑': { symbol: '601668.SH', name: '中国建筑', tag: '建筑' },
  '中信证券': { symbol: '600030.SH', name: '中信证券', tag: '券商' },
  '药明康德': { symbol: '603259.SH', name: '药明康德', tag: 'CRO' },
  '紫光国微': { symbol: '002049.SZ', name: '紫光国微', tag: '芯片' },
  '卓胜微': { symbol: '300782.SZ', name: '卓胜微', tag: '射频' },
  '通威股份': { symbol: '600438.SH', name: '通威股份', tag: '光伏' },
  '阳光电源': { symbol: '300274.SZ', name: '阳光电源', tag: '逆变器' },
  '中航沈飞': { symbol: '600760.SH', name: '中航沈飞', tag: '军工' },
}

// ── 六维分析配置（v2.0 新增产业链分析）──────────────────────────
const ANALYSIS_DIMS = [
  { key: 'research_analysis',     icon: <FileTextOutlined />, label: '研报分析', color: '#0ea5e9', scoreKey: 'research'     },
  { key: 'industry_analysis',     icon: <BarChartOutlined />, label: '行业分析', color: '#8b5cf6', scoreKey: 'industry'     },
  { key: 'competitor_analysis',   icon: <TeamOutlined />,     label: '竞对分析', color: '#f97316', scoreKey: 'competitor'   },
  { key: 'financial_analysis',    icon: <FundOutlined />,     label: '财报分析', color: '#f59e0b', scoreKey: 'financial'    },
  { key: 'valuation_analysis',    icon: <DollarOutlined />,   label: '估值分析', color: '#22c55e', scoreKey: 'valuation'    },
  { key: 'supply_chain_analysis', icon: <BarChartOutlined />, label: '产业链分析', color: '#ec4899', scoreKey: 'supply_chain' },
]

const RATING_COLOR: Record<string, string> = {
  '强烈推荐': '#22c55e', '推荐': '#00d4aa', '中性': '#f59e0b', '谨慎': '#f97316', '不推荐': '#ef4444',
}

const STEPS = [
  '采集实时行情数据',
  '获取 K 线 / 技术指标',
  '获取财报 / 行业信息',
  '获取近期公告 / 新闻',
  'CodeFlicker Agent 五维分析中...',
  '生成投资报告',
]

// ── 分析报告组件 ─────────────────────────────────────────────────
function AnalysisReport({ result }: { result: any }) {
  const r = result?.report
  const strategy = r?.investment_strategy
  const scores = r?.scores
  if (!r) return null

  const rating = strategy?.rating ?? '中性'
  const ratingColor = RATING_COLOR[rating] ?? '#f59e0b'
  const scoreKeys: Record<string, string> = {
    research: '研报', industry: '行业', competitor: '竞对',
    financial: '财报', valuation: '估值', supply_chain: '产业链',
  }

  return (
    <div>
      {/* 综合评分 + 评级 */}
      <div style={{
        background: 'linear-gradient(135deg, #0f172a, #1e293b)',
        borderRadius: 12, padding: '18px 22px', marginBottom: 18,
        border: `1px solid ${ratingColor}40`,
      }}>
        <Row gutter={20} align="middle">
          <Col flex="auto">
            <div style={{ display: 'flex', alignItems: 'flex-start', gap: 18, flexWrap: 'wrap' }}>
              <div>
                <Text style={{ color: '#64748b', fontSize: 12 }}>综合评分</Text>
                <div style={{ fontSize: 48, fontWeight: 800, color: '#00d4aa', lineHeight: 1 }}>
                  {scores?.overall ?? '--'}
                  <span style={{ fontSize: 15, color: '#64748b' }}>/100</span>
                </div>
              </div>
              {scores && (
                <div style={{ flex: 1, minWidth: 200, paddingTop: 4 }}>
                  {Object.entries(scoreKeys).map(([k, label]) => (
                    <div key={k} style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 6 }}>
                      <Text style={{ color: '#64748b', fontSize: 11, width: 30 }}>{label}</Text>
                      <Progress
                        percent={scores[k] ?? 0} size="small" showInfo={false}
                        strokeColor={(scores[k] ?? 0) >= 70 ? '#22c55e' : (scores[k] ?? 0) >= 50 ? '#f59e0b' : '#ef4444'}
                        trailColor="#1e293b" style={{ flex: 1 }}
                      />
                      <Text style={{ color: '#e2e8f0', fontSize: 12, width: 26 }}>{scores[k] ?? '--'}</Text>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </Col>
          <Col>
            <div style={{ textAlign: 'center' }}>
              <div style={{
                fontSize: 24, fontWeight: 800, color: ratingColor,
                padding: '10px 20px', border: `2px solid ${ratingColor}`,
                borderRadius: 10, background: `${ratingColor}12`,
              }}>{rating}</div>
              {strategy?.holding_period && (
                <Tag style={{ marginTop: 7, background: '#1e293b', borderColor: '#334155', color: '#94a3b8', fontSize: 11 }}>
                  {strategy.holding_period}
                </Tag>
              )}
            </div>
          </Col>
        </Row>
        {r.summary && (
          <div style={{ marginTop: 14, padding: '9px 13px', background: '#0f172a', borderRadius: 8 }}>
            <Text style={{ color: '#00d4aa', fontSize: 13 }}>💡 {r.summary}</Text>
          </div>
        )}
      </div>

      {/* 目标价 / 止损 / 止盈 */}
      {strategy && (
        <Row gutter={10} style={{ marginBottom: 18 }}>
          {[
            { label: '目标价区间', value: (strategy.target_price_low && strategy.target_price_high) ? `¥${strategy.target_price_low} – ¥${strategy.target_price_high}` : '--', color: '#00d4aa', icon: <ArrowUpOutlined /> },
            { label: '建议止损', value: strategy.stop_loss ? `¥${strategy.stop_loss}` : '--', color: '#ef4444', icon: <ArrowDownOutlined /> },
            { label: '建议止盈', value: strategy.take_profit ? `¥${strategy.take_profit}` : '--', color: '#22c55e', icon: <ArrowUpOutlined /> },
          ].map(({ label, value, color, icon }) => (
            <Col key={label} span={8}>
              <div style={{ background: '#1e293b', border: `1px solid ${color}30`, borderRadius: 10, padding: '10px 12px', textAlign: 'center' }}>
                <Text style={{ color: '#64748b', fontSize: 11, display: 'block' }}>{label}</Text>
                <div style={{ color, fontSize: 15, fontWeight: 700, marginTop: 3 }}>{icon} {value}</div>
              </div>
            </Col>
          ))}
        </Row>
      )}

      {/* 五维分析 Collapse */}
      <Collapse
        defaultActiveKey={ANALYSIS_DIMS.map(d => d.key)}
        ghost style={{ background: 'transparent' }}
        items={ANALYSIS_DIMS.map(dim => ({
          key: dim.key,
          label: (
            <Space>
              <span style={{ color: dim.color }}>{dim.icon}</span>
              <Text style={{ color: '#e2e8f0', fontWeight: 600 }}>{dim.label}</Text>
              {scores?.[dim.scoreKey] !== undefined && (
                <Tag style={{ fontSize: 11, background: `${dim.color}15`, borderColor: dim.color, color: dim.color }}>
                  {scores[dim.scoreKey]} 分
                </Tag>
              )}
            </Space>
          ),
          children: (
            <div style={{ background: '#1e293b', border: '1px solid #334155', borderRadius: 10, padding: '14px 18px' }}>
              <Paragraph style={{ color: '#94a3b8', margin: 0, lineHeight: 1.9, whiteSpace: 'pre-wrap', fontSize: 13 }}>
                {r[dim.key] ?? '暂无数据'}
              </Paragraph>
            </div>
          ),
          style: { marginBottom: 8, background: 'transparent', border: 'none' },
        }))}
      />

      {/* 建仓策略 + 风险 */}
      {strategy && (
        <Row gutter={10} style={{ marginTop: 8 }}>
          {strategy.entry_strategy && (
            <Col xs={24} md={12}>
              <div style={{ background: '#1e293b', borderRadius: 10, padding: '13px 15px', border: '1px solid #334155', height: '100%' }}>
                <Text style={{ color: '#00d4aa', fontWeight: 600, display: 'block', marginBottom: 7 }}>📋 建仓策略</Text>
                <Paragraph style={{ color: '#94a3b8', margin: 0, fontSize: 13, lineHeight: 1.75 }}>{strategy.entry_strategy}</Paragraph>
                {strategy.core_logic && (
                  <div style={{ marginTop: 9, padding: '7px 10px', background: '#0f172a', borderRadius: 6 }}>
                    <Text style={{ color: '#64748b', fontSize: 11, display: 'block' }}>核心逻辑</Text>
                    <Text style={{ color: '#e2e8f0', fontSize: 13 }}>{strategy.core_logic}</Text>
                  </div>
                )}
              </div>
            </Col>
          )}
          {strategy.key_risks?.length > 0 && (
            <Col xs={24} md={12}>
              <div style={{ background: '#1e293b', borderRadius: 10, padding: '13px 15px', border: '1px solid #ef444440', height: '100%' }}>
                <Text style={{ color: '#ef4444', fontWeight: 600, display: 'block', marginBottom: 7 }}>
                  <WarningOutlined /> 主要风险
                </Text>
                {strategy.key_risks.map((risk: string, i: number) => (
                  <div key={i} style={{ display: 'flex', gap: 7, marginBottom: 7 }}>
                    <Text style={{ color: '#ef4444', flexShrink: 0 }}>{i + 1}.</Text>
                    <Text style={{ color: '#94a3b8', fontSize: 13 }}>{risk}</Text>
                  </div>
                ))}
              </div>
            </Col>
          )}
        </Row>
      )}

      <div style={{ marginTop: 18, padding: '9px 13px', background: '#0f172a', borderRadius: 8, border: '1px solid #1e293b' }}>
        <Text style={{ color: '#475569', fontSize: 11 }}>
          ⚠️ 以上分析由 CodeFlicker AI Agent 基于 AKShare 真实市场数据生成，仅供参考，不构成投资建议。
        </Text>
      </div>
    </div>
  )
}

// ── 任务列表项 ────────────────────────────────────────────────────
function TaskListItem({
  task, active, onSelect, onDelete,
}: {
  task: TaskRecord
  active: boolean
  onSelect: () => void
  onDelete: () => void
}) {
  const ratingColor = RATING_COLOR[task.rating ?? ''] ?? '#64748b'
  const statusIcon = task.status === 'completed'
    ? <CheckCircleOutlined style={{ color: '#22c55e', fontSize: 12 }} />
    : task.status === 'error'
    ? <WarningOutlined style={{ color: '#ef4444', fontSize: 12 }} />
    : <LoadingOutlined style={{ color: '#0ea5e9', fontSize: 12 }} />

  return (
    <div
      onClick={onSelect}
      style={{
        display: 'flex', alignItems: 'center', gap: 10,
        padding: '9px 12px', borderRadius: 8, cursor: 'pointer',
        background: active ? '#00d4aa12' : 'transparent',
        border: active ? '1px solid #00d4aa30' : '1px solid transparent',
        marginBottom: 4, transition: 'all 0.15s',
      }}
      onMouseEnter={e => { if (!active) (e.currentTarget as HTMLElement).style.background = '#1e293b' }}
      onMouseLeave={e => { if (!active) (e.currentTarget as HTMLElement).style.background = 'transparent' }}
    >
      <div style={{ flexShrink: 0 }}>{statusIcon}</div>
      <div style={{ flex: 1, minWidth: 0 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
          <Text style={{ color: active ? '#00d4aa' : '#e2e8f0', fontSize: 13, fontWeight: 600 }} ellipsis>
            {task.name || task.symbol}
          </Text>
          {task.rating && (
            <span style={{ fontSize: 10, color: ratingColor, border: `1px solid ${ratingColor}50`, padding: '1px 5px', borderRadius: 4, flexShrink: 0 }}>
              {task.rating}
            </span>
          )}
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 6, marginTop: 2 }}>
          <Text style={{ color: '#475569', fontSize: 11 }}>{task.symbol}</Text>
          {task.overall_score !== undefined && (
            <Text style={{ color: '#64748b', fontSize: 11 }}>· {task.overall_score}分</Text>
          )}
          <Text style={{ color: '#334155', fontSize: 10, marginLeft: 'auto' }}>
            {new Date(task.created_at).toLocaleString('zh-CN', { month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit' })}
          </Text>
        </div>
      </div>
      <Tooltip title="删除">
        <Button
          type="text" size="small"
          icon={<DeleteOutlined style={{ fontSize: 11, color: '#475569' }} />}
          onClick={e => { e.stopPropagation(); onDelete() }}
          style={{ flexShrink: 0, padding: '0 4px', opacity: 0.6 }}
        />
      </Tooltip>
    </div>
  )
}

// ── 主页面 ───────────────────────────────────────────────────────
export default function InvestmentAnalyst() {
  // 任务列表（持久化）
  const [tasks, setTasks] = useState<TaskRecord[]>(loadTasks)
  const [activeTaskId, setActiveTaskId] = useState<string | null>(null)
  const [showNewAnalysis, setShowNewAnalysis] = useState(false)

  // 新建分析状态
  const [selectedSymbol, setSelectedSymbol] = useState('')
  const [selectedName, setSelectedName] = useState('')
  const [searchInput, setSearchInput] = useState('')
  const [suggestResults, setSuggestResults] = useState<Array<{ symbol: string; name: string; market: string; sector: string }>>([])
  const [suggestLoading, setSuggestLoading] = useState(false)
  const [analyzing, setAnalyzing] = useState(false)
  const [stepIdx, setStepIdx] = useState(0)
  const [elapsedSec, setElapsedSec] = useState(0)   // 真实经过秒数
  const [error, setError] = useState<string | null>(null)

  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null)
  const stepTimerRef = useRef<ReturnType<typeof setInterval> | null>(null)
  const activePollTaskRef = useRef<string | null>(null)
  const pollStartRef = useRef<number>(0)             // 轮询开始时间戳
  const suggestTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  const autoStartRef = useRef(false) // 防止自动触发重复执行

  // 读取 URL 参数（从市场行情跳转过来时，自动填充标的）
  const [searchParams, setSearchParams] = useSearchParams()
  const urlSymbol = searchParams.get('symbol') || ''
  const urlName = searchParams.get('name') || ''

  // 持久化 tasks
  useEffect(() => { saveTasks(tasks) }, [tasks])

  // 恢复中断的轮询（刷新/切页后回来，pending 任务继续轮询）
  useEffect(() => {
    const pendingTasks = tasks.filter(t => t.status === 'pending')
    if (pendingTasks.length > 0) {
      const latest = pendingTasks[pendingTasks.length - 1]
      setActiveTaskId(latest.task_id)
      setShowNewAnalysis(false)
      setAnalyzing(true)
      setStepIdx(4)
      resumePolling(latest.task_id)
    } else if (tasks.length > 0 && !urlSymbol) {
      setActiveTaskId(tasks[0].task_id)
    } else {
      setShowNewAnalysis(true)
    }
    return () => {
      if (pollRef.current) clearInterval(pollRef.current)
      if (stepTimerRef.current) clearInterval(stepTimerRef.current)
    }
  }, []) // 只在挂载时执行

  // 处理 URL 参数：从市场行情页点击「AI深度分析」跳转过来，只预填标的，不自动开始分析
  useEffect(() => {
    if (!urlSymbol || autoStartRef.current) return
    autoStartRef.current = true

    // 仅填充标的，展示新建面板，让用户手动点击「开始深度分析」
    setSelectedSymbol(urlSymbol)
    setSelectedName(urlName)
    setSearchInput(urlName ? `${urlSymbol}  ${urlName}` : urlSymbol)
    setShowNewAnalysis(true)
    setActiveTaskId(null)

    // 清除 URL 参数，避免刷新时重复触发
    setSearchParams({}, { replace: true })
  }, [urlSymbol]) // 只在 urlSymbol 变化时触发

  // 更新任务
  const updateTask = useCallback((task_id: string, patch: Partial<TaskRecord>) => {
    setTasks(prev => {
      const next = prev.map(t => t.task_id === task_id ? { ...t, ...patch } : t)
      saveTasks(next)
      return next
    })
  }, [])

  // 完成任务的公共逻辑
  const finishTask = useCallback((tid: string, r: any) => {
    clearInterval(pollRef.current!)
    activePollTaskRef.current = null
    updateTask(tid, {
      status: 'completed',
      result: r,
      rating: r?.report?.investment_strategy?.rating,
      overall_score: r?.report?.scores?.overall,
    })
    setAnalyzing(false)
    setStepIdx(STEPS.length - 1)
    setElapsedSec(0)
  }, [updateTask])

  // 恢复轮询（刷新/切页后继续，使用 Date.now() 计算真实经过时间）
  const resumePolling = useCallback((tid: string) => {
    if (activePollTaskRef.current === tid) return
    activePollTaskRef.current = tid
    if (pollRef.current) clearInterval(pollRef.current)
    pollStartRef.current = Date.now()

    const checkResult = async () => {
      const elapsed = Math.round((Date.now() - pollStartRef.current) / 1000)
      setElapsedSec(elapsed)
      try {
        const res: any = await request.get(`/ai/invest-analysis/result/${tid}`)
        const data = res.data
        if (data?.status === 'completed') {
          finishTask(tid, data.result)
          return
        }
      } catch { /* continue */ }
      // 超过 5 分钟超时
      if (Date.now() - pollStartRef.current > 300_000) {
        clearInterval(pollRef.current!)
        activePollTaskRef.current = null
        updateTask(tid, { status: 'error', error: '分析超时（5分钟），请重新提交' })
        setAnalyzing(false)
      }
    }

    // 立即检查一次（如果结果文件已存在则秒级响应）
    checkResult()
    pollRef.current = setInterval(checkResult, 2000)
  }, [finishTask, updateTask])

  // 开始新分析
  const startAnalysis = async () => {
    if (!selectedSymbol) { message.warning('请先选择一个股票标的'); return }
    setAnalyzing(true)
    setError(null)
    setStepIdx(0)
    setElapsedSec(0)

    // 步骤动画
    let step = 0
    if (stepTimerRef.current) clearInterval(stepTimerRef.current)
    stepTimerRef.current = setInterval(() => {
      step += 1
      if (step < 4) setStepIdx(step)
      else clearInterval(stepTimerRef.current!)
    }, 1500)

    try {
      const res: any = await request.post('/ai/invest-analysis', {
        symbol: selectedSymbol,
        name: selectedName,
      })
      clearInterval(stepTimerRef.current!)
      const data = res.data
      if (!data?.task_id) throw new Error('未获取到任务ID')

      // 加入任务列表
      const newTask: TaskRecord = {
        task_id: data.task_id,
        symbol: selectedSymbol,
        name: selectedName || data.name || selectedSymbol,
        status: 'pending',
        created_at: new Date().toISOString(),
      }
      setTasks(prev => {
        const next = [newTask, ...prev]
        saveTasks(next)
        return next
      })
      setActiveTaskId(data.task_id)
      setShowNewAnalysis(false)
      setStepIdx(4)
      resumePolling(data.task_id)
    } catch (e: any) {
      clearInterval(stepTimerRef.current!)
      setError(e?.detail || e?.message || '分析请求失败')
      setAnalyzing(false)
    }
  }

  const deleteTask = (task_id: string) => {
    setTasks(prev => {
      const next = prev.filter(t => t.task_id !== task_id)
      saveTasks(next)
      return next
    })
    if (activeTaskId === task_id) {
      if (pollRef.current) clearInterval(pollRef.current)
      setAnalyzing(false)
      const remaining = tasks.filter(t => t.task_id !== task_id)
      if (remaining.length > 0) setActiveTaskId(remaining[0].task_id)
      else { setActiveTaskId(null); setShowNewAnalysis(true) }
    }
  }

  const selectTask = (task_id: string) => {
    if (pollRef.current && activePollTaskRef.current !== task_id) {
      clearInterval(pollRef.current)
      activePollTaskRef.current = null
    }
    setActiveTaskId(task_id)
    setShowNewAnalysis(false)
    setAnalyzing(false)
    setError(null)

    // 如果点击的是 pending 任务，恢复轮询
    const t = tasks.find(x => x.task_id === task_id)
    if (t?.status === 'pending') {
      setAnalyzing(true)
      setStepIdx(4)
      resumePolling(task_id)
    }
  }

  const openNewAnalysis = () => {
    if (analyzing) return
    if (pollRef.current) clearInterval(pollRef.current)
    activePollTaskRef.current = null
    setActiveTaskId(null)
    setShowNewAnalysis(true)
    setError(null)
    setAnalyzing(false)
  }

  const activeTask = tasks.find(t => t.task_id === activeTaskId)

  // 实时搜索：debounce 300ms 调用后端 /market/stock-suggest 接口
  const handleSearchChange = useCallback((val: string) => {
    setSearchInput(val)
    // 输入变化时清空已选，避免旧选项残留
    if (selectedSymbol && val !== selectedSymbol) {
      setSelectedSymbol('')
      setSelectedName('')
    }
    if (suggestTimerRef.current) clearTimeout(suggestTimerRef.current)
    if (!val.trim()) {
      setSuggestResults([])
      return
    }
    suggestTimerRef.current = setTimeout(async () => {
      setSuggestLoading(true)
      try {
        const res: any = await request.get('/market/stock-suggest', { params: { q: val.trim(), limit: 12 } })
        setSuggestResults(Array.isArray(res.data) ? res.data : [])
      } catch {
        setSuggestResults([])
      } finally {
        setSuggestLoading(false)
      }
    }, 300)
  }, [selectedSymbol])

  // 搜索下拉选项：来自实时接口结果（有内容时）或 QUICK_SYMBOLS 兜底
  const displayItems = suggestResults.length > 0
    ? suggestResults
    : (searchInput.trim()
      ? [] // 有输入但接口还在加载中，不显示 QUICK_SYMBOLS
      : QUICK_SYMBOLS.map(s => ({ symbol: s.symbol, name: s.name, market: 'A_SHARE', sector: s.tag }))
    )

  const searchOptions = [
    ...displayItems.map(s => ({
      value: s.symbol,
      label: (
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <span>
            <Text style={{ color: '#e2e8f0', fontFamily: 'monospace' }}>{s.symbol}</Text>
            <Text style={{ color: '#94a3b8', marginLeft: 8 }}>{s.name}</Text>
          </span>
          {s.sector && (
            <Tag style={{ fontSize: 10, background: '#0f172a', borderColor: '#334155', color: '#64748b', flexShrink: 0 }}>
              {s.sector}
            </Tag>
          )}
        </div>
      ),
    })),
  ]

  const pendingCount = tasks.filter(t => t.status === 'pending').length

  return (
    <div style={{ padding: '20px 24px', height: '100%' }}>
      {/* 标题栏 */}
      <div style={{ marginBottom: 18, display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
        <div>
          <Title level={4} style={{ color: '#e2e8f0', margin: 0 }}>
            <RobotOutlined style={{ color: '#00d4aa', marginRight: 8 }} />
            投资分析助手
          </Title>
          <Text style={{ color: '#64748b', fontSize: 12 }}>
            由 CodeFlicker AI Agent 驱动 · 研报 · 行业 · 竞对 · 财报 · 估值 — 五维分析
          </Text>
        </div>
        <Button
          icon={<PlusOutlined />}
          onClick={openNewAnalysis}
          disabled={analyzing}
          style={{ background: '#1e293b', borderColor: '#334155', color: '#94a3b8' }}
        >
          新建分析
        </Button>
      </div>

      <Row gutter={16} style={{ height: 'calc(100vh - 160px)' }}>
        {/* ── 左侧：任务历史列表 ── */}
        <Col xs={24} lg={6} style={{ height: '100%' }}>
          <div style={{
            background: '#1e293b', border: '1px solid #334155', borderRadius: 12,
            height: '100%', display: 'flex', flexDirection: 'column', overflow: 'hidden',
          }}>
            {/* 列表头 */}
            <div style={{ padding: '12px 14px', borderBottom: '1px solid #334155', flexShrink: 0 }}>
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                <Space>
                  <HistoryOutlined style={{ color: '#64748b' }} />
                  <Text style={{ color: '#e2e8f0', fontWeight: 600, fontSize: 13 }}>分析任务</Text>
                  {tasks.length > 0 && (
                    <Tag style={{ background: '#0f172a', borderColor: '#334155', color: '#64748b', fontSize: 11, margin: 0 }}>
                      {tasks.length}
                    </Tag>
                  )}
                </Space>
                {pendingCount > 0 && (
                  <Badge count={pendingCount} size="small" color="#0ea5e9">
                    <Text style={{ color: '#0ea5e9', fontSize: 11 }}>进行中</Text>
                  </Badge>
                )}
              </div>
            </div>

            {/* 任务列表 */}
            <div style={{ flex: 1, overflowY: 'auto', padding: '8px 8px' }}>
              {tasks.length === 0 ? (
                <div style={{ padding: '40px 20px', textAlign: 'center' }}>
                  <RobotOutlined style={{ fontSize: 32, color: '#334155', display: 'block', marginBottom: 8 }} />
                  <Text style={{ color: '#334155', fontSize: 12 }}>还没有分析任务</Text>
                </div>
              ) : (
                tasks.map(task => (
                  <TaskListItem
                    key={task.task_id}
                    task={task}
                    active={activeTaskId === task.task_id}
                    onSelect={() => selectTask(task.task_id)}
                    onDelete={() => deleteTask(task.task_id)}
                  />
                ))
              )}
            </div>

            {/* 底部：新建分析入口 */}
            <div style={{ padding: '10px 12px', borderTop: '1px solid #334155', flexShrink: 0 }}>
              <Button
                block icon={<ThunderboltOutlined />}
                onClick={openNewAnalysis}
                disabled={analyzing}
                style={{
                  background: '#00d4aa15', borderColor: '#00d4aa40',
                  color: '#00d4aa', fontWeight: 600,
                }}
              >
                开始新分析
              </Button>
            </div>
          </div>
        </Col>

        {/* ── 右侧：内容区 ── */}
        <Col xs={24} lg={18} style={{ height: '100%', overflowY: 'auto' }}>
          {/* === 新建分析面板 === */}
          {showNewAnalysis && (
            <Row gutter={[16, 16]}>
              {/* 标的选择 */}
              <Col xs={24} md={10}>
                <Card
                  style={{ background: '#1e293b', border: '1px solid #334155', borderRadius: 12 }}
                  styles={{ header: { borderBottom: '1px solid #334155' } }}
                  title={<Text style={{ color: '#e2e8f0' }}>选择分析标的</Text>}
                >
                  <AutoComplete
                    options={searchOptions}
                    value={searchInput}
                    onChange={handleSearchChange}
                    onSelect={(val: string) => {
                      // 从接口结果或 QUICK_SYMBOLS 中找到对应名称
                      const found =
                        suggestResults.find(s => s.symbol === val) ??
                        QUICK_SYMBOLS.find(s => s.symbol === val)
                      setSelectedSymbol(val)
                      setSelectedName(found?.name ?? '')
                      setSearchInput(found ? `${val}  ${found.name}` : val)
                    }}
                    notFoundContent={
                      searchInput.trim() ? (
                        suggestLoading
                          ? <div style={{ padding: '8px 12px', color: '#64748b', fontSize: 12 }}>搜索中...</div>
                          : <div style={{ padding: '8px 12px', color: '#64748b', fontSize: 12 }}>未找到匹配股票，可直接输入代码（如 002156.SZ）后按 Enter</div>
                      ) : null
                    }
                    style={{ width: '100%', marginBottom: 12 }}
                  >
                    <Input
                      prefix={<SearchOutlined style={{ color: suggestLoading ? '#00d4aa' : '#64748b' }} />}
                      placeholder="输入股票名称（如 通富微电）或代码（如 002156.SZ）..."
                      style={{ background: '#0f172a', borderColor: '#334155', color: '#e2e8f0' }}
                      onPressEnter={() => {
                        // 如果已有搜索结果就选第一条，否则用当前输入
                        if (suggestResults.length > 0) {
                          const first = suggestResults[0]
                          setSelectedSymbol(first.symbol)
                          setSelectedName(first.name)
                          setSearchInput(`${first.symbol}  ${first.name}`)
                        } else {
                          // 直接用当前输入（去掉名称部分，只保留代码）
                          const raw = searchInput.trim().split(/\s+/)[0].toUpperCase()
                          if (raw) {
                            setSelectedSymbol(raw)
                            setSearchInput(raw)
                          }
                        }
                      }}
                    />
                  </AutoComplete>

                  <div style={{ marginBottom: 12 }}>
                    <Text style={{ color: '#64748b', fontSize: 11, display: 'block', marginBottom: 7 }}>快速选择</Text>
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 5 }}>
                      {QUICK_SYMBOLS.map(s => (
                        <Tag key={s.symbol}
                          style={{
                            cursor: 'pointer',
                            background: selectedSymbol === s.symbol ? '#00d4aa15' : '#0f172a',
                            borderColor: selectedSymbol === s.symbol ? '#00d4aa' : '#334155',
                            color: selectedSymbol === s.symbol ? '#00d4aa' : '#94a3b8',
                            padding: '2px 9px',
                          }}
                          onClick={() => { setSelectedSymbol(s.symbol); setSelectedName(s.name); setSearchInput(s.symbol) }}
                        >
                          {s.name}
                        </Tag>
                      ))}
                    </div>
                  </div>

                  {selectedSymbol && (
                    <div style={{ background: '#0f172a', borderRadius: 7, padding: '9px 12px', marginBottom: 12 }}>
                      <Text style={{ color: '#64748b', fontSize: 11 }}>已选标的</Text>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 7, marginTop: 3 }}>
                        <Text style={{ color: '#00d4aa', fontWeight: 700, fontSize: 15 }}>{selectedSymbol}</Text>
                        {selectedName && <Text style={{ color: '#94a3b8', fontSize: 13 }}>{selectedName}</Text>}
                      </div>
                    </div>
                  )}

                  <Button block type="primary"
                    icon={analyzing ? <LoadingOutlined /> : <ThunderboltOutlined />}
                    disabled={!selectedSymbol || analyzing}
                    onClick={startAnalysis}
                    style={{
                      background: (!selectedSymbol || analyzing) ? '#0f172a' : '#00d4aa',
                      borderColor: (!selectedSymbol || analyzing) ? '#334155' : '#00d4aa',
                      color: (!selectedSymbol || analyzing) ? '#64748b' : '#000',
                      fontWeight: 700, height: 42, fontSize: 14,
                    }}
                  >
                    {analyzing ? 'AI 分析中...' : '开始深度分析'}
                  </Button>

                  {error && (
                    <Alert type="error" message={error} style={{ marginTop: 10 }} showIcon />
                  )}
                </Card>
              </Col>

              {/* 流程说明 */}
              <Col xs={24} md={14}>
                <Card
                  style={{ background: '#1e293b', border: '1px solid #334155', borderRadius: 12 }}
                  styles={{ body: { padding: '20px' } }}
                >
                  <Text style={{ color: '#e2e8f0', fontSize: 14, fontWeight: 600, display: 'block', marginBottom: 16 }}>
                    ⚡ 五维分析框架
                  </Text>
                  {[
                    { icon: <FileTextOutlined style={{ color: '#0ea5e9' }} />, title: '研报分析', desc: '机构研判逻辑、目标价区间、近期催化剂' },
                    { icon: <BarChartOutlined style={{ color: '#8b5cf6' }} />, title: '行业分析', desc: '景气度、竞争格局、周期判断、政策影响' },
                    { icon: <TeamOutlined style={{ color: '#f97316' }} />, title: '竞对分析', desc: '主要竞争对手、市场份额、竞争壁垒' },
                    { icon: <FundOutlined style={{ color: '#f59e0b' }} />, title: '财报分析', desc: 'ROE、营收/利润增速、成长性评估' },
                    { icon: <DollarOutlined style={{ color: '#22c55e' }} />, title: '估值分析', desc: 'PE/PB历史分位、DCF、合理价格区间' },
                  ].map(({ icon, title, desc }) => (
                    <div key={title} style={{ display: 'flex', gap: 12, marginBottom: 14 }}>
                      <div style={{ width: 32, height: 32, borderRadius: 8, background: '#0f172a', display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0 }}>
                        {icon}
                      </div>
                      <div>
                        <Text style={{ color: '#e2e8f0', fontWeight: 600, fontSize: 13, display: 'block' }}>{title}</Text>
                        <Text style={{ color: '#64748b', fontSize: 12 }}>{desc}</Text>
                      </div>
                    </div>
                  ))}
                  <Divider style={{ borderColor: '#334155', margin: '12px 0' }} />
                  <div style={{ padding: '8px 10px', background: '#0f172a', borderRadius: 6 }}>
                    <Text style={{ color: '#475569', fontSize: 11 }}>
                      <InfoCircleOutlined style={{ marginRight: 4 }} />
                      由 CodeFlicker IDE 内置 AI 执行，无需配置任何 API Key · 分析结果自动保存，切换页面不丢失
                    </Text>
                  </div>
                </Card>
              </Col>
            </Row>
          )}

          {/* === 分析中状态 === */}
          {!showNewAnalysis && analyzing && activeTask && (
            <Card
              style={{ background: '#1e293b', border: '1px solid #334155', borderRadius: 12 }}
              styles={{ body: { padding: '28px 32px' } }}
            >
              <div style={{ textAlign: 'center', marginBottom: 28 }}>
                <div style={{
                  width: 64, height: 64, borderRadius: '50%',
                  background: 'linear-gradient(135deg, #00d4aa, #0ea5e9)',
                  display: 'flex', alignItems: 'center', justifyContent: 'center',
                  margin: '0 auto 12px', boxShadow: '0 0 24px #00d4aa40',
                }}>
                  <RobotOutlined style={{ color: '#fff', fontSize: 28 }} />
                </div>
                <Title level={5} style={{ color: '#e2e8f0', margin: '0 0 5px' }}>
                  CodeFlicker Agent 正在分析 {activeTask.name || activeTask.symbol}
                </Title>
                <Text style={{ color: '#64748b', fontSize: 12 }}>
                  正在进行研报 · 行业 · 竞对 · 财报 · 估值 五维深度分析，请稍候...
                </Text>
              </div>
              <Steps current={stepIdx} direction="vertical" size="small"
                items={STEPS.map((title, i) => ({
                  title: <Text style={{ color: i <= stepIdx ? '#e2e8f0' : '#475569', fontSize: 13 }}>{title}</Text>,
                  icon: i < stepIdx
                    ? <CheckCircleOutlined style={{ color: '#00d4aa' }} />
                    : i === stepIdx ? <LoadingOutlined style={{ color: '#0ea5e9' }} />
                    : <ClockCircleOutlined style={{ color: '#334155' }} />,
                }))}
              />
              <Alert
                style={{ marginTop: 18, background: '#0f172a', border: '1px solid #334155' }}
                icon={<RobotOutlined style={{ color: '#00d4aa' }} />}
                showIcon
                message={
                  <Text style={{ color: '#94a3b8', fontSize: 12 }}>
                    任务 ID: <Text code style={{ color: '#00d4aa' }}>{activeTask.task_id}</Text>
                    {' · '}已等待 {elapsedSec} 秒 · 切换页面后回来任务仍会继续
                  </Text>
                }
                type="info"
              />
            </Card>
          )}

          {/* === 已完成：展示报告 === */}
          {!showNewAnalysis && !analyzing && activeTask?.status === 'completed' && activeTask.result && (
            <Card
              title={
                <Space>
                  <RobotOutlined style={{ color: '#00d4aa' }} />
                  <Text style={{ color: '#e2e8f0' }}>
                    {activeTask.name || activeTask.symbol} 投资分析报告
                  </Text>
                  <Tag style={{ fontSize: 11, background: '#00d4aa15', borderColor: '#00d4aa', color: '#00d4aa' }}>
                    五维分析
                  </Tag>
                  {activeTask.rating && (
                    <Tag style={{
                      fontSize: 11,
                      background: `${RATING_COLOR[activeTask.rating] ?? '#f59e0b'}15`,
                      borderColor: RATING_COLOR[activeTask.rating] ?? '#f59e0b',
                      color: RATING_COLOR[activeTask.rating] ?? '#f59e0b',
                    }}>
                      {activeTask.rating}
                    </Tag>
                  )}
                </Space>
              }
              extra={
                activeTask.result?.generated_at
                  ? <Text style={{ color: '#475569', fontSize: 11 }}>
                      {new Date(activeTask.result.generated_at).toLocaleString('zh-CN')}
                    </Text>
                  : null
              }
              style={{ background: '#1e293b', border: '1px solid #334155', borderRadius: 12 }}
              styles={{ header: { borderBottom: '1px solid #334155' } }}
            >
              <AnalysisReport result={activeTask.result} />
            </Card>
          )}

          {/* === 错误状态 === */}
          {!showNewAnalysis && !analyzing && activeTask?.status === 'error' && (
            <Card
              style={{ background: '#1e293b', border: '1px solid #ef444440', borderRadius: 12 }}
              styles={{ body: { padding: '28px', textAlign: 'center' } }}
            >
              <WarningOutlined style={{ color: '#ef4444', fontSize: 40, display: 'block', marginBottom: 12 }} />
              <Title level={5} style={{ color: '#ef4444', margin: '0 0 8px' }}>分析失败</Title>
              <Text style={{ color: '#94a3b8' }}>{activeTask.error ?? '未知错误'}</Text>
              <div style={{ marginTop: 16 }}>
                <Button icon={<ReloadOutlined />} onClick={openNewAnalysis}
                  style={{ borderColor: '#334155', color: '#94a3b8' }}>
                  重新分析
                </Button>
              </div>
            </Card>
          )}

          {/* === 空状态：没有选中任务且不在新建 === */}
          {!showNewAnalysis && !activeTask && (
            <div style={{
              display: 'flex', flexDirection: 'column', alignItems: 'center',
              justifyContent: 'center', height: 400, textAlign: 'center',
            }}>
              <RobotOutlined style={{ fontSize: 64, color: '#1e293b', marginBottom: 16 }} />
              <Title level={4} style={{ color: '#334155', margin: '0 0 8px' }}>选择或新建分析任务</Title>
              <Text style={{ color: '#475569', maxWidth: 360, lineHeight: 1.8 }}>
                从左侧选择历史任务查看报告，或点击「开始新分析」提交新的五维投资分析任务。
              </Text>
              <Button type="primary" icon={<PlusOutlined />} onClick={openNewAnalysis}
                style={{ marginTop: 16, background: '#00d4aa', borderColor: '#00d4aa', color: '#000', fontWeight: 700 }}>
                开始新分析
              </Button>
            </div>
          )}
        </Col>
      </Row>
    </div>
  )
}
