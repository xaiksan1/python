"""
WebSocket Bridge for ADAM

Bridges existing ADAM state changes to WebSocket events.
Hooks into state change points to emit real-time updates to dashboard.
"""

from python.helpers.socketio_manager import get_socketio_manager
from python.api.websocket import (
    emit_log_to_dashboard,
    emit_agent_update_to_dashboard,
    emit_task_update_to_dashboard,
    emit_notification_to_dashboard,
    emit_metrics_to_dashboard
)
from agent import AgentContext
from python.helpers.task_scheduler import TaskScheduler
import threading
from datetime import datetime
from typing import Dict, Any, Optional
import psutil
import os


class WebSocketBridge:
    """
    Bridges ADAM state changes to WebSocket events.

    Responsible for:
    - Hooking into state change points
    - Emitting corresponding WebSocket events
    - Managing incremental updates (preventing duplicate broadcasts)
    - Handling metrics collection and broadcasting
    """

    _instance: Optional['WebSocketBridge'] = None
    _lock = threading.Lock()

    def __init__(self):
        self._enabled = True
        self._last_log_indices: Dict[str, int] = {}
        self._last_task_state: Dict[str, str] = {}
        self._metrics_thread: Optional[threading.Thread] = None

    @classmethod
    def get_instance(cls) -> 'WebSocketBridge':
        """Get or create singleton instance"""
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance

    def initialize(self) -> None:
        """Initialize the WebSocket bridge"""
        print("[WebSocketBridge] Initializing...")

        # Start metrics collection thread
        self._start_metrics_thread()

        print("[WebSocketBridge] Initialized successfully")

    def _start_metrics_thread(self) -> None:
        """Start background thread for metrics collection"""
        def collect_metrics():
            import time

            while self._enabled:
                try:
                    # Collect system metrics every 5 seconds
                    metrics = self._collect_system_metrics()
                    emit_metrics_to_dashboard(metrics)
                    time.sleep(5)
                except Exception as e:
                    print(f"[WebSocketBridge] Error collecting metrics: {e}")
                    time.sleep(5)

        self._metrics_thread = threading.Thread(target=collect_metrics, daemon=True)
        self._metrics_thread.start()

    def _collect_system_metrics(self) -> Dict[str, Any]:
        """
        Collect current system metrics

        Returns:
            Dict with CPU, memory, process info
        """
        try:
            process = psutil.Process(os.getpid())

            return {
                'timestamp': datetime.now().isoformat(),
                'cpu_percent': psutil.cpu_percent(interval=0.1),
                'memory_percent': process.memory_percent(),
                'memory_mb': process.memory_info().rss / 1024 / 1024,
                'num_threads': process.num_threads(),
                'num_fds': process.num_fds() if hasattr(process, 'num_fds') else None,  # Unix only
                'system_memory_percent': psutil.virtual_memory().percent,
                'connected_clients': get_socketio_manager().get_connected_count()
            }
        except Exception as e:
            print(f"[WebSocketBridge] Error collecting metrics: {e}")
            return {
                'timestamp': datetime.now().isoformat(),
                'error': str(e)
            }

    # ============ HOOK METHODS FOR STATE CHANGES ============

    def on_log_entry(self, log_entry: Dict[str, Any], context_id: str = '') -> None:
        """
        Hook called when a new log entry is created

        Should be called from python/helpers/log.py when log is added

        Args:
            log_entry: Serialized log entry dict
            context_id: Context ID associated with log
        """
        if not self._enabled:
            return

        try:
            # Emit to WebSocket
            emit_log_to_dashboard(log_entry, context_id)
        except Exception as e:
            print(f"[WebSocketBridge] Error emitting log: {e}")

    def on_agent_context_created(self, agent_context: Any) -> None:
        """
        Hook called when an agent context is created

        Args:
            agent_context: AgentContext instance
        """
        if not self._enabled:
            return

        try:
            serialized = agent_context.serialize()
            emit_agent_update_to_dashboard(serialized)
        except Exception as e:
            print(f"[WebSocketBridge] Error emitting agent created: {e}")

    def on_agent_context_updated(self, agent_context: Any) -> None:
        """
        Hook called when an agent context is updated (status, etc)

        Args:
            agent_context: AgentContext instance
        """
        if not self._enabled:
            return

        try:
            serialized = agent_context.serialize()
            emit_agent_update_to_dashboard(serialized)
        except Exception as e:
            print(f"[WebSocketBridge] Error emitting agent update: {e}")

    def on_agent_paused(self, agent_context: Any) -> None:
        """Hook called when agent is paused"""
        if not self._enabled:
            return

        try:
            serialized = agent_context.serialize()
            emit_agent_update_to_dashboard(serialized)
        except Exception as e:
            print(f"[WebSocketBridge] Error emitting agent paused: {e}")

    def on_task_created(self, task: Any) -> None:
        """
        Hook called when a task is created

        Args:
            task: Task object from scheduler
        """
        if not self._enabled:
            return

        try:
            scheduler = TaskScheduler.get()
            task_data = scheduler.serialize_task(task.uuid)
            if task_data:
                emit_task_update_to_dashboard(task_data)
        except Exception as e:
            print(f"[WebSocketBridge] Error emitting task created: {e}")

    def on_task_updated(self, task: Any) -> None:
        """
        Hook called when a task is updated (state changed, etc)

        Args:
            task: Task object from scheduler
        """
        if not self._enabled:
            return

        try:
            scheduler = TaskScheduler.get()
            task_data = scheduler.serialize_task(task.uuid)
            if task_data:
                emit_task_update_to_dashboard(task_data)
        except Exception as e:
            print(f"[WebSocketBridge] Error emitting task updated: {e}")

    def on_notification_created(self, notification: Any) -> None:
        """
        Hook called when a notification is created

        Args:
            notification: NotificationItem instance
        """
        if not self._enabled:
            return

        try:
            serialized = notification.output()
            emit_notification_to_dashboard(serialized)
        except Exception as e:
            print(f"[WebSocketBridge] Error emitting notification: {e}")

    def broadcast_full_agent_update(self) -> None:
        """Broadcast full agent list to all connected clients"""
        if not self._enabled:
            return

        try:
            contexts = list(AgentContext._contexts.values())
            for ctx in contexts:
                if ctx.type.value != 'background':
                    serialized = ctx.serialize()
                    emit_agent_update_to_dashboard(serialized)
        except Exception as e:
            print(f"[WebSocketBridge] Error broadcasting agents: {e}")

    def broadcast_full_task_update(self) -> None:
        """Broadcast full task list to all connected clients"""
        if not self._enabled:
            return

        try:
            scheduler = TaskScheduler.get()
            tasks = scheduler.get_all_tasks()
            for task in tasks:
                task_data = scheduler.serialize_task(task.uuid)
                if task_data:
                    emit_task_update_to_dashboard(task_data)
        except Exception as e:
            print(f"[WebSocketBridge] Error broadcasting tasks: {e}")

    def enable(self) -> None:
        """Enable WebSocket bridge"""
        self._enabled = True
        print("[WebSocketBridge] Enabled")

    def disable(self) -> None:
        """Disable WebSocket bridge"""
        self._enabled = False
        print("[WebSocketBridge] Disabled")

    def is_enabled(self) -> bool:
        """Check if bridge is enabled"""
        return self._enabled

    def shutdown(self) -> None:
        """Shutdown the bridge"""
        self._enabled = False
        print("[WebSocketBridge] Shutdown")


