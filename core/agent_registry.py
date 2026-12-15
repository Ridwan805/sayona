"""Registry of all specialized Sayona agents with enable/disable controls."""
from __future__ import annotations

from agents.base_agent import BaseAgent


class AgentRegistry:
    """Stores specialized agents and tracks which ones are enabled."""

    def __init__(self):
        self._agents: dict[str, BaseAgent] = {}
        self._enabled: dict[str, bool] = {}

    def register(self, agent: BaseAgent, enabled: bool = True) -> None:
        self._agents[agent.name] = agent
        self._enabled[agent.name] = enabled

    def get(self, name: str) -> BaseAgent | None:
        return self._agents.get(name)

    def is_enabled(self, name: str) -> bool:
        return self._enabled.get(name, True)

    def set_enabled(self, name: str, enabled: bool) -> None:
        if name in self._agents:
            self._enabled[name] = bool(enabled)

    def all_agents(self) -> list[BaseAgent]:
        return list(self._agents.values())

    def enabled_agents(self) -> list[BaseAgent]:
        return [a for n, a in self._agents.items() if self._enabled.get(n, True)]
