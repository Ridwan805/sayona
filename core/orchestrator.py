"""Central Multi-Agent Orchestrator for Sayona."""
from __future__ import annotations

import json
import re

from agents.base_agent import AgentRequest, AgentResponse
from core.agent_registry import AgentRegistry
from core.model_manager import ModelManager
from core.permission_manager import PermissionManager
from core.task_manager import TaskManager


class Orchestrator:
    """Routes requests deterministically or via Ollama JSON and coordinates multi-agent collaboration."""

    def __init__(
        self,
        registry: AgentRegistry,
        models: ModelManager,
        permissions: PermissionManager,
        tasks: TaskManager,
        status_callback=None,
    ):
        self.registry = registry
        self.models = models
        self.permissions = permissions
        self.tasks = tasks
        self.status_callback = status_callback

    def _set_status(self, label: str) -> None:
        if self.status_callback:
            self.status_callback(label)

    def route_deterministic(self, prompt: str) -> tuple[list[str], str, dict]:
        """Fast zero-LLM routing for clear single-agent or multi-agent requests."""
        low = (prompt or "").casefold()

        # Multi-agent collaboration patterns (max 2-3 agents)
        if re.search(r"\bon my screen\b", low) and re.search(r"\b(similar papers|research|arXiv)\b", low):
            return ["vision_agent", "research_agent"], "screen_research", {}
        if re.search(r"\b(vs code|screen)\b", low) and re.search(r"\b(error|fix|bug)\b", low):
            return ["vision_agent", "coding_agent"], "screen_coding", {}
        if re.search(r"\b(this graphics card|on my screen)\b", low) and re.search(r"\b(price|cheaper|notify)\b", low):
            return ["vision_agent", "finance_agent"], "screen_finance", {}

        for agent in self.registry.enabled_agents():
            if agent.can_handle(prompt):
                return [agent.name], agent.name, {}
        return [], "", {}

    def route_with_llm(self, prompt: str) -> tuple[list[str], str, dict]:
        """Use local Ollama JSON routing for complex or ambiguous multi-agent requests."""
        enabled = [a.name for a in self.registry.enabled_agents()]
        if not enabled:
            return [], "", {}
        system = (
            "Route the user's request to Sayona's specialized agents as JSON ONLY: "
            '{"intent": str, "agents": [str], "parameters": dict}. '
            f"Available agents: {', '.join(enabled)}. "
            "Return {\"intent\":\"chat\",\"agents\":[],\"parameters\":{}} for general conversation."
        )
        try:
            raw = self.models.chat(
                [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
                model=self.models.select_model("general"),
                temperature=0.0,
                max_tokens=140,
                timeout=6,
            )
            m = re.search(r"\{.*\}", raw, re.S)
            if not m:
                return [], "", {}
            obj = json.loads(m.group(0))
            agents = [a for a in (obj.get("agents") or [])[:3] if a in enabled]
            params = obj.get("parameters") if isinstance(obj.get("parameters"), dict) else {}
            return agents, str(obj.get("intent") or ""), params
        except Exception:
            return [], "", {}

    def handle(self, prompt: str, context: dict | None = None, confirmed: bool = False, use_llm_router: bool = False) -> AgentResponse | None:
        """Select and run up to 3 agents for a request; returns None if general chat should handle it."""
        ctx = dict(context or {})
        agent_names, intent, params = self.route_deterministic(prompt)
        if not agent_names and use_llm_router:
            agent_names, intent, params = self.route_with_llm(prompt)
        if not agent_names:
            return None

        entry = self.tasks.start(prompt[:48], "+".join(agent_names))
        try:
            responses: list[AgentResponse] = []
            for step_idx, name in enumerate(agent_names[:3]):  # bounded steps, no infinite loops
                if entry.cancel_event.is_set():
                    return AgentResponse("orchestrator", "Task cancelled.", status="error")
                agent = self.registry.get(name)
                if agent is None or not self.registry.is_enabled(name):
                    continue
                self._set_status(agent.status_label)
                req = AgentRequest(prompt=prompt, intent=intent, params=params, context=ctx, confirmed=confirmed)
                res = agent.handle(req)
                responses.append(res)
                if res.needs_confirm:
                    self._set_status("Waiting for Confirmation")
                    return res
                # Pass context forward for multi-agent collaboration
                if res.data.get("ocr"):
                    ctx["screen_ocr"] = res.data["ocr"]
                if res.data.get("product"):
                    ctx["last_product"] = res.data["product"]
                if step_idx == 0 and len(agent_names) > 1 and res.display_text:
                    ctx["prior_agent_summary"] = res.display_text

            if not responses:
                return None
            if len(responses) == 1:
                self._set_status("Preparing Response")
                return responses[0]

            # Combine multi-agent responses
            combined_disp = " ".join(r.display_text for r in responses if r.display_text)
            combined_spoken = " ".join(r.spoken_text for r in responses if r.spoken_text)
            all_sources = []
            for r in responses:
                all_sources.extend(r.sources)
            self._set_status("Preparing Response")
            return AgentResponse(
                agent="+".join(r.agent for r in responses),
                display_text=combined_disp,
                spoken_text=combined_spoken,
                sources=all_sources[:6],
                data={"steps": [r.agent for r in responses]},
            )
        finally:
            self.tasks.finish(entry.task_id)
