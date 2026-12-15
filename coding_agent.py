"""Local coding agent that generates runnable scripts, web apps, and 3D games into Documents/Sayona Creations."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
import webbrowser


CREATIONS_DIR = Path.home() / "Documents" / "Sayona Creations"

_PREFIX_RE = re.compile(
    r"^(?:(?:hey|hi|ok|okay)[,\s]+)*(?:sayona[,\s]+)?(?:(?:can|could|would|will)\s+you\s+)?(?:please\s+)?",
    re.I,
)


@dataclass
class BuildRequest:
    description: str
    filename: str
    language: str
    open_in_browser: bool = False


def parse_build_request(prompt: str) -> BuildRequest | None:
    raw = " ".join((prompt or "").split()).strip()
    if not raw:
        return None
    text = _PREFIX_RE.sub("", raw).strip().rstrip(".!?")
    m = re.match(
        r"^(?:build|create|make|write|generate|code)\s+(?:me\s+)?(?:a|an|some)?\s*"
        r"(.+)$",
        text,
        re.I,
    )
    if not m:
        return None
    desc = m.group(1).strip()
    low = desc.casefold()

    # Must look like a file/code/game/app creation request, not "make me a reminder" or "write hello"
    is_creation = bool(re.search(
        r"\b(file|script|program|app|application|game|3d|website|webpage|page|html|python|javascript|calculator|tool|bot|snake|tetris|pong|dashboard)\b",
        low,
    ))
    if not is_creation:
        return None

    # Determine language & filename
    if re.search(r"\b(3d|game|html|website|webpage|web\s+app|page|browser)\b", low) and "python" not in low:
        lang = "html"
        ext = ".html"
        open_browser = True
    elif re.search(r"\b(javascript|js|node)\b", low) and "python" not in low:
        lang = "javascript"
        ext = ".js"
        open_browser = False
    elif re.search(r"\b(css|stylesheet)\b", low):
        lang = "css"
        ext = ".css"
        open_browser = False
    else:
        lang = "python"
        ext = ".py"
        open_browser = False

    # Explicit filename if user mentioned one like "called hello.py" or "named game.html"
    fn_m = re.search(r"(?:named|called)\s+([A-Za-z0-9_.-]+\.[A-Za-z0-9]{1,5})", desc, re.I)
    if fn_m:
        filename = fn_m.group(1)
    else:
        slug = re.sub(r"[^a-z0-9]+", "_", low)[:32].strip("_") or "creation"
        filename = f"{slug}{ext}"

    return BuildRequest(
        description=desc,
        filename=filename,
        language=lang,
        open_in_browser=open_browser,
    )


def _strip_code_fences(text: str) -> str:
    s = (text or "").strip()
    m = re.search(r"```[a-zA-Z0-9_-]*\s*\n(.*?)```", s, re.S)
    if m:
        return m.group(1).strip() + "\n"
    return s + "\n"


def execute_build_request(
    req: BuildRequest,
    ai_fn,
    output_dir: Path | None = None,
    open_browser: bool = True,
) -> str:
    target_dir = output_dir or CREATIONS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    safe_name = Path(req.filename).name
    out_path = target_dir / safe_name

    system = (
        f"You are an expert {req.language} developer. "
        f"Write a complete, self-contained, immediately runnable {req.language} file for: {req.description}. "
        + ("For 3D/web games, produce a single standalone HTML file with inline CSS/JS (Canvas or Three.js CDN) and keyboard/mouse controls. " if req.language == "html" else "")
        + "Output ONLY the raw code inside one code block, with zero extra explanation."
    )
    code_raw = ai_fn([
        {"role": "system", "content": system},
        {"role": "user", "content": f"Build: {req.description}"},
    ])
    code = _strip_code_fences(code_raw)
    if not code.strip():
        return "I couldn't generate the code right now. Check your AI model connection and try again."

    out_path.write_text(code, encoding="utf-8")
    if open_browser and req.open_in_browser:
        try:
            webbrowser.open_new_tab(out_path.as_uri())
            return f"Created {safe_name} in {target_dir} and opened it in your browser."
        except Exception:
            pass
    return f"Created {safe_name} in {target_dir}."
