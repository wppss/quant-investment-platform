#!/bin/bash
# QuantVision 量化投资平台 - 一键启动脚本

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$SCRIPT_DIR/backend"
FRONTEND_DIR="$SCRIPT_DIR/frontend"

echo ""
echo "╔══════════════════════════════════════════════╗"
echo "║   QuantVision AI 量化投资平台                 ║"
echo "║   启动中...                                   ║"
echo "╚══════════════════════════════════════════════╝"
echo ""

# 启动后端
echo "📦 [1/2] 启动后端服务 (FastAPI)..."
if [ ! -d "$BACKEND_DIR/venv" ]; then
    echo "⚠️  虚拟环境不存在，请先运行: cd backend && python3.11 -m venv venv && venv/bin/pip install -r requirements.txt"
    exit 1
fi

# 杀掉已有的后端进程
lsof -ti :8000 | xargs kill -9 2>/dev/null
cd "$BACKEND_DIR"
venv/bin/python -m uvicorn main:app --host 0.0.0.0 --port 8000 --reload &
BACKEND_PID=$!
echo "  ✅ 后端进程: PID=$BACKEND_PID"
echo "  📍 API 地址: http://localhost:8000"
echo "  📚 API 文档: http://localhost:8000/docs"

sleep 2

# 启动前端
echo ""
echo "🎨 [2/2] 启动前端服务 (Vite + React)..."
lsof -ti :3000 | xargs kill -9 2>/dev/null
cd "$FRONTEND_DIR"
npm run dev &
FRONTEND_PID=$!
echo "  ✅ 前端进程: PID=$FRONTEND_PID"
echo "  📍 前端地址: http://localhost:3000"

sleep 3

echo ""
echo "╔══════════════════════════════════════════════╗"
echo "║   🚀 QuantVision 启动完成！                   ║"
echo "╠══════════════════════════════════════════════╣"
echo "║   前端地址: http://localhost:3000             ║"
echo "║   API文档:  http://localhost:8000/docs       ║"
echo "║   健康检查: http://localhost:8000/health     ║"
echo "╠══════════════════════════════════════════════╣"
echo "║   默认账号: admin / admin123                 ║"
echo "║   或点击「开发模式」跳过登录                  ║"
echo "╚══════════════════════════════════════════════╝"
echo ""
echo "按 Ctrl+C 停止所有服务..."

# 等待并捕获退出信号
trap "echo ''; echo '正在停止服务...'; kill $BACKEND_PID $FRONTEND_PID 2>/dev/null; echo '✅ 服务已停止'; exit 0" INT TERM

wait
