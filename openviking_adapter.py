# Copyright (c) 2026 Alexandria Ecosystem
# SPDX-License-Identifier: Apache-2.0
"""
OpenViking Adapter for ADAM.
Bridges ADAM agent architecture with OpenViking's context management system.
Integrated with Envii for environment management.
"""

import os
import json
import logging
from typing import Optional, Dict, Any, List
from pathlib import Path
from datetime import datetime

try:
    from openviking import SyncOpenViking, AsyncOpenViking
except ImportError:
    raise ImportError(
        "OpenViking not installed. Run: pip install openviking "
        "(in /home/ichigo/alexandria/ADAM/OpenViking)"
    )

logger = logging.getLogger(__name__)


class OpenVikingAdapter:
    """
    Adapter between ADAM agents and OpenViking context management.

    Maps ADAM's hierarchical agent system to OpenViking's virtual filesystem (viking://)

    Architecture:
    ┌─ ADAM Agent 0 ────────────────────────→ viking://agents/agent-0/
    │  ├─ memory/      ────────────────────→ ├─ memories/
    │  ├─ tools/       ────────────────────→ ├─ skills/
    │  └─ knowledge/   ────────────────────→ └─ resources/
    │
    └─ ADAM Agent {1..32} ──────────────────→ viking://agents/agent-{1..32}/
       ├─ memory/      ────────────────────→ ├─ memories/
       ├─ tools/       ────────────────────→ ├─ skills/
       └─ solutions/   ────────────────────→ └─ solutions/

    Level 5 → Level 6 Preparation:
    - Currently manages 32 agents
    - Ready to scale to 32k+ agents via cross-agent retrieval
    """

    def __init__(self, agent_number: int = 0):
        """
        Initialize OpenViking adapter for an ADAM agent.

        Args:
            agent_number: ADAM agent number (0 = primary, 1-32+ = subordinates)
        """
        self.agent_number = agent_number
        self.viking_path = self._compute_viking_path(agent_number)
        self.client: Optional[SyncOpenViking] = None
        self.async_client: Optional[AsyncOpenViking] = None
        self._initialized = False

    def _compute_viking_path(self, agent_number: int) -> str:
        """Compute viking:// URI for agent."""
        return f"viking://agents/agent-{agent_number}"

    async def initialize_async(self) -> None:
        """Initialize OpenViking async client (preferred for ADAM)."""
        try:
            self.async_client = AsyncOpenViking(
                storage_type=os.getenv("OPENVIKING_STORAGE_TYPE", "local"),
                model_name=os.getenv("OPENVIKING_EMBEDDING_MODEL", "all-MiniLM-L6-v2"),
                log_level=os.getenv("OPENVIKING_LOG_LEVEL", "INFO"),
            )
            await self.async_client.initialize()

            # Ensure agent directory exists
            await self.async_client.mkdir(f"{self.viking_path}/memories")
            await self.async_client.mkdir(f"{self.viking_path}/skills")
            await self.async_client.mkdir(f"{self.viking_path}/resources")

            self._initialized = True
            logger.info(f"OpenViking initialized for agent {self.agent_number} at {self.viking_path}")
        except Exception as e:
            logger.error(f"Failed to initialize OpenViking: {e}")
            raise

    def initialize_sync(self) -> None:
        """Initialize OpenViking sync client (fallback)."""
        try:
            self.client = SyncOpenViking(
                storage_type=os.getenv("OPENVIKING_STORAGE_TYPE", "local"),
                model_name=os.getenv("OPENVIKING_EMBEDDING_MODEL", "all-MiniLM-L6-v2"),
                log_level=os.getenv("OPENVIKING_LOG_LEVEL", "INFO"),
            )
            self.client.initialize()

            # Ensure agent directory exists
            self.client.mkdir(f"{self.viking_path}/memories")
            self.client.mkdir(f"{self.viking_path}/skills")
            self.client.mkdir(f"{self.viking_path}/resources")

            self._initialized = True
            logger.info(f"OpenViking (sync) initialized for agent {self.agent_number}")
        except Exception as e:
            logger.error(f"Failed to initialize OpenViking (sync): {e}")
            raise

    # ============================================================================
    # MEMORY MANAGEMENT (3-Level Context System)
    # ============================================================================

    async def store_memory_async(
        self,
        content: str,
        context_level: str = "short_term",
        tags: Optional[List[str]] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> str:
        """
        Store memory/context with automatic 3-level organization.

        Context Levels:
        - immediate: <500 tokens, urgent/current task
        - short_term: 500-5000 tokens, session/recent context
        - long_term: 5000+ tokens, historical knowledge

        Args:
            content: Memory content to store
            context_level: Level for organization
            tags: Optional tags for retrieval
            metadata: Optional metadata dict

        Returns:
            URI of stored memory
        """
        if not self._initialized:
            await self.initialize_async()

        # Determine level directory
        level_map = {
            "immediate": "L0",
            "short_term": "L1",
            "long_term": "L2",
        }
        level_dir = level_map.get(context_level, "L1")

        # Create memory entry with timestamp
        timestamp = datetime.now().isoformat()
        memory_name = f"memory-{timestamp.replace(':', '-')}"
        memory_uri = f"{self.viking_path}/memories/{level_dir}/{memory_name}"

        # Prepare metadata
        full_metadata = metadata or {}
        full_metadata.update({
            "agent": self.agent_number,
            "level": context_level,
            "timestamp": timestamp,
            "tags": tags or [],
        })

        # Store in OpenViking
        await self.async_client.add_resource(
            path=memory_uri,
            target=content,
            reason=f"Agent {self.agent_number} memory storage",
            instruction=f"Context level: {context_level}",
        )

        logger.debug(f"Stored memory at {memory_uri} (level: {context_level})")
        return memory_uri

    async def retrieve_agent_context_async(
        self,
        query: str,
        limit: int = 10,
        context_level: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Retrieve relevant context for agent.

        Uses OpenViking's hierarchical retrieval for precise context.

        Args:
            query: Search query
            limit: Max results
            context_level: Filter by level (None = all)

        Returns:
            List of relevant context entries
        """
        if not self._initialized:
            await self.initialize_async()

        # Build target URI
        target_uri = f"{self.viking_path}/memories"
        if context_level:
            level_map = {
                "immediate": "L0",
                "short_term": "L1",
                "long_term": "L2",
            }
            target_uri += f"/{level_map.get(context_level, 'L1')}"

        # Perform hierarchical search
        results = await self.async_client.search(
            query=query,
            target_uri=target_uri,
            limit=limit,
        )

        return results

    async def cross_agent_retrieval_async(
        self,
        query: str,
        limit: int = 5,
        max_agents: int = 32,
    ) -> Dict[int, List[Dict[str, Any]]]:
        """
        Cross-agent context retrieval (Level 6 preparation).

        Searches across multiple agents to find solutions/patterns.
        Used for swarm intelligence in Level 6 (32k+ agents).

        Args:
            query: Search query
            limit: Results per agent
            max_agents: Max agents to search

        Returns:
            Dict mapping agent_number to results
        """
        if not self._initialized:
            await self.initialize_async()

        results = {}

        # Search across all agents
        for agent_num in range(min(max_agents, 33)):  # 0-32
            agent_path = f"viking://agents/agent-{agent_num}/solutions"
            try:
                agent_results = await self.async_client.search(
                    query=query,
                    target_uri=agent_path,
                    limit=limit,
                )
                if agent_results:
                    results[agent_num] = agent_results
            except Exception as e:
                logger.debug(f"Cross-agent search failed for agent {agent_num}: {e}")

        logger.info(f"Cross-agent retrieval found results from {len(results)} agents")
        return results

    # ============================================================================
    # SKILL MANAGEMENT
    # ============================================================================

    async def add_skill_async(
        self,
        skill_name: str,
        skill_definition: Dict[str, Any],
    ) -> str:
        """
        Add tool/skill to agent's skill library.

        Args:
            skill_name: Name of skill
            skill_definition: Skill definition dict

        Returns:
            URI of added skill
        """
        if not self._initialized:
            await self.initialize_async()

        skill_uri = f"{self.viking_path}/skills/{skill_name}"

        await self.async_client.add_skill(
            data={
                "name": skill_name,
                "uri": skill_uri,
                "agent": self.agent_number,
                **skill_definition,
            }
        )

        logger.info(f"Added skill {skill_name} to agent {self.agent_number}")
        return skill_uri

    async def list_skills_async(self) -> List[str]:
        """List all skills for this agent."""
        if not self._initialized:
            await self.initialize_async()

        skills_dir = f"{self.viking_path}/skills"
        results = await self.async_client.ls(skills_dir, simple=True)
        return results

    # ============================================================================
    # RESOURCE MANAGEMENT
    # ============================================================================

    async def add_resource_async(
        self,
        resource_path: str,
        resource_target: str,
        reason: str = "",
    ) -> str:
        """
        Add external resource (knowledge, tools, data).

        Args:
            resource_path: Path within resources/
            resource_target: Target location/URL
            reason: Reason for resource

        Returns:
            URI of resource
        """
        if not self._initialized:
            await self.initialize_async()

        resource_uri = f"{self.viking_path}/resources/{resource_path}"

        await self.async_client.add_resource(
            path=resource_uri,
            target=resource_target,
            reason=reason or f"Resource for agent {self.agent_number}",
        )

        logger.info(f"Added resource {resource_path}")
        return resource_uri

    # ============================================================================
    # SOLUTION POOLING (Level 6 Feature)
    # ============================================================================

    async def save_solution_async(
        self,
        task_type: str,
        solution: str,
        effectiveness: float = 1.0,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> str:
        """
        Save successful solution for future agents (Level 6).

        When Level 6 scales to 32k+ agents, they can retrieve successful
        solutions from previous agents via cross_agent_retrieval_async().

        Args:
            task_type: Type of task solved
            solution: Solution details
            effectiveness: Success rate (0-1)
            metadata: Additional metadata

        Returns:
            URI of solution
        """
        if not self._initialized:
            await self.initialize_async()

        timestamp = datetime.now().isoformat()
        solution_name = f"{task_type}-{timestamp.replace(':', '-')}"
        solution_uri = f"{self.viking_path}/solutions/{solution_name}"

        solution_data = {
            "task_type": task_type,
            "solution": solution,
            "effectiveness": effectiveness,
            "agent": self.agent_number,
            "timestamp": timestamp,
            **(metadata or {}),
        }

        await self.async_client.add_resource(
            path=solution_uri,
            target=json.dumps(solution_data),
            reason=f"Solution for {task_type} (effectiveness: {effectiveness})",
        )

        logger.info(f"Saved solution {task_type} at {solution_uri}")
        return solution_uri

    # ============================================================================
    # RELATIONSHIP MANAGEMENT
    # ============================================================================

    async def link_contexts_async(
        self,
        from_uri: str,
        to_uris: List[str],
        reason: str = "",
    ) -> None:
        """
        Create relationships between context entries.

        Helps with knowledge graph construction for better retrieval.

        Args:
            from_uri: Source URI
            to_uris: Target URIs
            reason: Relationship reason
        """
        if not self._initialized:
            await self.initialize_async()

        await self.async_client.link(
            from_uri=from_uri,
            uris=to_uris,
            reason=reason,
        )

        logger.debug(f"Linked {len(to_uris)} contexts from {from_uri}")

    # ============================================================================
    # CLEANUP
    # ============================================================================

    async def close_async(self) -> None:
        """Close OpenViking connection and cleanup."""
        if self.async_client and self._initialized:
            await self.async_client.close()
            self._initialized = False
            logger.info(f"Closed OpenViking connection for agent {self.agent_number}")

    def close_sync(self) -> None:
        """Close sync connection."""
        if self.client and self._initialized:
            self.client.close()
            self._initialized = False
            logger.info(f"Closed OpenViking sync connection for agent {self.agent_number}")

    # ============================================================================
    # UTILITY METHODS
    # ============================================================================

    async def get_status_async(self) -> Dict[str, Any]:
        """Get OpenViking and agent context status."""
        if not self._initialized:
            await self.initialize_async()

        status = self.async_client.get_status()

        return {
            "agent": self.agent_number,
            "viking_path": self.viking_path,
            "openviking_status": status,
            "initialized": self._initialized,
        }

    @staticmethod
    def get_config_from_env() -> Dict[str, str]:
        """
        Get OpenViking configuration from environment (via Envii).

        Expected environment variables (managed by Envii):
        - OPENVIKING_STORAGE_TYPE: local | postgresql | volcengine
        - OPENVIKING_EMBEDDING_MODEL: embedding model name
        - OPENVIKING_LOG_LEVEL: DEBUG | INFO | WARNING | ERROR
        - OPENVIKING_DB_URL: database URL (if using remote storage)

        Returns:
            Dict of config from environment
        """
        return {
            "storage_type": os.getenv("OPENVIKING_STORAGE_TYPE", "local"),
            "embedding_model": os.getenv("OPENVIKING_EMBEDDING_MODEL", "all-MiniLM-L6-v2"),
            "log_level": os.getenv("OPENVIKING_LOG_LEVEL", "INFO"),
            "db_url": os.getenv("OPENVIKING_DB_URL", ""),
        }


# Convenience function for ADAM agent initialization
async def create_agent_viking_context(agent_number: int) -> OpenVikingAdapter:
    """
    Factory function to create and initialize Viking context for an agent.

    Usage:
        context = await create_agent_viking_context(agent_number=5)
        await context.store_memory_async("Important memory", level="short_term")
    """
    adapter = OpenVikingAdapter(agent_number)
    await adapter.initialize_async()
    return adapter
