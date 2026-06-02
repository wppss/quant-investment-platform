"""
WebSocket 连接管理器 - 实时行情推送
"""
import asyncio
import json
from typing import Dict, Set

from fastapi import WebSocket


class ConnectionManager:
    """管理所有 WebSocket 连接，支持按 symbol 订阅"""

    def __init__(self):
        # {symbol: {websocket, ...}}
        self._subscriptions: Dict[str, Set[WebSocket]] = {}
        # 所有活跃连接
        self._active_connections: Set[WebSocket] = set()

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self._active_connections.add(websocket)

    def disconnect(self, websocket: WebSocket):
        self._active_connections.discard(websocket)
        # 从所有订阅中移除
        for symbol in list(self._subscriptions.keys()):
            self._subscriptions[symbol].discard(websocket)
            if not self._subscriptions[symbol]:
                del self._subscriptions[symbol]

    def subscribe(self, websocket: WebSocket, symbol: str):
        """订阅某个 symbol 的实时行情"""
        if symbol not in self._subscriptions:
            self._subscriptions[symbol] = set()
        self._subscriptions[symbol].add(websocket)

    def unsubscribe(self, websocket: WebSocket, symbol: str):
        """取消订阅"""
        if symbol in self._subscriptions:
            self._subscriptions[symbol].discard(websocket)

    async def send_to_symbol(self, symbol: str, data: dict):
        """向订阅了指定 symbol 的所有客户端推送消息"""
        if symbol not in self._subscriptions:
            return
        disconnected = set()
        for websocket in self._subscriptions[symbol].copy():
            try:
                await websocket.send_text(json.dumps(data, ensure_ascii=False, default=str))
            except Exception:
                disconnected.add(websocket)
        # 清理断开的连接
        for ws in disconnected:
            self.disconnect(ws)

    async def broadcast(self, data: dict):
        """广播给所有连接"""
        disconnected = set()
        for websocket in self._active_connections.copy():
            try:
                await websocket.send_text(json.dumps(data, ensure_ascii=False, default=str))
            except Exception:
                disconnected.add(websocket)
        for ws in disconnected:
            self.disconnect(ws)


# 全局单例
ws_manager = ConnectionManager()
