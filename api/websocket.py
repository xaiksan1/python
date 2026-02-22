"""
WebSocket Event Handlers for ADAM Dashboard

Handles Socket.IO connection lifecycle and event requests from the frontend dashboard.
"""

from flask_socketio import disconnect, emit, join_room, leave_room
from python.helpers.socketio_manager import get_socketio_manager
from agent import AgentContext
from python.helpers.task_scheduler import TaskScheduler
from python.helpers.print_style import PrintStyle
import json
from datetime import datetime


def register_websocket_handlers(socketio) -> None:
    """
    Register all Socket.IO event handlers

    Args:
        socketio: Flask-SocketIO instance
    """

    @socketio.on('connect')
    def handle_connect(sid=None, environ=None):
        """Handle client connection"""
        print(f"[WebSocket] Client {sid} connected")
        manager = get_socketio_manager()
        emit('status', {
            'message': 'Connected to ADAM Backend',
            'timestamp': datetime.now().isoformat(),
            'connected_clients': manager.get_connected_count()
        })

    @socketio.on('disconnect')
    def handle_disconnect(sid=None):
        """Handle client disconnection"""
        print(f"[WebSocket] Client {sid} disconnected")
        manager = get_socketio_manager()
        emit('status', {
            'message': 'Disconnected from ADAM Backend',
            'connected_clients': manager.get_connected_count()
        })

    @socketio.on('subscribe_logs')
    def handle_subscribe_logs(data):
        """
        Subscribe to log stream

        Args:
            data: {
                'context_id': str,
                'filters': {
                    'type': str (optional),
                    'agent_number': int (optional)
                }
            }
        """
        context_id = data.get('context_id', '')
        filters = data.get('filters', {})
        room = f"logs_{context_id}"

        join_room(room)

        emit('status', {
            'message': f'Subscribed to logs for context {context_id}',
            'room': room,
            'filters': filters
        })

        print(f"[WebSocket] Subscribed to {room} with filters {filters}")

    @socketio.on('unsubscribe_logs')
    def handle_unsubscribe_logs(data):
        """Unsubscribe from log stream"""
        context_id = data.get('context_id', '')
        room = f"logs_{context_id}"

        leave_room(room)

        emit('status', {
            'message': f'Unsubscribed from logs',
            'room': room
        })

        print(f"[WebSocket] Unsubscribed from {room}")

    @socketio.on('subscribe_agents')
    def handle_subscribe_agents(data):
        """Subscribe to agent updates"""
        room = "agents"
        join_room(room)

        emit('status', {
            'message': 'Subscribed to agent updates',
            'room': room
        })

        # Send current agent state snapshot
        try:
            contexts = list(AgentContext._contexts.values())
            agent_data = [ctx.serialize() for ctx in contexts if ctx.type.value != 'background']

            emit('agents_snapshot', {
                'agents': agent_data,
                'count': len(agent_data),
                'timestamp': datetime.now().isoformat()
            })
        except Exception as e:
            print(f"[WebSocket] Error sending agent snapshot: {e}")

        print(f"[WebSocket] Subscribed to agents room")

    @socketio.on('subscribe_tasks')
    def handle_subscribe_tasks(data):
        """Subscribe to task updates"""
        room = "tasks"
        join_room(room)

        emit('status', {
            'message': 'Subscribed to task updates',
            'room': room
        })

        # Send current task state snapshot
        try:
            scheduler = TaskScheduler.get()
            tasks = scheduler.get_all_tasks()
            task_data = [scheduler.serialize_task(task.uuid) for task in tasks]

            emit('tasks_snapshot', {
                'tasks': task_data,
                'count': len(task_data),
                'timestamp': datetime.now().isoformat()
            })
        except Exception as e:
            print(f"[WebSocket] Error sending task snapshot: {e}")

        print(f"[WebSocket] Subscribed to tasks room")

    @socketio.on('subscribe_metrics')
    def handle_subscribe_metrics(data):
        """Subscribe to system metrics updates"""
        room = "metrics"
        join_room(room)

        emit('status', {
            'message': 'Subscribed to metrics updates',
            'room': room
        })

        print(f"[WebSocket] Subscribed to metrics room")

    @socketio.on('subscribe_notifications')
    def handle_subscribe_notifications(data):
        """Subscribe to notifications/toasts"""
        room = "notifications"
        join_room(room)

        emit('status', {
            'message': 'Subscribed to notifications',
            'room': room
        })

        # Send notification history
        try:
            notification_manager = AgentContext.get_notification_manager()
            notifications = [n.output() for n in notification_manager.items]

            emit('notifications_history', {
                'notifications': notifications,
                'count': len(notifications),
                'timestamp': datetime.now().isoformat()
            })
        except Exception as e:
            print(f"[WebSocket] Error sending notification history: {e}")

        print(f"[WebSocket] Subscribed to notifications room")

    @socketio.on('request_snapshot')
    def handle_request_snapshot(data):
        """
        Request full state snapshot from backend

        Args:
            data: {
                'include': ['agents', 'tasks', 'logs', 'metrics', 'notifications', 'consciousness']
            }
        """
        include = data.get('include', ['agents', 'tasks', 'logs', 'metrics', 'notifications'])

        snapshot = {
            'timestamp': datetime.now().isoformat(),
            'requested_items': include
        }

        try:
            # Agents
            if 'agents' in include:
                contexts = list(AgentContext._contexts.values())
                snapshot['agents'] = [ctx.serialize() for ctx in contexts if ctx.type.value != 'background']

            # Tasks
            if 'tasks' in include:
                scheduler = TaskScheduler.get()
                tasks = scheduler.get_all_tasks()
                snapshot['tasks'] = [scheduler.serialize_task(task.uuid) for task in tasks]

            # Logs (recent)
            if 'logs' in include:
                context = AgentContext.get_or_create("")
                logs = context.log.output(start=0)  # Get last logs
                snapshot['logs'] = logs

            # Notifications
            if 'notifications' in include:
                notification_manager = AgentContext.get_notification_manager()
                snapshot['notifications'] = [n.output() for n in notification_manager.items]

            # Consciousness state
            if 'consciousness' in include:
                from python.helpers.files import read_file
                try:
                    consciousness = read_file('digital-twin-data/consciousness_state.json')
                    snapshot['consciousness'] = json.loads(consciousness) if isinstance(consciousness, str) else consciousness
                except Exception:
                    snapshot['consciousness'] = None

            emit('snapshot', snapshot)
            print(f"[WebSocket] Sent snapshot with items: {include}")

        except Exception as e:
            print(f"[WebSocket] Error sending snapshot: {e}")
            emit('error', {
                'message': 'Failed to generate snapshot',
                'error': str(e)
            })

    @socketio.on('request_logs')
    def handle_request_logs(data):
        """
        Request logs for specific context

        Args:
            data: {
                'context_id': str,
                'from': int (log index to start from),
                'limit': int (max logs to return)
            }
        """
        context_id = data.get('context_id', '')
        from_no = data.get('from', 0)
        limit = data.get('limit', 100)

        try:
            context = AgentContext.get_or_create(context_id)
            logs = context.log.output(start=from_no)

            # Limit results
            logs = logs[:limit]

            emit('logs', {
                'context_id': context_id,
                'logs': logs,
                'from': from_no,
                'count': len(logs),
                'total': len(context.log.logs),
                'timestamp': datetime.now().isoformat()
            })

            print(f"[WebSocket] Sent logs for context {context_id}: {len(logs)} entries")

        except Exception as e:
            print(f"[WebSocket] Error sending logs: {e}")
            emit('error', {
                'message': 'Failed to fetch logs',
                'error': str(e)
            })

    @socketio.on('ping')
    def handle_ping(data):
        """
        Health check ping - responds with pong

        Args:
            data: Optional data from client
        """
        emit('pong', {
            'timestamp': datetime.now().isoformat(),
            'echo': data
        })

    @socketio.on_error_default
    def default_error_handler(e):
        """Handle WebSocket errors"""
        print(f"[WebSocket] Error: {e}")
        emit('error', {
            'message': 'WebSocket error',
            'error': str(e),
            'timestamp': datetime.now().isoformat()
        })


