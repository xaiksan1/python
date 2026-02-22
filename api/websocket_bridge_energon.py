"""
Phase 8 WebSocket Bridge for Energon Suture Implementation

Handles real-time telemetry streaming for the 4x8 grid (32 bornes) and
bidirectional control between the 3N3R60N Suture Dashboard and ADAM backend.

Port: 8083
Protocol: Socket.IO
Target: <100ms latency, 100% metric delivery
"""

import os
from flask import Flask, request
from flask_socketio import SocketIO, emit, join_room, leave_room, disconnect
from datetime import datetime
import asyncio
import json
import time
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, asdict
from enum import Enum

# Import ADAM core
try:
    from agent import AgentContext
    from python.helpers.socketio_manager import get_socketio_manager
    from python.helpers.print_style import PrintStyle
except ImportError:
    # Fallback for testing environment
    class PrintStyle:
        @staticmethod
        def success(msg): print(f"SUCCESS: {msg}")
        @staticmethod
        def info(msg): print(f"INFO: {msg}")
        @staticmethod
        def warning(msg): print(f"WARNING: {msg}")
        @staticmethod
        def error(msg): print(f"ERROR: {msg}")

# Configuration
API_KEY = os.getenv('ADAM_BRIDGE_API_KEY', 'alexandria-suture-2026')
ALLOWED_ORIGINS = os.getenv('ADAM_ALLOWED_ORIGINS', 'http://localhost:3000,http://localhost:3001,http://localhost:3014').split(',')
STATE_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'storage', 'bridge_state.json')

class BorneStatus(Enum):
    """Status states for 32 bornes (slots)"""
    OFFLINE = "offline"
    INITIALIZING = "initializing"
    ACTIVE = "active"
    PAUSED = "paused"
    ERROR = "error"
    CONSENSUS = "consensus"

@dataclass
class BorneTelemetry:
    """Real-time telemetry for a single borne"""
    borne_id: int  # 1-N
    agent_id: Optional[str]  # Backend agent ID
    status: BorneStatus
    cpu_percent: float
    memory_mb: float
    energon_flow: float  # kWh/hour
    consensus_state: str
    latency_ms: float
    hashrate: float
    timestamp: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            **asdict(self),
            'status': self.status.value
        }

