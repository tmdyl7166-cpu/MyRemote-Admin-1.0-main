"""WebSocket 连接管理：广播 + 慢客户端丢弃策略。

前端断线后通过 REST `/api/events?after_id=` 补拉历史，因此这里只负责"在线推送"，
不承担可靠性保证；事件可靠性的唯一来源是 SQLite 事件表。
"""

import asyncio
from typing import Dict, List, Tuple


class ConnectionManager:
    def __init__(self, max_queue: int = 500):
        self._queues: Dict[int, asyncio.Queue] = {}
        self._next_id = 1
        self.max_queue = max_queue

    @property
    def count(self) -> int:
        return len(self._queues)

    def register(self) -> Tuple[int, asyncio.Queue]:
        cid = self._next_id
        self._next_id += 1
        queue: asyncio.Queue = asyncio.Queue(maxsize=self.max_queue)
        self._queues[cid] = queue
        return cid, queue

    def unregister(self, cid: int) -> None:
        self._queues.pop(cid, None)

    async def broadcast(self, message: dict) -> int:
        """向所有在线连接投递；队列满时丢最旧的一条，保证最新事件优先。"""
        delivered = 0
        for queue in list(self._queues.values()):
            try:
                queue.put_nowait(message)
                delivered += 1
            except asyncio.QueueFull:
                try:
                    queue.get_nowait()
                except asyncio.QueueEmpty:
                    pass
                try:
                    queue.put_nowait(message)
                    delivered += 1
                except asyncio.QueueFull:
                    pass
        return delivered

    def queue_sizes(self) -> List[int]:
        return [q.qsize() for q in self._queues.values()]
