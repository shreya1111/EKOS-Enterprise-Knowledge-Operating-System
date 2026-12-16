"""Planner Agent implementation.

Provider-independent: uses `rag.llm.get_llm_provider()` exactly like the
graph entity/relationship extractors, so switching LLM providers requires no
change here.
"""
from typing import List
import json
import re
import uuid

from rag.llm import get_llm_provider
from rag.llm.base_provider import LLMMessage, LLMProviderError
from agents.planner.prompts import PLANNER_SYSTEM_PROMPT
from agents.state import TaskSpec
from utils import logger, settings

_JSON_BLOCK_RE = re.compile(r"\{.*\}", re.DOTALL)
_VALID_AGENTS = {"research", "search", "knowledge", "compliance"}


class PlannerAgent:
    """Breaks a user query into a bounded set of typed subtasks."""

    def _parse_response(self, raw_content: str) -> List[TaskSpec]:
        content = raw_content.strip()
        try:
            payload = json.loads(content)
        except json.JSONDecodeError:
            match = _JSON_BLOCK_RE.search(content)
            if not match:
                raise ValueError("Planner response did not contain a parseable JSON object")
            payload = json.loads(match.group(0))

        raw_tasks = payload.get("tasks", [])
        if not isinstance(raw_tasks, list) or not raw_tasks:
            raise ValueError("Planner response 'tasks' must be a non-empty list")

        tasks: List[TaskSpec] = []
        for item in raw_tasks[: settings.agent_planner_max_tasks]:
            agent = item.get("agent", "")
            if agent not in _VALID_AGENTS:
                logger.warning("Planner produced invalid agent name, skipping", agent=agent)
                continue
            description = str(item.get("description", "")).strip()
            if not description:
                continue
            tasks.append(TaskSpec(id=str(uuid.uuid4()), agent=agent, description=description, status="pending"))

        if not tasks:
            raise ValueError("No valid tasks produced by planner")

        return tasks

    def _fallback_plan(self, query: str) -> List[TaskSpec]:
        """Deterministic fallback plan used if the LLM planner fails, so a
        single subtask always exists and the graph doesn't dead-end."""
        return [TaskSpec(id=str(uuid.uuid4()), agent="search", description=query, status="pending")]

    async def plan(self, query: str, conversation_history: List[dict], provider_name: str = None) -> List[TaskSpec]:
        """Produce a task plan for the given query. Never raises -- falls
        back to a single 'search' task on any failure so orchestration can
        always proceed."""
        provider = get_llm_provider(name=provider_name or settings.agent_llm_provider)

        history_block = ""
        if conversation_history:
            history_lines = [f"{m['role']}: {m['content']}" for m in conversation_history[-6:]]
            history_block = "Recent conversation:\n" + "\n".join(history_lines) + "\n\n"

        messages = [
            LLMMessage(role="system", content=PLANNER_SYSTEM_PROMPT.format(max_tasks=settings.agent_planner_max_tasks)),
            LLMMessage(role="user", content=f"{history_block}User query: {query}"),
        ]

        try:
            response = await provider.generate(messages)
            return self._parse_response(response.content)
        except LLMProviderError as e:
            logger.error("Planner LLM call failed, using fallback plan", error=str(e))
            return self._fallback_plan(query)
        except ValueError as e:
            logger.error("Planner response parsing failed, using fallback plan", error=str(e))
            return self._fallback_plan(query)


# Global instance
planner_agent = PlannerAgent()
