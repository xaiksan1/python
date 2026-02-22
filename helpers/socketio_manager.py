"""
Socket.IO Manager for ADAM Real-time Monitoring Dashboard

Provides centralized WebSocket event broadcasting for agent updates,
logs, tasks, metrics, and notifications in real-time.
"""

from flask_socketio import SocketIO, emit
from typing import Any, Dict, Optional
import threading
from dataclasses import dataclass


@dataclass
class SocketIOConfig:
    """Configuration for Socket.IO"""
    cors_allowed_origins: str = "*"
    async_mode: str = "threading"
    max_http_buffer_size: int = 1e6
    ping_timeout: int = 60
    ping_interval: int = 25


class SocketIOManager:
    """
    Singleton manager for Socket.IO server instance.

    Handles:
    - Initialization and configuration of Socket.IO
    - Broadcasting events to connected clients
    - Managing connection lifecycle
    - Thread-safe event emission
    """

    _instance: Optional['SocketIOManager'] = None
    _lock = threading.Lock()

    def __init__(self):
        self.socketio: Optional[SocketIO] = None
        self.config = SocketIOConfig()
        self.connected_clients: Dict[str, Any] = {}
        self._initialized = False

    @classmethod
    def get_instance(cls) -> 'SocketIOManager':
        """Get or create singleton instance"""
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance

    def initialize(self, app) -> None:
        """
        Initialize Socket.IO with Flask application

        Args:
            app: Flask application instance
        """
        if self._initialized:
            return

        try:
            self.socketio = SocketIO(
                app,
                cors_allowed_origins=self.config.cors_allowed_origins,
                async_mode=self.config.async_mode,
                max_http_buffer_size=self.config.max_http_buffer_size,
                ping_timeout=self.config.ping_timeout,
                ping_interval=self.config.ping_interval,
                engineio_logger=False,
                socketio_logger=False
            )

            # Register event handlers
            self._register_handlers()

            self._initialized = True
            print("[SocketIO] Initialized successfully")
        except Exception as e:
            print(f"[SocketIO] Error initializing: {e}")
            raise

    def _register_handlers(self) -> None:
        """Register Socket.IO event handlers"""
        @self.socketio.on('connect')
        def on_connect(sid=None):
            self.connected_clients[sid] = {
                'connected_at': __import__('datetime').datetime.now(),
                'subscriptions': set()
            }
            print(f"[SocketIO] Client {sid} connected. Total: {len(self.connected_clients)}")

        @self.socketio.on('disconnect')
        def on_disconnect(sid=None):
            if sid in self.connected_clients:
                del self.connected_clients[sid]
            print(f"[SocketIO] Client {sid} disconnected. Total: {len(self.connected_clients)}")

        @self.socketio.on('request_snapshot')
        def on_request_snapshot(data):
            """Handle snapshot request from client"""
            # Send full state snapshot
            emit('snapshot_response', {
                'status': 'requested',
                'timestamp': __import__('datetime').datetime.now().isoformat()
            })

    # ============ BROADCAST METHODS ============

    def broadcast_log(self, log_entry: Dict[str, Any], to_room: Optional[str] = None) -> None:
        """
        Broadcast new log entry to all connected clients

        Args:
            log_entry: Serialized log entry dict
            to_room: Optional room ID to broadcast to specific room
        """
        if not self.socketio:
            return

        try:
            self.socketio.emit(
                'log_entry',
                log_entry,
                room=to_room,
                skip_sid=None
            )
        except Exception as e:
            print(f"[SocketIO] Error broadcasting log: {e}")

    def broadcast_agent_update(self, agent_context: Dict[str, Any], to_room: Optional[str] = None) -> None:
        """
        Broadcast agent status/context update

        Args:
            agent_context: Serialized agent context dict
            to_room: Optional room to broadcast to specific clients
        """
        if not self.socketio:
            return

        try:
            self.socketio.emit(
                'agent_update',
                agent_context,
                room=to_room,
                skip_sid=None
            )
        except Exception as e:
            print(f"[SocketIO] Error broadcasting agent update: {e}")

    def broadcast_task_update(self, task_data: Dict[str, Any], to_room: Optional[str] = None) -> None:
        """
        Broadcast task status update

        Args:
            task_data: Serialized task dict (includes state, schedule, plan, etc)
            to_room: Optional room to broadcast to specific clients
        """
        if not self.socketio:
            return

        try:
            self.socketio.emit(
                'task_update',
                task_data,
                room=to_room,
                skip_sid=None
            )
        except Exception as e:
            print(f"[SocketIO] Error broadcasting task update: {e}")

    def broadcast_metrics(self, metrics: Dict[str, Any], to_room: Optional[str] = None) -> None:
        """
        Broadcast system metrics (CPU, memory, tokens, etc)

        Args:
            metrics: Dict with metrics data {cpu: %, memory: %, tokens_used: int, ...}
            to_room: Optional room to broadcast to specific clients
        """
        if not self.socketio:
            return

        try:
            self.socketio.emit(
                'metrics_update',
                metrics,
                room=to_room,
                skip_sid=None
            )
        except Exception as e:
            print(f"[SocketIO] Error broadcasting metrics: {e}")

    def broadcast_notification(self, notification: Dict[str, Any], to_room: Optional[str] = None) -> None:
        """
        Broadcast notification (toast) to clients

        Args:
            notification: Serialized notification dict (type, message, priority, etc)
            to_room: Optional room to broadcast to specific clients
        """
        if not self.socketio:
            return

        try:
            self.socketio.emit(
                'notification',
                notification,
                room=to_room,
                skip_sid=None
            )
        except Exception as e:
            print(f"[SocketIO] Error broadcasting notification: {e}")

    def broadcast_consciousness_update(self, consciousness_state: Dict[str, Any], to_room: Optional[str] = None) -> None:
        """
        Broadcast digital twin consciousness state update

        Args:
            consciousness_state: Serialized consciousness state dict
            to_room: Optional room to broadcast to specific clients
        """
        if not self.socketio:
            return

        try:
            self.socketio.emit(
                'consciousness_update',
                consciousness_state,
                room=to_room,
                skip_sid=None
            )
        except Exception as e:
            print(f"[SocketIO] Error broadcasting consciousness update: {e}")

    def broadcast_mcp_update(self, mcp_data: Dict[str, Any], to_room: Optional[str] = None) -> None:
        """
        Broadcast MCP server status update

        Args:
            mcp_data: Serialized MCP server data
            to_room: Optional room to broadcast to specific clients
        """
        if not self.socketio:
            return

        try:
            self.socketio.emit(
                'mcp_update',
                mcp_data,
                room=to_room,
                skip_sid=None
            )
        except Exception as e:
            print(f"[SocketIO] Error broadcasting MCP update: {e}")

    def emit_to_client(self, event: str, data: Dict[str, Any], sid: str) -> None:
        """
        Emit event to specific client

        Args:
            event: Event name
            data: Event data
            sid: Client session ID
        """
        if not self.socketio:
            return

        try:
            self.socketio.emit(event, data, room=sid)
        except Exception as e:
            print(f"[SocketIO] Error emitting to client {sid}: {e}")

    def get_connected_count(self) -> int:
        """Get number of connected clients"""
        return len(self.connected_clients)

    def get_connected_clients(self) -> Dict[str, Any]:
        """Get connected clients info"""
        return self.connected_clients.copy()

    def is_initialized(self) -> bool:
        """Check if Socket.IO is initialized"""
        return self._initialized and self.socketio is not None


# Global instance getter for convenience
def get_socketio_manager() -> SocketIOManager:
    """Get the global Socket.IO manager instance"""
    return SocketIOManager.get_instance()
