# Copyright (c) 2026 Alexandria Ecosystem
# SPDX-License-Identifier: Apache-2.0
"""
Viking Context Manager for ADAM.
Hierarchical context management with 3-level organization.

Replaces flat agent memory with structured, retrievable context system
that scales from 32 agents (Level 5) to 32k+ agents (Level 6).
"""

import asyncio
import logging
from typing import Optional, Dict, Any, List
from enum import Enum
from datetime import datetime

from python.openviking_adapter import OpenVikingAdapter

logger = logging.getLogger(__name__)


class ContextLevel(Enum):
    """3-Level context hierarchy."""

    IMMEDIATE = "immediate"  # <500 tokens, current task
    SHORT_TERM = "short_term"  # 500-5000 tokens, session context
    LONG_TERM = "long_term"  # 5000+ tokens, historical knowledge


class VikingContextManager:
    """
    Manages ADAM agent memory via OpenViking's hierarchical system.

    Features:
    - Automatic 3-level context organization
    - Hierarchical retrieval (directory → semantic)
    - Cross-agent pattern discovery (Level 6)
    - Solution pooling for swarm intelligence
    - Relationship/knowledge graph management

    Architecture:
    ┌─ ADAM Memory (traditional)
    │  └─ flat JSON/text storage
    │
    └─ Viking Memory (new)
       ├─ L0: Immediate (abstracts)
       ├─ L1: Short-term (overviews)
       └─ L2: Long-term (full content)
       └─ Cross-agent retrieval (Level 6)
    """

    def __init__(self, agent_number: int = 0):
        """
        Initialize context manager for ADAM agent.

        Args:
            agent_number: ADAM agent ID
        """
        self.agent_number = agent_number
        self.adapter = OpenVikingAdapter(agent_number)
        self._memory_index: Dict[str, str] = {}  # Track URIs locally
        self._initialized = False

    async def initialize(self) -> None:
        """Initialize Viking context system."""
        try:
            await self.adapter.initialize_async()
            self._initialized = True
            logger.info(f"Viking context manager initialized for agent {self.agent_number}")
        except Exception as e:
            logger.error(f"Failed to initialize Viking context: {e}")
            raise

    # ============================================================================
    # MEMORY WRITING (Automatic 3-Level Organization)
    # ============================================================================

    async def store_memory(
        self,
        content: str,
        memory_type: str = "general",
        tags: Optional[List[str]] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> str:
        """
        Store memory with automatic level determination.

        Automatically categorizes by content size:
        - <500 tokens → L0 (Immediate)
        - 500-5000 tokens → L1 (Short-term)
        - 5000+ tokens → L2 (Long-term)

        Args:
            content: Memory content
            memory_type: Type of memory (e.g., "task", "solution", "observation")
            tags: Search tags
            metadata: Additional metadata

        Returns:
            Memory URI in Viking filesystem
        """
        if not self._initialized:
            await self.initialize()

        # Auto-determine context level
        token_estimate = len(content.split())
        if token_estimate < 500:
            level = ContextLevel.IMMEDIATE
        elif token_estimate < 5000:
            level = ContextLevel.SHORT_TERM
        else:
            level = ContextLevel.LONG_TERM

        logger.debug(f"Storing {memory_type} memory ({token_estimate} tokens) at level {level.value}")

        # Store via adapter
        uri = await self.adapter.store_memory_async(
            content=content,
            context_level=level.value,
            tags=tags,
            metadata={
                **(metadata or {}),
                "type": memory_type,
                "size_tokens": token_estimate,
            },
        )

        # Track locally
        self._memory_index[uri] = memory_type
        return uri

    async def store_task_memory(
        self,
        task_id: str,
        task_description: str,
        progress: str,
        findings: Optional[str] = None,
    ) -> str:
        """
        Store task-specific memory.

        Useful for tracking ongoing multi-step tasks with intermediary steps.

        Args:
            task_id: Unique task identifier
            task_description: What the task is
            progress: Current progress
            findings: Any discoveries

        Returns:
            Memory URI
        """
        content = f"""
Task: {task_description}
ID: {task_id}
Progress: {progress}
{f'Findings: {findings}' if findings else ''}
Timestamp: {datetime.now().isoformat()}
"""
        return await self.store_memory(
            content.strip(),
            memory_type="task",
            tags=["task", f"task-{task_id}"],
            metadata={"task_id": task_id},
        )

    async def store_solution(
        self,
        task_type: str,
        solution_description: str,
        effectiveness: float = 1.0,
        steps: Optional[List[str]] = None,
    ) -> str:
        """
        Store successful solution (for Level 6 cross-agent pooling).

        When Level 6 scales, other agents can retrieve and use these solutions.

        Args:
            task_type: Type of problem solved
            solution_description: How it was solved
            effectiveness: Success rate (0-1)
            steps: Detailed steps taken

        Returns:
            Solution URI
        """
        content = f"""
Problem Type: {task_type}
Solution: {solution_description}
Effectiveness: {effectiveness}
{f'Steps: {chr(10).join(f"  {i+1}. {s}" for i, s in enumerate(steps))}' if steps else ''}
Timestamp: {datetime.now().isoformat()}
"""
        uri = await self.store_memory(
            content.strip(),
            memory_type="solution",
            tags=["solution", f"solution-{task_type}"],
            metadata={"task_type": task_type, "effectiveness": effectiveness},
        )

        # Also save via adapter's dedicated method for Level 6 discovery
        await self.adapter.save_solution_async(
            task_type=task_type,
            solution=solution_description,
            effectiveness=effectiveness,
            metadata={"steps": steps or []},
        )

        return uri

    # ============================================================================
    # MEMORY RETRIEVAL (Hierarchical)
    # ============================================================================

    async def retrieve_memory(
        self,
        query: str,
        limit: int = 10,
        context_level: Optional[ContextLevel] = None,
    ) -> List[Dict[str, Any]]:
        """
        Retrieve memories using hierarchical search.

        Process:
        1. Lock high-score directories (context_level if specified)
        2. Refine with semantic search
        3. Return most relevant fragments

        Args:
            query: Search query
            limit: Max results
            context_level: Filter to specific level

        Returns:
            List of matching memory entries
        """
        if not self._initialized:
            await self.initialize()

        results = await self.adapter.retrieve_agent_context_async(
            query=query,
            limit=limit,
            context_level=context_level.value if context_level else None,
        )

        logger.debug(f"Retrieved {len(results)} memories for query: {query}")
        return results

    async def retrieve_immediate_context(self, query: str, limit: int = 5) -> List[Dict[str, Any]]:
        """Retrieve from L0 (immediate/current context)."""
        return await self.retrieve_memory(query, limit, ContextLevel.IMMEDIATE)

    async def retrieve_short_term_context(self, query: str, limit: int = 5) -> List[Dict[str, Any]]:
        """Retrieve from L1 (session/recent context)."""
        return await self.retrieve_memory(query, limit, ContextLevel.SHORT_TERM)

    async def retrieve_long_term_context(self, query: str, limit: int = 5) -> List[Dict[str, Any]]:
        """Retrieve from L2 (historical knowledge)."""
        return await self.retrieve_memory(query, limit, ContextLevel.LONG_TERM)

    async def retrieve_solution(self, problem_type: str, limit: int = 5) -> List[Dict[str, Any]]:
        """Retrieve solutions for a problem type."""
        return await self.retrieve_memory(
            f"solution for {problem_type}",
            limit,
            ContextLevel.LONG_TERM,
        )

    # ============================================================================
    # CROSS-AGENT INTELLIGENCE (Level 6 Preparation)
    # ============================================================================

    async def discover_patterns_across_agents(
        self,
        query: str,
        limit: int = 5,
        max_agents: int = 32,
    ) -> Dict[int, List[Dict[str, Any]]]:
        """
        Search across all agents for solutions/patterns (Level 6 feature).

        Used when:
        - Current agent can't solve problem alone
        - Need swarm intelligence
        - Discovering common patterns

        Example:
            patterns = await context.discover_patterns_across_agents(
                query="how to handle concurrent requests",
                max_agents=32
            )
            # {0: [...], 5: [...], 12: [...]}

        Args:
            query: Search query
            limit: Results per agent
            max_agents: Max agents to search

        Returns:
            Dict mapping agent_number → solutions/patterns
        """
        logger.info(f"Starting cross-agent discovery: {query}")

        results = await self.adapter.cross_agent_retrieval_async(
            query=query,
            limit=limit,
            max_agents=max_agents,
        )

        logger.info(f"Cross-agent discovery found {len(results)} agents with relevant solutions")
        return results

    async def aggregate_swarm_solutions(
        self,
        problem_description: str,
        max_agents: int = 32,
    ) -> str:
        """
        Aggregate solutions from swarm for better answer.

        Useful for complex problems that benefit from multiple perspectives.

        Args:
            problem_description: The problem to solve
            max_agents: Max agents to query

        Returns:
            Aggregated solution text
        """
        # Get solutions from multiple agents
        solutions = await self.discover_patterns_across_agents(
            query=problem_description,
            max_agents=max_agents,
        )

        # Aggregate findings
        aggregated = f"Aggregated solutions from {len(solutions)} agents:\n\n"
        for agent_num, agent_solutions in solutions.items():
            aggregated += f"\n## Agent {agent_num}:\n"
            for sol in agent_solutions:
                aggregated += f"- {sol.get('content', str(sol))}\n"

        logger.info(f"Aggregated {len(solutions)} agent solutions")
        return aggregated

    # ============================================================================
    # CONTEXT RELATIONSHIPS
    # ============================================================================

    async def link_memories(
        self,
        source_uri: str,
        target_uris: List[str],
        relationship_type: str = "related",
    ) -> None:
        """
        Create knowledge graph relationships between memories.

        Helps with:
        - Knowledge graph construction
        - Semantic connection discovery
        - Pattern identification

        Args:
            source_uri: Source memory
            target_uris: Related memory URIs
            relationship_type: Type of relationship
        """
        await self.adapter.link_contexts_async(
            from_uri=source_uri,
            to_uris=target_uris,
            reason=f"{relationship_type} relationship",
        )

        logger.debug(f"Linked {len(target_uris)} memories to {source_uri}")

    # ============================================================================
    # SKILLS & TOOLS
    # ============================================================================

    async def add_tool_capability(
        self,
        tool_name: str,
        tool_definition: Dict[str, Any],
    ) -> str:
        """
        Register a tool/capability for this agent.

        Args:
            tool_name: Tool name
            tool_definition: Tool spec (parameters, description, etc.)

        Returns:
            Skill URI
        """
        return await self.adapter.add_skill_async(tool_name, tool_definition)

    async def list_available_tools(self) -> List[str]:
        """List all registered tools/skills for agent."""
        return await self.adapter.list_skills_async()

    # ============================================================================
    # STATUS & MANAGEMENT
    # ============================================================================

    async def get_context_status(self) -> Dict[str, Any]:
        """Get current context status and statistics."""
        return await self.adapter.get_status_async()

    async def cleanup(self) -> None:
        """Close context manager and cleanup resources."""
        await self.adapter.close_async()
        self._initialized = False
        logger.info(f"Cleaned up context manager for agent {self.agent_number}")


# ============================================================================
# ASYNC CONTEXT MANAGER HELPER
# ============================================================================


class AsyncVikingContextManager:
    """Async context manager for VikingContextManager."""

    def __init__(self, agent_number: int = 0):
        self.manager = VikingContextManager(agent_number)

    async def __aenter__(self):
        await self.manager.initialize()
        return self.manager

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.manager.cleanup()


# Convenience function
async def create_context_manager(agent_number: int) -> VikingContextManager:
    """
    Create and initialize context manager for agent.

    Usage:
        async with AsyncVikingContextManager(5) as context:
            await context.store_memory("Important info")
            results = await context.retrieve_memory("something")
    """
    manager = VikingContextManager(agent_number)
    await manager.initialize()
    return manager