# Global instance getter
def get_websocket_bridge() -> WebSocketBridge:
    """Get the global WebSocket bridge instance"""
    return WebSocketBridge.get_instance()


# ============ HELPER FUNCTIONS FOR INTEGRATION ============

def init_websocket_bridge() -> None:
    """Initialize the WebSocket bridge"""
    bridge = get_websocket_bridge()
    bridge.initialize()


def hook_log_entry(log_entry: Dict[str, Any], context_id: str = '') -> None:
    """
    Hook to call when log entry is created

    Example usage in log.py:
        from python.api.websocket_bridge import hook_log_entry
        hook_log_entry(log_item.output(), context.id)
    """
    bridge = get_websocket_bridge()
    if bridge.is_enabled():
        bridge.on_log_entry(log_entry, context_id)


def hook_agent_update(agent_context) -> None:
    """
    Hook to call when agent context is updated

    Example usage in agent.py:
        from python.api.websocket_bridge import hook_agent_update
        hook_agent_update(self)
    """
    bridge = get_websocket_bridge()
    if bridge.is_enabled():
        bridge.on_agent_context_updated(agent_context)


def hook_task_update(task) -> None:
    """
    Hook to call when task state changes

    Example usage in task_scheduler.py:
        from python.api.websocket_bridge import hook_task_update
        hook_task_update(task)
    """
    bridge = get_websocket_bridge()
    if bridge.is_enabled():
        bridge.on_task_updated(task)


def hook_notification_created(notification) -> None:
    """
    Hook to call when notification is created

    Example usage in notification.py:
        from python.api.websocket_bridge import hook_notification_created
        hook_notification_created(notification)
    """
    bridge = get_websocket_bridge()
    if bridge.is_enabled():
        bridge.on_notification_created(notification)
