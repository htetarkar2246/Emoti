import asyncio
import logging
from collections import defaultdict

from fastapi import WebSocket

logger = logging.getLogger(__name__)


class RobotConnectionManager:
    def __init__(self):
        self._connections: dict[str, set[WebSocket]] = defaultdict(set)
        self._lock = asyncio.Lock()

    async def register(self, robot_id: str, ws: WebSocket) -> None:
        async with self._lock:
            self._connections[robot_id].add(ws)
        logger.info("Robot websocket connected: robot_id=%s active=%s", robot_id, len(self._connections.get(robot_id, [])))

    async def unregister(self, robot_id: str, ws: WebSocket) -> None:
        async with self._lock:
            conns = self._connections.get(robot_id)
            if not conns:
                return
            conns.discard(ws)
            if not conns:
                self._connections.pop(robot_id, None)
        logger.info("Robot websocket disconnected: robot_id=%s", robot_id)

    async def broadcast(self, robot_id: str, payload: dict) -> int:
        async with self._lock:
            targets = list(self._connections.get(robot_id, set()))
        if not targets:
            return 0

        delivered = 0
        dead: list[WebSocket] = []
        for ws in targets:
            try:
                await ws.send_json(payload)
                delivered += 1
            except Exception:
                dead.append(ws)

        if dead:
            async with self._lock:
                conns = self._connections.get(robot_id)
                if conns is not None:
                    for ws in dead:
                        conns.discard(ws)
                    if not conns:
                        self._connections.pop(robot_id, None)
        return delivered


robot_ws_manager = RobotConnectionManager()