class EnergyonBorneManager:
    """Manages agent bornes (slots) for Phase 8 Suture with dynamic expansion"""

    def __init__(self, initial_count: int = 32):
        self.bornes: Dict[int, BorneTelemetry] = {}
        self.agent_registry: Dict[int, str] = {}  # borne_id -> agent_id
        self.control_state: Dict[int, Dict[str, Any]] = {}
        self.max_bornes = initial_count
        self._initialize_bornes(initial_count)
        self._load_state()

    def _save_state(self):
        """Thermal Ratchet: Persist state to prevent regression on restart"""
        try:
            os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
            state = {
                'agent_registry': self.agent_registry,
                'control_state': self.control_state,
                'timestamp': datetime.now().isoformat()
            }
            with open(STATE_FILE, 'w') as f:
                json.dump(state, f, indent=4)
        except Exception as e:
            print(f"ERROR: Failed to save bridge state: {e}")

    def _load_state(self):
        """Thermal Ratchet: Load persisted state"""
        if not os.path.exists(STATE_FILE):
            return
        try:
            with open(STATE_FILE, 'r') as f:
                state = json.load(f)
            
            # Restore agent registry
            saved_registry = state.get('agent_registry', {})
            for borne_id_str, agent_id in saved_registry.items():
                borne_id = int(borne_id_str)
                self.register_agent(borne_id, agent_id, persist=False)
            
            # Restore control state
            saved_control = state.get('control_state', {})
            for borne_id_str, control in saved_control.items():
                borne_id = int(borne_id_str)
                if borne_id in self.control_state:
                    self.control_state[borne_id].update(control)
            
            print(f"SUCCESS: Thermal Ratchet engaged. Restored {len(saved_registry)} agents.")
        except Exception as e:
            print(f"ERROR: Failed to load bridge state: {e}")

    def _initialize_bornes(self, count: int):
        """Initialize bornes (1 to count)"""
        for borne_id in range(1, count + 1):
            self._ensure_borne(borne_id)

    def _ensure_borne(self, borne_id: int):
        """Ensure a borne exists, create if not"""
        if borne_id not in self.bornes:
            self.bornes[borne_id] = BorneTelemetry(
                borne_id=borne_id,
                agent_id=None,
                status=BorneStatus.OFFLINE,
                cpu_percent=0.0,
                memory_mb=0.0,
                energon_flow=0.0,
                consensus_state="IDLE",
                latency_ms=0.0,
                hashrate=0.0,
                timestamp=datetime.now().isoformat()
            )
            self.control_state[borne_id] = {
                'paused': False,
                'consensus_mode': 'FULL',
                'energy_cap': 100.0
            }
            if borne_id > self.max_bornes:
                self.max_bornes = borne_id

    def register_agent(self, borne_id: int, agent_id: str, persist: bool = True) -> bool:
        """Register agent to borne slot (dynamic expansion)"""
        if borne_id < 1:
            return False
        
        self._ensure_borne(borne_id)
        
        # Ethical check: Valid agent_id format
        if not agent_id or not isinstance(agent_id, str) or len(agent_id) > 64:
            return False

        self.agent_registry[borne_id] = agent_id
        self.bornes[borne_id].agent_id = agent_id
        self.bornes[borne_id].status = BorneStatus.INITIALIZING
        
        if persist:
            self._save_state()
        return True

    def update_telemetry(self, borne_id: int, telemetry_data: Dict[str, Any]) -> bool:
        """Update telemetry for a borne"""
        if borne_id not in self.bornes:
            return False

        borne = self.bornes[borne_id]
        
        # Validation
        borne.cpu_percent = float(min(max(telemetry_data.get('cpu_percent', borne.cpu_percent), 0), 100))
        borne.memory_mb = float(max(telemetry_data.get('memory_mb', borne.memory_mb), 0))
        borne.energon_flow = float(max(telemetry_data.get('energon_flow', borne.energon_flow), 0))
        
        borne.consensus_state = str(telemetry_data.get('consensus_state', borne.consensus_state))[:32]
        borne.latency_ms = float(max(telemetry_data.get('latency_ms', borne.latency_ms), 0))
        borne.hashrate = float(max(telemetry_data.get('hashrate', borne.hashrate), 0))

        # Auto-detect status from telemetry
        if telemetry_data.get('active', False):
            if self.control_state[borne_id]['paused']:
                borne.status = BorneStatus.PAUSED
            else:
                borne.status = BorneStatus.ACTIVE

        borne.timestamp = datetime.now().isoformat()
        return True

    def get_grid_snapshot(self) -> Dict[str, Any]:
        """Get full grid snapshot"""
        return {
            'grid': [self.bornes[i].to_dict() for i in sorted(self.bornes.keys())],
            'registry': self.agent_registry,
            'connected_count': len([b for b in self.bornes.values() if b.agent_id]),
            'total_count': self.max_bornes,
            'timestamp': datetime.now().isoformat()
        }

    def set_borne_control(self, borne_id: int, control: Dict[str, Any]) -> bool:
        """Update control state for borne with validation"""
        if borne_id not in self.control_state:
            return False
            
        # Strict parameter validation
        valid_params = {}
        if 'paused' in control:
            valid_params['paused'] = bool(control['paused'])
        if 'consensus_mode' in control:
            mode = str(control['consensus_mode'])
            if mode in ['FULL', 'LIGHT', 'DELEGATED']:
                valid_params['consensus_mode'] = mode
        if 'energy_cap' in control:
            try:
                cap = float(control['energy_cap'])
                if 0 <= cap <= 1000:
                    valid_params['energy_cap'] = cap
            except (ValueError, TypeError):
                pass

        if valid_params:
            self.control_state[borne_id].update(valid_params)
            self._save_state()
            return True
        return False


