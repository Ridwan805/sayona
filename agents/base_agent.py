"""Base structures for Sayona specialized agents."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class AgentRequest:
    prompt: str
    intent: str = ""
    params: dict[str, Any] = field(default_factory=dict)
    context: dict[str, Any] = field(default_factory=dict)
    confirmed: bool = False


@dataclass
class AgentResponse:
    agent: str
    display_text: str
    spoken_text: str = ""
    sources: list[tuple[str, str]] = field(default_factory=list)
    data: dict[str, Any] = field(default_factory=dict)
    needs_confirm: bool = False
    confirm_prompt: str = ""
    pending_action: dict[str, Any] | None = None
    status: str = "ok"  # "ok" | "needs_confirm" | "unavailable" | "error"

    def __post_init__(self):
        if not self.spoken_text:
            self.spoken_text = self.display_text


class BaseAgent:
    name: str = "base"
    display_name: str = "Base Agent"
    status_label: str = "Thinking"
    description: str = ""
    capabilities: tuple[str, ...] = ()

    def can_handle(self, prompt: str, intent: str = "") -> bool:
        return False

    def handle(self, request: AgentRequest) -> AgentResponse:
        raise NotImplementedError
