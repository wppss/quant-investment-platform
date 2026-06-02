"""
本地 Agent IPC 系统
================
架构：QuantVision 后端 → 写任务文件(/tmp/quant_tasks/) → CodeFlicker Agent 执行分析 → 写结果文件 → 后端轮询读取

任务文件格式: /tmp/quant_tasks/{task_id}.json
结果文件格式: /tmp/quant_tasks/{task_id}_result.json
"""
import asyncio
import json
import os
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional

TASK_DIR = Path("/tmp/quant_tasks")
TASK_DIR.mkdir(exist_ok=True)


def create_task_file(task_id: str, symbol: str, name: str, data: dict) -> Path:
    """创建任务文件，供 CodeFlicker Agent 读取并执行分析"""
    task_file = TASK_DIR / f"{task_id}.json"
    result_file = TASK_DIR / f"{task_id}_result.json"

    task = {
        "task_id": task_id,
        "symbol": symbol,
        "name": name,
        "created_at": datetime.now().isoformat(),
        "status": "pending",
        "task_file": str(task_file),
        "result_file": str(result_file),
        "data": data,
    }
    task_file.write_text(json.dumps(task, ensure_ascii=False, indent=2), encoding="utf-8")
    return task_file


async def wait_for_result(task_id: str, timeout: int = 120) -> Optional[dict]:
    """
    轮询等待结果文件出现（由 CodeFlicker Agent 写入）
    timeout: 最大等待秒数
    """
    result_file = TASK_DIR / f"{task_id}_result.json"
    elapsed = 0
    interval = 2  # 每2秒检查一次

    while elapsed < timeout:
        if result_file.exists():
            try:
                content = result_file.read_text(encoding="utf-8")
                result = json.loads(content)
                return result
            except (json.JSONDecodeError, IOError):
                pass  # 文件还在写入中，继续等待
        await asyncio.sleep(interval)
        elapsed += interval

    return None  # 超时


def get_task_status(task_id: str) -> str:
    """获取任务状态"""
    result_file = TASK_DIR / f"{task_id}_result.json"
    task_file = TASK_DIR / f"{task_id}.json"

    if result_file.exists():
        try:
            result = json.loads(result_file.read_text(encoding="utf-8"))
            return result.get("status", "completed")
        except Exception:
            return "error"

    if task_file.exists():
        return "pending"

    return "not_found"


def get_pending_tasks() -> list[dict]:
    """获取所有待处理的任务（供 CodeFlicker Agent 监听使用）"""
    tasks = []
    for task_file in TASK_DIR.glob("*.json"):
        if "_result" in task_file.name:
            continue
        result_file = TASK_DIR / f"{task_file.stem}_result.json"
        if not result_file.exists():
            try:
                task = json.loads(task_file.read_text(encoding="utf-8"))
                tasks.append(task)
            except Exception:
                continue
    return tasks


def write_result(task_id: str, result: dict):
    """写入分析结果（供 CodeFlicker Agent 调用）"""
    result_file = TASK_DIR / f"{task_id}_result.json"
    result["status"] = "completed"
    result["completed_at"] = datetime.now().isoformat()
    result_file.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
