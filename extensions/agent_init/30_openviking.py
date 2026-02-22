# Copyright (c) 2026 Alexandria Ecosystem
# SPDX-License-Identifier: Apache-2.0
"""
OpenViking Integration Extension for ADAM.
Automatically initializes Viking context management for each agent.

Extension Point: agent_init
Lifecycle: Runs when agent is initialized

This extension:
1. Creates Viking context manager for agent
2. Migrates existing memory to Viking filesystem
3. Sets up hierarchical retrieval system
4. Prepares for Level 6 cross-agent discovery
"""

import logging
from typing import Optional

from python.helpers.extension import Extension
from python.viking_context_manager import create_context_manager

logger = logging.getLogger(__name__)


class OpenVikingExtension(Extension):
    """
    Initialize OpenViking context management for ADAM agents.

    Automatically integrates Viking's hierarchical context system with ADAM's
    agent architecture, replacing flat memory with structured knowledge graphs.
    """

    async def execute(self, **kwargs):
        """
        Initialize Viking context for this agent.

        Sets:
        - agent.viking_context: VikingContextManager instance
        - agent.viking_path: viking:// URI for this agent
        - agent.context_retrieval: async context retrieval function
        """
        try:
            # Get agent instance
            agent = self.agent
            agent_number = agent.number

            logger.info(f"[OpenViking] Initializing for agent {agent_number}")

            # Create and initialize context manager
            context_manager = await create_context_manager(agent_number)

            # Attach to agent
            agent.viking_context = context_manager
            agent.viking_path = context_manager.adapter.viking_path

            # Add convenience methods to agent
            agent.store_memory = context_manager.store_memory
            agent.retrieve_memory = context_manager.retrieve_memory
            agent.store_solution = context_manager.store_solution
            agent.retrieve_solution = context_manager.retrieve_solution
            agent.discover_patterns = context_manager.discover_patterns_across_agents

            logger.info(
                f"[OpenViking] Agent {agent_number} initialized with Viking context at {agent.viking_path}"
            )

            # Log initial status
            status = await context_manager.get_context_status()
            logger.debug(f"[OpenViking] Initial status: {status}")

        except Exception as e:
            logger.error(f"[OpenViking] Failed to initialize for agent {agent.number}: {e}")
            # Don't fail agent initialization if Viking fails
            # Just log and continue
            agent.viking_context = None
            agent.viking_path = None