def emit_log_to_dashboard(log_entry_dict: dict, context_id: str = '') -> None:
    """
    Helper function to emit log entry to dashboard via WebSocket

    Args:
        log_entry_dict: Serialized log entry
        context_id: Context ID (broadcasts to specific room)
    """
    manager = get_socketio_manager()
    if manager.is_initialized():
        room = f"logs_{context_id}" if context_id else None
        manager.broadcast_log(log_entry_dict, to_room=room)


def emit_agent_update_to_dashboard(agent_context_dict: dict) -> None:
    """
    Helper function to emit agent update to dashboard

    Args:
        agent_context_dict: Serialized agent context
    """
    manager = get_socketio_manager()
    if manager.is_initialized():
        manager.broadcast_agent_update(agent_context_dict, to_room="agents")


def emit_task_update_to_dashboard(task_dict: dict) -> None:
    """
    Helper function to emit task update to dashboard

    Args:
        task_dict: Serialized task
    """
    manager = get_socketio_manager()
    if manager.is_initialized():
        manager.broadcast_task_update(task_dict, to_room="tasks")


def emit_notification_to_dashboard(notification_dict: dict) -> None:
    """
    Helper function to emit notification to dashboard

    Args:
        notification_dict: Serialized notification
    """
    manager = get_socketio_manager()
    if manager.is_initialized():
        manager.broadcast_notification(notification_dict, to_room="notifications")


def emit_metrics_to_dashboard(metrics_dict: dict) -> None:
    """
    Helper function to emit metrics to dashboard

    Args:
        metrics_dict: Metrics data {cpu: %, memory: %, tokens: int, ...}
    """
    manager = get_socketio_manager()
    if manager.is_initialized():
        manager.broadcast_metrics(metrics_dict, to_room="metrics")
