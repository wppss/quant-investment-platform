import { Layout, Menu, Avatar, Dropdown, Space, Typography } from 'antd'
import { Outlet, useNavigate, useLocation } from 'react-router-dom'
import {
  DashboardOutlined,
  StockOutlined,
  RobotOutlined,
  CodeOutlined,
  ExperimentOutlined,
  LineChartOutlined,
  UserOutlined,
  LogoutOutlined,
  BellOutlined,
  FundOutlined,
} from '@ant-design/icons'
import { useAuthStore } from '@/store/authStore'

const { Sider, Header, Content } = Layout

const menuItems = [
  { key: '/dashboard', icon: <DashboardOutlined />, label: '行情看板' },
  { key: '/market', icon: <StockOutlined />, label: '市场行情' },
  { key: '/ai', icon: <RobotOutlined />, label: 'AI 分析' },
  { key: '/investment-analyst', icon: <FundOutlined />, label: '投资分析助手' },
  { key: '/strategy', icon: <CodeOutlined />, label: '策略管理' },
  { key: '/backtest', icon: <ExperimentOutlined />, label: '回测中心' },
  { key: '/trading', icon: <LineChartOutlined />, label: '交易中心' },
]

export default function MainLayout() {
  const navigate = useNavigate()
  const location = useLocation()
  const { user, logout } = useAuthStore()

  const selectedKey = '/' + location.pathname.split('/')[1]

  const userMenu = [
    {
      key: 'logout',
      icon: <LogoutOutlined />,
      label: '退出登录',
      onClick: () => { logout(); navigate('/login') },
    },
  ]

  return (
    <Layout style={{ minHeight: '100vh', background: '#0d1117' }}>
      {/* 侧边栏 */}
      <Sider
        width={220}
        style={{
          background: '#0f172a',
          borderRight: '1px solid #1e293b',
          position: 'fixed',
          height: '100vh',
          left: 0,
          top: 0,
          zIndex: 100,
        }}
      >
        {/* Logo */}
        <div style={{
          padding: '20px 24px',
          borderBottom: '1px solid #1e293b',
          marginBottom: 8,
        }}>
          <Typography.Text style={{ color: '#00d4aa', fontSize: 20, fontWeight: 700 }}>
            📈 QuantVision
          </Typography.Text>
          <div style={{ color: '#64748b', fontSize: 11, marginTop: 2 }}>
            AI 驱动量化投资
          </div>
        </div>

        {/* 导航菜单 */}
        <Menu
          mode="inline"
          selectedKeys={[selectedKey]}
          style={{ background: 'transparent', border: 'none' }}
          items={menuItems}
          onClick={({ key }) => navigate(key)}
          theme="dark"
        />
      </Sider>

      {/* 右侧区域：Header + Content 整体滚动，不用 sticky/z-index */}
      <Layout style={{ marginLeft: 220, display: 'flex', flexDirection: 'column', minHeight: '100vh' }}>
        {/* 顶部栏 - 不设 position/zIndex，避免 Chrome stacking context 蒙层问题 */}
        <Header style={{
          background: '#0f172a',
          borderBottom: '1px solid #1e293b',
          padding: '0 24px',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'flex-end',
          height: 56,
          flexShrink: 0,
        }}>
          <Space size={20}>
            <div style={{ position: 'relative', display: 'inline-flex', cursor: 'pointer' }}>
              <BellOutlined style={{ fontSize: 18, color: '#94a3b8' }} />
              <span style={{
                position: 'absolute', top: -4, right: -6,
                background: '#ef4444', color: '#fff',
                fontSize: 10, fontWeight: 700,
                borderRadius: '50%', width: 14, height: 14,
                display: 'flex', alignItems: 'center', justifyContent: 'center',
                lineHeight: 1,
              }}>2</span>
            </div>
            <Dropdown menu={{ items: userMenu }} placement="bottomRight" trigger={['click']}>
              <Space style={{ cursor: 'pointer' }}>
                <Avatar size={32} icon={<UserOutlined />} style={{ background: '#00d4aa' }} />
                <Typography.Text style={{ color: '#e2e8f0', fontSize: 14 }}>
                  {user?.username || '用户'}
                </Typography.Text>
              </Space>
            </Dropdown>
          </Space>
        </Header>

        {/* 主内容区 */}
        <Content style={{
          background: '#0d1117',
          flex: 1,
          padding: 0,
          position: 'relative',  /* 确保 Content 自己的 z-index 生效 */
          zIndex: 0,
        }}>
          <Outlet />
        </Content>
      </Layout>
    </Layout>
  )
}
