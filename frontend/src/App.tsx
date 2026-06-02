import { Routes, Route, Navigate } from 'react-router-dom'
import { useAuthStore } from '@/store/authStore'
import MainLayout from '@/components/Layout/MainLayout'
import Dashboard from '@/pages/Dashboard'
import Market from '@/pages/Market'
import StockDetail from '@/pages/Market/StockDetail'
import AIAnalyst from '@/pages/AIAnalyst'
import InvestmentAnalyst from '@/pages/InvestmentAnalyst'
import StrategyList from '@/pages/Strategy'
import BacktestReport from '@/pages/Backtest'
import Trading from '@/pages/Trading'
import Login from '@/pages/Auth/Login'

function PrivateRoute({ children }: { children: React.ReactNode }) {
  const { token } = useAuthStore()
  return token ? <>{children}</> : <Navigate to="/login" replace />
}

function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route
        path="/"
        element={
          <PrivateRoute>
            <MainLayout />
          </PrivateRoute>
        }
      >
        <Route index element={<Navigate to="/dashboard" replace />} />
        <Route path="dashboard" element={<Dashboard />} />
        <Route path="market" element={<Market />} />
        <Route path="market/:symbol" element={<StockDetail />} />
        <Route path="market/:symbol.:ext" element={<StockDetail />} />
        <Route path="ai" element={<AIAnalyst />} />
        <Route path="investment-analyst" element={<InvestmentAnalyst />} />
        <Route path="strategy" element={<StrategyList />} />
        <Route path="backtest/:taskId?" element={<BacktestReport />} />
        <Route path="trading" element={<Trading />} />
      </Route>
    </Routes>
  )
}

export default App
