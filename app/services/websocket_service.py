"""
WebSocket Service - Real-time features for live polls, Q&A, and capacity updates.
"""

import json
import logging
from typing import Dict, Set
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

logger = logging.getLogger(__name__)

websocket_router = APIRouter()


class ConnectionManager:
    """Manage WebSocket connections grouped by event/room."""

    def __init__(self):
        self.active_connections: Dict[str, Set[WebSocket]] = {}

    async def connect(self, websocket: WebSocket, room: str):
        await websocket.accept()
        if room not in self.active_connections:
            self.active_connections[room] = set()
        self.active_connections[room].add(websocket)
        logger.info(f"WebSocket connected to room: {room} (total: {len(self.active_connections[room])})")

    def disconnect(self, websocket: WebSocket, room: str):
        if room in self.active_connections:
            self.active_connections[room].discard(websocket)
            if not self.active_connections[room]:
                del self.active_connections[room]

    async def broadcast(self, room: str, message: dict):
        """Broadcast message to all connections in a room."""
        if room not in self.active_connections:
            return
        disconnected = set()
        for connection in self.active_connections[room]:
            try:
                await connection.send_json(message)
            except Exception:
                disconnected.add(connection)
        for conn in disconnected:
            self.active_connections[room].discard(conn)

    def get_connection_count(self, room: str) -> int:
        return len(self.active_connections.get(room, set()))


manager = ConnectionManager()


@websocket_router.websocket("/ws/{event_id}")
async def websocket_endpoint(websocket: WebSocket, event_id: str):
    """WebSocket endpoint for real-time event updates."""
    room = f"event:{event_id}"
    await manager.connect(websocket, room)

    try:
        # Notify room of new connection
        await manager.broadcast(room, {
            "type": "connection_count",
            "count": manager.get_connection_count(room),
        })

        while True:
            data = await websocket.receive_text()
            message = json.loads(data)
            msg_type = message.get("type", "")

            if msg_type == "poll_vote":
                await manager.broadcast(room, {
                    "type": "poll_update",
                    "poll_id": message.get("poll_id"),
                    "option_id": message.get("option_id"),
                })
            elif msg_type == "question":
                await manager.broadcast(room, {
                    "type": "new_question",
                    "question": message.get("text"),
                    "user": message.get("user_name"),
                })
            elif msg_type == "upvote":
                await manager.broadcast(room, {
                    "type": "question_upvote",
                    "question_id": message.get("question_id"),
                })
            else:
                await manager.broadcast(room, message)

    except WebSocketDisconnect:
        manager.disconnect(websocket, room)
        await manager.broadcast(room, {
            "type": "connection_count",
            "count": manager.get_connection_count(room),
        })
