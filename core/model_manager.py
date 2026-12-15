"""Dynamic VRAM, Ollama model availability, and graceful local model fallback manager."""
from __future__ import annotations

import json
import subprocess
import time
from urllib.error import URLError
from urllib.request import Request, urlopen


RECOMMENDED_MODELS = {
    "general": ("llama3.1:8b", "4.9 GB", "General reasoning & conversation"),
    "fast": ("qwen2.5:3b", "1.9 GB", "Lightweight fast fallback"),
    "coding": ("qwen2.5-coder:7b", "4.7 GB", "Dedicated coding & debugging (optional)"),
    "vision": ("qwen2.5vl:7b", "5.5 GB", "Local screenshot understanding (optional)"),
}


class ModelManager:
    """Inspects local GPU VRAM & Ollama models; never auto-downloads large models."""

    def __init__(self, base_url: str = "http://127.0.0.1:11434"):
        self.base_url = base_url.rstrip("/")
        self._models_cache: list[str] = []
        self._cache_ts: float = 0.0

    def vram_status(self) -> tuple[float, float]:
        """Return (free_gb, total_gb) on NVIDIA GPU, or (0.0, 0.0) if unavailable."""
        try:
            out = subprocess.check_output(
                ["nvidia-smi", "--query-gpu=memory.free,memory.total", "--format=csv,noheader,nounits"],
                timeout=3,
                text=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            ).strip()
            if out:
                free_mb, tot_mb = [float(x.strip()) for x in out.splitlines()[0].split(",")[:2]]
                return round(free_mb / 1024.0, 2), round(tot_mb / 1024.0, 2)
        except Exception:
            pass
        return 0.0, 0.0

    def installed_models(self, refresh: bool = False) -> list[str]:
        now = time.monotonic()
        if not refresh and self._models_cache and (now - self._cache_ts) < 30:
            return list(self._models_cache)
        try:
            with urlopen(f"{self.base_url}/api/tags", timeout=2.5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            names = [m["name"] for m in data.get("models", []) if m.get("name")]
            self._models_cache = names
            self._cache_ts = now
            return list(names)
        except (OSError, URLError, ValueError, KeyError):
            return list(self._models_cache)

    def select_model(self, role: str = "general", preferred: str = "") -> str:
        installed = self.installed_models()
        if preferred and preferred in installed:
            return preferred
        role_map = {
            "vision": ["qwen2.5vl:7b", "llava:7b", "llama3.2-vision:11b", "llama3.1:8b", "qwen2.5:3b"],
            "coding": ["qwen2.5-coder:7b", "deepseek-coder:6.7b", "llama3.1:8b", "qwen2.5:3b"],
            "fast": ["qwen2.5:3b", "llama3.1:8b"],
            "general": ["llama3.1:8b", "qwen2.5:3b"],
        }
        for candidate in role_map.get(role, role_map["general"]):
            if candidate in installed:
                return candidate
        return installed[0] if installed else (preferred or "llama3.1:8b")

    def has_vision_model(self) -> bool:
        return any("vl" in m.lower() or "vision" in m.lower() or "llava" in m.lower() for m in self.installed_models())

    def chat(self, messages: list[dict], model: str = "", temperature: float = 0.3, max_tokens: int = 350, timeout: int = 25) -> str:
        chosen = model or self.select_model("general")
        payload = json.dumps({
            "model": chosen,
            "messages": messages,
            "stream": False,
            "options": {"temperature": temperature, "num_predict": max_tokens},
        }).encode("utf-8")
        req = Request(f"{self.base_url}/api/chat", data=payload, headers={"Content-Type": "application/json"})
        with urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return str(data.get("message", {}).get("content") or "").strip()

    def unload_model(self, model: str) -> bool:
        """Ask Ollama to unload an inactive model from VRAM."""
        if not model:
            return False
        try:
            payload = json.dumps({"model": model, "keep_alive": 0}).encode("utf-8")
            req = Request(f"{self.base_url}/api/generate", data=payload, headers={"Content-Type": "application/json"})
            with urlopen(req, timeout=3):
                return True
        except Exception:
            return False
