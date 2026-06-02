import { useState } from 'react'
import { Form, Input, Button, Card, Typography, Space, message } from 'antd'
import { UserOutlined, LockOutlined, LineChartOutlined } from '@ant-design/icons'
import { useNavigate } from 'react-router-dom'
import request from '@/api/request'
import { useAuthStore } from '@/store/authStore'

const { Title, Text } = Typography

export default function Login() {
  const [loading, setLoading] = useState(false)
  const navigate = useNavigate()
  const { login } = useAuthStore()

  const onFinish = async (values: { username: string; password: string }) => {
    setLoading(true)
    try {
      const formData = new FormData()
      formData.append('username', values.username)
      formData.append('password', values.password)

      const res: any = await request.post('/auth/login', formData, {
        headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      })
      const data = res.data
      login(data.access_token, { user_id: data.user_id, username: data.username })
      message.success('登录成功')
      navigate('/dashboard')
    } catch (err: any) {
      message.error(err?.detail || '登录失败，请检查用户名和密码')
    } finally {
      setLoading(false)
    }
  }

  // 开发模式：快速登录（跳过后端验证）
  const devLogin = () => {
    login('dev_token_for_testing', { user_id: 'dev_user', username: 'dev' })
    navigate('/dashboard')
  }

  return (
    <div style={{
      minHeight: '100vh',
      background: '#0d1117',
      display: 'flex',
      alignItems: 'center',
      justifyContent: 'center',
      backgroundImage: 'radial-gradient(ellipse at top, #0f172a 0%, #0d1117 70%)',
    }}>
      <Card
        style={{
          width: 420,
          background: '#1e293b',
          border: '1px solid #334155',
          borderRadius: 16,
        }}
        bodyStyle={{ padding: '40px 48px' }}
      >
        {/* Logo */}
        <div style={{ textAlign: 'center', marginBottom: 36 }}>
          <div style={{ fontSize: 48, marginBottom: 8 }}>📈</div>
          <Title level={3} style={{ color: '#00d4aa', margin: 0 }}>QuantVision</Title>
          <Text style={{ color: '#64748b', fontSize: 13 }}>AI 驱动的量化投资平台</Text>
        </div>

        <Form onFinish={onFinish} layout="vertical" size="large">
          <Form.Item name="username" rules={[{ required: true, message: '请输入用户名' }]}>
            <Input
              prefix={<UserOutlined style={{ color: '#64748b' }} />}
              placeholder="用户名"
              style={{ background: '#0f172a', borderColor: '#334155' }}
            />
          </Form.Item>
          <Form.Item name="password" rules={[{ required: true, message: '请输入密码' }]}>
            <Input.Password
              prefix={<LockOutlined style={{ color: '#64748b' }} />}
              placeholder="密码"
              style={{ background: '#0f172a', borderColor: '#334155' }}
            />
          </Form.Item>
          <Form.Item style={{ marginBottom: 12 }}>
            <Button
              type="primary"
              htmlType="submit"
              block
              loading={loading}
              style={{ background: '#00d4aa', borderColor: '#00d4aa', height: 44 }}
            >
              登录
            </Button>
          </Form.Item>
        </Form>

        {/* 开发模式快速登录 */}
        <div style={{ textAlign: 'center', marginTop: 8 }}>
          <Button type="link" onClick={devLogin} style={{ color: '#64748b', fontSize: 12 }}>
            🔧 开发模式（跳过认证）
          </Button>
        </div>

        <div style={{ textAlign: 'center', marginTop: 16 }}>
          <Space>
            <Text style={{ color: '#64748b', fontSize: 12 }}>还没有账号？</Text>
            <Button type="link" style={{ color: '#00d4aa', padding: 0, fontSize: 12 }}>
              立即注册
            </Button>
          </Space>
        </div>
      </Card>
    </div>
  )
}