# Global borne manager - Initialize with 82 if Gen 1 detected
initial_count = 32
if os.getenv('ADAM_GENERATION') == '1':
    initial_count = 82

borne_manager = EnergyonBorneManager(initial_count=initial_count)


def validate_ethical_action(action: str, params: Dict[str, Any]) -> bool:
    """3-point ethical check for Alexandria Anima Mundi"""
    if action not in ['pause', 'resume', 'adjust', 'reset', 'register']:
        PrintStyle.warning(f"[Ethics] Untransparent action blocked: {action}")
        return False
        
    if 'borne_id' in params:
        bid = params['borne_id']
        if not (1 <= bid <= 1000): # Allow expansion
            PrintStyle.warning(f"[Ethics] Illegal parameter blocked: borne_id={bid}")
            return False
            
    return True


def create_energon_app() -> tuple[Flask, SocketIO]:
    """Create Flask app with Socket.IO for Energon bridge"""
    app = Flask(__name__)
    app.config['SECRET_KEY'] = os.getenv('FLASK_SECRET_KEY', 'phase-8-energon-suture-secret')

    socketio = SocketIO(
        app,
        cors_allowed_origins=ALLOWED_ORIGINS,
        async_mode='threading',
        ping_timeout=60,
        ping_interval=25
    )

    @app.route('/')
    def index():
        """Serve a basic status page for the bridge"""
        active_count = len([b for b in borne_manager.bornes.values() if b.status in [BorneStatus.ACTIVE, BorneStatus.CONSENSUS]])
        total_count = borne_manager.max_bornes
        
        html = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <title>ADAM Suture Bridge v1.3</title>
            <style>
                body {{ font-family: monospace; background: #0a0a0a; color: #00ff00; padding: 20px; }}
                .grid {{ display: grid; grid-template-columns: repeat(10, 1fr); gap: 10px; margin-top: 20px; }}
                .borne {{ border: 1px solid #00ff00; padding: 10px; text-align: center; font-size: 10px; }}
                .ACTIVE {{ background: #004400; }}
                .NOSFERATU_ACTIVE {{ background: #440044; border-color: #ff00ff; color: #fff; }}
                .OFFLINE {{ color: #444; border-color: #444; }}
                .status-bar {{ border-bottom: 2px solid #00ff00; padding-bottom: 10px; margin-bottom: 20px; }}
                h1 {{ color: #ff00ff; }}
            </style>
            <meta http-equiv="refresh" content="5">
        </head>
        <body>
            <div class="status-bar">
                <h1>🌌 ADAM SECURE SUTURE BRIDGE</h1>
                <p>Status: ONLINE | Generation: {os.getenv('ADAM_GENERATION', '0')} | Active Slots: {active_count}/{total_count}</p>
                <p>Protocol: Socket.IO (SECURE) | Port: 8083</p>
            </div>
            <div class="grid">
        """
        
        for i in sorted(borne_manager.bornes.keys()):
            b = borne_manager.bornes[i]
            status_class = b.status.value
            if b.consensus_state == "NOSFERATU_ACTIVE":
                status_class = "NOSFERATU_ACTIVE"
            html += f'<div class="borne {status_class}">[{i}]<br>{b.agent_id or "Empty"}<br>{b.cpu_percent:.1f}%</div>'
            
        html += """
            </div>
            <p style="margin-top: 30px; color: #888;">Bridge Status Page | <a href="http://localhost:3014" style="color: #00ff00; font-weight: bold; text-decoration: none;">[ OPEN 3N3R60N DASHBOARD ]</a> | <a href="http://localhost:3000" style="color: #ff00ff; text-decoration: none;">[ OPENWEBUI ]</a></p>
        </body>
        </html>
        """
        return html

    return app, socketio


def register_energon_handlers(socketio: SocketIO) -> None:
    """Register WebSocket handlers with security & ethics enforcement"""

    @socketio.on('connect')
    def handle_connect():
        auth = request.args.get('token') or request.headers.get('X-API-Key')
        if auth != API_KEY:
            PrintStyle.error(f"[Energon] Connection blocked: Invalid API Key")
            return False
            
        PrintStyle.success(f"[Energon] Suture client {request.sid} authenticated")
        emit('status', {
            'message': 'Authenticated to Energon Suture Bridge',
            'timestamp': datetime.now().isoformat(),
            'bridge_version': '1.3-secure',
            'port': 8083
        })

    @socketio.on('subscribe_grid')
    def handle_subscribe_grid(data):
        join_room('grid')
        snapshot = borne_manager.get_grid_snapshot()
        emit('grid_snapshot', snapshot)

    @socketio.on('control_borne')
    def handle_control_borne(data):
        borne_id = data.get('borne_id')
        command = data.get('command')
        params = data.get('params', {})

        if not validate_ethical_action(command, {'borne_id': borne_id, **params}):
            emit('error', {'message': 'Ethical validation failed'})
            return

        if borne_id not in borne_manager.bornes:
            emit('error', {'message': f'Invalid borne_id: {borne_id}'})
            return

        borne = borne_manager.bornes[borne_id]
        success = False
        if command == 'pause':
            success = borne_manager.set_borne_control(borne_id, {'paused': True})
            borne.status = BorneStatus.PAUSED
        elif command == 'resume':
            success = borne_manager.set_borne_control(borne_id, {'paused': False})
            borne.status = BorneStatus.ACTIVE if borne.agent_id else BorneStatus.OFFLINE
            success = True
        elif command == 'adjust':
            success = borne_manager.set_borne_control(borne_id, params)
        elif command == 'reset':
            success = borne_manager.set_borne_control(borne_id, {'paused': False})
            borne.status = BorneStatus.INITIALIZING
            success = True

        if success:
            emit('control_ack', {'borne_id': borne_id, 'command': command, 'success': True})
        else:
            emit('error', {'message': f'Command {command} failed'})

    @socketio.on('register_agent')
    def handle_register_agent(data):
        borne_id = data.get('borne_id')
        agent_id = data.get('agent_id')
        if not validate_ethical_action('register', {'borne_id': borne_id}):
            return
        if borne_manager.register_agent(borne_id, agent_id):
            emit('register_ack', {'borne_id': borne_id, 'agent_id': agent_id, 'success': True})

    @socketio.on('telemetry_update')
    def handle_telemetry_update(data):
        borne_id = data.get('borne_id')
        if borne_id in borne_manager.bornes:
            borne_manager.update_telemetry(borne_id, data)
            socketio.emit('borne_update', borne_manager.bornes[borne_id].to_dict(), to='grid')

    @socketio.on('request_grid_snapshot')
    def handle_request_grid_snapshot(data):
        emit('grid_snapshot', borne_manager.get_grid_snapshot())

    @socketio.on('ping')
    def handle_ping(data):
        emit('pong', {'timestamp': datetime.now().isoformat()})


def _detect_bottlenecks(manager: EnergyonBorneManager) -> List[str]:
    bottlenecks = []
    active_bornes = [b for b in manager.bornes.values() if b.status == BorneStatus.ACTIVE]
    if active_bornes:
        avg_cpu = sum(b.cpu_percent for b in active_bornes) / len(active_bornes)
        if avg_cpu > 80: bottlenecks.append(f"High CPU: {avg_cpu:.1f}%")
    return bottlenecks


def _generate_recommendations(manager: EnergyonBorneManager) -> List[str]:
    recommendations = []
    connected = len([b for b in manager.bornes.values() if b.agent_id])
    if connected < manager.max_bornes: recommendations.append(f"Provision {manager.max_bornes - connected} more bornes")
    return recommendations


if __name__ == '__main__':
    app, socketio = create_energon_app()
    register_energon_handlers(socketio)
    PrintStyle.success(f"Starting SECURE Energon Suture Bridge on port 8083 (Max: {initial_count})...")
    socketio.run(app, host='0.0.0.0', port=8083, debug=False, allow_unsafe_werkzeug=True)
