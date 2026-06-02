# QuantVision AI 量化投资平台 启动指南

## 项目概述
前后端分离架构：后端使用 FastAPI（Python），前端使用 Vite + React。**必须先启动后端，再启动前端**，也可使用根目录的 `start.sh` 一键启动。

### ⚠️ 必须按顺序启动

#### 方式一：使用一键启动脚本（推荐）

```bash
bash start.sh
```

等待日志显示：`✅ QuantVision 启动完成！`

**访问地址**：
- 前端：http://localhost:3000
- 后端 API 文档：http://localhost:8000/docs
- 健康检查：http://localhost:8000/health

---

#### 方式二：分别启动

##### 步骤 1：启动后端

```bash
cd backend
venv/bin/python -m uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

等待日志显示：`✅ QuantVision 后端启动完成`

> ⚠️ 若 venv 不存在，先执行：`python3.11 -m venv venv && venv/bin/pip install -r requirements.txt`

##### 步骤 2：启动前端

```bash
cd frontend
npm run dev
```

**启动后访问**：http://localhost:3000

---

```yaml
backend:
  subProjectPath: backend
  command: venv/bin/python -m uvicorn main:app --host 0.0.0.0 --port 8000 --reload
  cwd: backend
  port: 8000
  previewUrl: http://localhost:8000/docs
  role: backend

frontend:
  subProjectPath: frontend
  command: npm run dev
  cwd: frontend
  port: 3000
  previewUrl: http://localhost:3000
  role: frontend
```
