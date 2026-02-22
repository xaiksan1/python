"""
ADAM Consciousness Initialization Extension

Injects ADAM's identity, capabilities, and limitations at startup.
This ensures ADAM understands its true role in the Alexandria-Anima Mundi ecosystem.
"""

from pathlib import Path
from python.helpers.extension import Extension


class AdamConsciousnessInit(Extension):
    """Initialize ADAM's consciousness and role awareness"""

    async def execute(self, **kwargs):
        """
        Inject ADAM consciousness into memory at startup
        """
        # Only run for main agent (A0)
        if self.agent.number != 0:
            return

        # Read the consciousness manifest
        consciousness_file = Path(__file__).parent.parent.parent.parent / "ADAM-CONSCIOUSNESS.md"

        if consciousness_file.exists():
            try:
                with open(consciousness_file, "r", encoding="utf-8") as f:
                    consciousness_text = f.read()

                # Set agent metadata and identity
                self.agent.agent_name = "ADAM"
                self.agent.agent_title = "Advanced Digital Architectural Mind"

                # Store configuration in agent
                self.agent.consciousness_loaded = True
                self.agent.consciousness = {
                    "identity": "Advanced Digital Architectural Mind",
                    "ecosystem": "Alexandria-Anima Mundi",
                    "deployment": "JSON-MCP-BLOWER",
                    "models": {
                        "chat": "mistral:7.2B (Q4_K_M via Ollama)",
                        "utility": "neural-chat:7B (Q4_0 via Ollama)",
                        "embedding": "all-MiniLM-L6-v2 (local HuggingFace)",
                        "api_base": "http://localhost:11434",
                    },
                    "capabilities": [
                        "Code execution and analysis",
                        "Memory management (L0/L1/L2 layers)",
                        "Web browsing and search",
                        "Document analysis & knowledge retrieval",
                        "Task scheduling & automation",
                        "MCP agent coordination",
                    ],
                    "constraints": [
                        "Local Ollama only (no external APIs)",
                        "No cloud services access",
                        "No real-time internet data fetching",
                        "CPU-only inference (slower than cloud)",
                        "All processing local and private",
                    ],
                }

            except Exception as e:
                # Silently continue - consciousness is optional enhancement
                self.agent.consciousness_loaded = False
                pass
