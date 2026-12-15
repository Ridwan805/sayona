"""Coding & Developer Agent: project review, Git diff summary, AST checks, test runner, and code generation."""
from __future__ import annotations

import ast
from pathlib import Path
import re
import subprocess
import sys

from agents import project_builder as legacy_builder
from agents.base_agent import AgentRequest, AgentResponse, BaseAgent
from core.permission_manager import PermissionManager


class CodingAgent(BaseAgent):
    name = "coding_agent"
    display_name = "Coding & Developer"
    status_label = "Analyzing Code"
    description = "Reviews approved projects, explains errors, inspects Git changes, runs tests, and builds scripts/games."
    capabilities = ("project_review", "git_changes", "commit_message", "run_tests", "code_generation")

    def __init__(self, permissions: PermissionManager, model_manager=None, project_dir: str | None = None):
        self.permissions = permissions
        self.model_manager = model_manager
        self.project_dir = Path(project_dir) if project_dir else Path(__file__).resolve().parent.parent

    def can_handle(self, prompt: str, intent: str = "") -> bool:
        if intent == "coding_task":
            return True
        if legacy_builder.parse_build_request(prompt) is not None:
            return True
        low = (prompt or "").casefold()
        return bool(re.search(
            r"\b(git changes|git diff|commit message|run.*tests|review my.*project|"
            r"python error|react.*crashing|stack trace|problem in this function|"
            r"explain this code|missing dependencies)\b",
            low,
        ))

    def _git(self, *args: str) -> str:
        if not self.permissions.is_path_approved(self.project_dir):
            return ""
        try:
            return subprocess.check_output(
                ["git", "-C", str(self.project_dir), *args],
                timeout=6, text=True, stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            ).strip()
        except Exception:
            return ""

    def handle(self, request: AgentRequest) -> AgentResponse:
        prompt = request.prompt
        low = prompt.casefold()

        # 1. File / 3D game / script generation
        build_req = legacy_builder.parse_build_request(prompt)
        if build_req is not None:
            if self.model_manager:
                msg = legacy_builder.execute_build_request(
                    build_req,
                    ai_fn=lambda msgs: self.model_manager.chat(msgs, model=self.model_manager.select_model("coding"), max_tokens=1400),
                )
                return AgentResponse(self.name, msg)
            return AgentResponse(self.name, "No local AI model is available to generate code.", status="unavailable")

        if not self.permissions.is_path_approved(self.project_dir):
            return AgentResponse(self.name, "Project directory is not in your approved folders.", status="error")

        # 2. Run authorized tests
        if "run" in low and "test" in low:
            try:
                proc = subprocess.run(
                    [sys.executable, "-m", "unittest", "discover", "-s", str(self.project_dir), "-p", "test_*.py"],
                    capture_output=True, text=True, timeout=45,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                tail = (proc.stdout + "\n" + proc.stderr).strip().splitlines()[-4:]
                summary = " | ".join(tail)
                ok = proc.returncode == 0
                return AgentResponse(
                    self.name,
                    f"Tests {'passed' if ok else 'failed'}: {summary}",
                    status="ok" if ok else "error",
                )
            except Exception as exc:
                return AgentResponse(self.name, f"Test run failed: {exc}", status="error")

        # 3. Git changes / commit message
        if "git" in low or "commit message" in low:
            st = self._git("status", "--short")
            diff = self._git("diff", "--stat")
            if not st and not diff:
                return AgentResponse(self.name, "There are no uncommitted Git changes in the project.")
            if self.model_manager:
                model = self.model_manager.select_model("coding")
                ans = self.model_manager.chat([
                    {"role": "system", "content": "Summarize these Git changes or write a concise conventional commit message in 1-2 sentences."},
                    {"role": "user", "content": f"Request: {prompt}\nStatus:\n{st[:1500]}\nDiff:\n{diff[:1500]}"},
                ], model=model, max_tokens=180)
                if ans:
                    return AgentResponse(self.name, ans)
            return AgentResponse(self.name, f"Modified files:\n{st[:400]}")

        # 4. Project review / AST check / error explanation (optionally with screen_ocr from VisionAgent)
        screen_ctx = str(request.context.get("screen_ocr") or "")
        py_files = [p.name for p in self.project_dir.glob("*.py")][:25]
        syntax_errors = []
        for p in self.project_dir.glob("*.py"):
            try:
                ast.parse(p.read_text(encoding="utf-8", errors="replace"))
            except SyntaxError as se:
                syntax_errors.append(f"{p.name}:{se.lineno}: {se.msg}")
        if self.model_manager:
            model = self.model_manager.select_model("coding")
            ans = self.model_manager.chat([
                {"role": "system", "content": "You are Sayona's Coding Agent. Give a concise, actionable answer in 2-3 sentences."},
                {"role": "user", "content": (
                    f"Project: {self.project_dir.name}, Python files: {', '.join(py_files)}. "
                    f"Syntax errors: {syntax_errors or 'None'}. "
                    + (f"Screen error context: {screen_ctx[:1200]}\n" if screen_ctx else "")
                    + f"Question: {prompt}"
                )},
            ], model=model, max_tokens=240)
            if ans:
                return AgentResponse(self.name, ans)
        return AgentResponse(
            self.name,
            f"Project has {len(py_files)} Python modules. Syntax errors: {syntax_errors or 'none'}.",
        )
