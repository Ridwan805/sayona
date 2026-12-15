"""Natural language & multi-command Windows application controller."""
from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import subprocess
import time

from controllers import app_launcher
from controllers import app_registry as reg

ALLOWED_ACTIONS = {"open", "close", "minimize", "maximize", "restore", "focus"}
_VERB_MAP = {
    "open": "open", "launch": "open", "start": "open", "run": "open", "bring up": "open",
    "close": "close", "exit": "close", "quit": "close", "shut down": "close", "shutdown": "close",
    "turn off": "close",
    "minimize": "minimize", "minimise": "minimize",
    "maximize": "maximize", "maximise": "maximize",
    "restore": "restore",
    "switch to": "focus", "focus": "focus", "show": "focus",
}
_VERB_PAT = "|".join(sorted((re.escape(v) for v in _VERB_MAP), key=len, reverse=True))
_PREFIX_RE = re.compile(
    r"^(?:(?:hey|hi|ok|okay)[,\s]+)?(?:sayona[,\s]+)?(?:(?:can|could|would|will)\s+you\s+)?"
    r"(?:please\s+)?", re.I
)
_SUFFIX_RE = re.compile(r"(?:\s+(?:app|application|program|window))?(?:\s+for\s+me)?(?:\s+please)?$", re.I)


@dataclass
class AppAction:
    action: str     # "open" | "close" | "minimize" | "maximize" | "restore" | "focus" | "close_except" | "browser_tab"
    target: str = ""
    except_targets: list[str] | None = None
    force: bool = False


_NON_APP_TARGET_RE = re.compile(
    r"\b(your|my|me|configuring|checking|telling|writing|making|talking|question|conversation|topic|about|something|anything)\b",
    re.I,
)


def _is_plausible_app_target(target: str) -> bool:
    words = target.split()
    if not target or len(words) > 4:
        return False
    if re.search(r"[&|;<>`]", target):
        return False
    if "." in target and target.endswith((".com", ".org", ".net")):
        return False
    if _NON_APP_TARGET_RE.search(target):
        return False
    if words[0].casefold() in {"a", "an", "to", "me", "my", "your", "some"}:
        return False
    return True


def parse_commands(prompt: str) -> list[AppAction] | None:
    """Deterministically parse single or chained Windows application commands."""
    raw = " ".join((prompt or "").strip().split()).strip(" .!?")
    if not raw:
        return None
    cleaned = _PREFIX_RE.sub("", raw).strip()
    low = cleaned.casefold()

    # Never hijack questions, web/news/file/spotify-play commands
    if re.search(r"\b(how|why|what|where|when|install|play|song|music|track|album|playlist|http://|https://)\b", low):
        return None
    if re.search(r"\b(close|exit)\s+(?:this|the|current|active)?\s*tabs?\b", low):
        return [AppAction("browser_tab")]

    # Bulk close everything except ...
    m_except = re.fullmatch(
        r"(?:close|exit|quit)\s+(?:everything|all|all\s+apps|all\s+applications)\s+(?:except|but)\s+(.+)",
        cleaned, re.I,
    )
    if m_except:
        parts = [p.strip() for p in re.split(r"\s*(?:,|and)\s*", m_except.group(1)) if p.strip()]
        return [AppAction("close_except", except_targets=parts)]

    # Split chained clauses on ", ", " and ", " then "
    clauses = [c.strip() for c in re.split(r"\s*(?:,\s*(?:and\s+)?|\band\b|\bthen\b)\s*", cleaned) if c.strip()]
    if not clauses:
        return None

    actions: list[AppAction] = []
    last_verb = None
    for clause in clauses:
        clause_clean = _PREFIX_RE.sub("", clause).strip()
        m = re.match(rf"^({_VERB_PAT})\s+(?:the\s+)?(.+)$", clause_clean, re.I)
        if m:
            verb = _VERB_MAP[m.group(1).casefold()]
            target = _SUFFIX_RE.sub("", m.group(2).strip()).strip(" \"'")
            if not _is_plausible_app_target(target):
                return None
            last_verb = verb
            actions.append(AppAction(verb, target))
        elif last_verb is not None and len(clause_clean.split()) <= 4:
            target = _SUFFIX_RE.sub("", clause_clean).strip(" \"'")
            if not _is_plausible_app_target(target):
                return None
            actions.append(AppAction(last_verb, target))
        else:
            return None
    return actions or None


def interpret_with_ollama(prompt: str, app_names: list[str], ollama_fn) -> list[AppAction] | None:
    """Use local Ollama to extract validated structured AppActions from complex phrasing."""
    sample = ", ".join(app_names[:45])
    system = (
        "Extract Windows application control actions from the user's request as JSON ONLY: "
        '[{"action":"open|close|minimize|maximize|restore|focus","target":"App Name"}]. '
        "Return [] if the request is not an application control command. "
        f"Known installed apps: {sample}"
    )
    raw = ollama_fn([{"role": "system", "content": system}, {"role": "user", "content": prompt}])
    match = re.search(r"\[.*\]", raw, re.S)
    if not match:
        return None
    try:
        items = json.loads(match.group(0))
    except ValueError:
        return None
    out: list[AppAction] = []
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue
        act = str(item.get("action") or "").casefold().strip()
        tgt = str(item.get("target") or "").strip()
        if act in ALLOWED_ACTIONS and tgt and len(tgt) <= 60:
            out.append(AppAction(act, tgt))
    return out or None


def launch_entry(entry: reg.AppEntry) -> str:
    """Launch an AppEntry, focusing an existing window if already running, and verify startup."""
    if os.name != "nt":
        return f"Opening {entry.name}."
    proc_stem = Path(entry.process_hint or entry.launch).stem if entry.kind == "path" else entry.name
    if entry.name == "Discord":
        return app_launcher.launch("Discord")
    if app_launcher.is_process_running(f"{proc_stem}.exe"):
        if reg.window_action(proc_stem, "focus").startswith("Switched"):
            return f"{entry.name} is already running. Bringing it forward."
    try:
        if entry.kind == "appid" and entry.launch.startswith("shell:"):
            subprocess.Popen(
                ["explorer.exe", entry.launch],
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        else:
            os.startfile(entry.launch)
    except OSError as exc:
        return f"Windows couldn't open {entry.name}. {exc.strerror or 'Check the installation.'}"
    if entry.kind == "path" and entry.process_hint:
        app_launcher.verify_opened(entry.process_hint, timeout=2.0)
    return f"Opening {entry.name}."


def execute_actions(
    actions: list[AppAction],
    apps: list[reg.AppEntry],
    running: list[reg.RunningApp],
    aliases: dict[str, str] | None = None,
    confirmed: bool = False,
) -> dict:
    """Execute validated AppActions safely, returning structured reply & optional confirmation state."""
    if len(actions) == 1 and actions[0].action == "browser_tab":
        return {"reply": "I can close an entire browser window, not an individual browser tab.", "pending": None}

    # Build combined candidate list (installed + running)
    combined = list(apps)
    known_folded = {reg.fold(a.name) for a in combined}
    for r in running:
        if reg.fold(r.name) not in known_folded:
            combined.append(reg.AppEntry(
                name=r.name, launch=r.exe_path or r.process_name, kind="running",
                source="Running", ids=reg._ids_of(r.name), process_hint=f"{r.process_name}.exe",
            ))

    # Handle bulk close_except
    if len(actions) == 1 and actions[0].action == "close_except":
        keep = set()
        for ex in (actions[0].except_targets or []):
            m = reg.match_apps(ex, combined, aliases)
            if m.app:
                keep.add(reg.fold(m.app.name))
                if m.app.process_hint:
                    keep.add(reg.fold(Path(m.app.process_hint).stem))
        targets = [
            r for r in running
            if not reg.is_protected(r.process_name)
            and reg.fold(r.name) not in keep
            and reg.fold(r.process_name) not in keep
        ]
        if not targets:
            return {"reply": "No other open applications need to be closed.", "pending": None}
        if not confirmed:
            names = ", ".join(t.name for t in targets[:6])
            return {
                "reply": f"Are you sure you want to close {len(targets)} applications ({names})? Say yes to confirm.",
                "pending": {"kind": "bulk_close", "actions": [AppAction("close", t.process_name) for t in targets]},
            }
        actions = [AppAction("close", t.process_name) for t in targets]

    # Require confirmation when closing 2+ apps in one command
    close_actions = [a for a in actions if a.action == "close"]
    if len(close_actions) > 1 and not confirmed:
        names = ", ".join(a.target for a in close_actions)
        return {
            "reply": f"Are you sure you want to close {names}? Say yes to confirm.",
            "pending": {"kind": "bulk_close", "actions": actions},
        }

    results = []
    matched_names = []
    verifications = []
    for act in actions:
        if act.action in ("close", "minimize", "maximize", "restore", "focus"):
            running_entries = []
            for r in running:
                friendly = reg.PROCESS_TO_FRIENDLY.get(r.process_name.casefold(), r.name)
                ids = list(dict.fromkeys(reg._ids_of(friendly) + reg._ids_of(r.process_name)))
                running_entries.append(reg.AppEntry(
                    name=friendly, launch=r.exe_path or r.process_name, kind="running",
                    source="Running", ids=ids, process_hint=f"{r.process_name}.exe",
                ))
            m = reg.match_apps(act.target, running_entries or combined, aliases)
            if m.status == "none":
                m = reg.match_apps(act.target, combined, aliases)
        else:
            m = reg.match_apps(act.target, combined, aliases)

        if m.status == "ambiguous":
            opts = ", ".join(f"{i}. {c.name}" for i, c in enumerate(m.candidates, 1))
            return {
                "reply": f"I found {len(m.candidates)} applications matching {act.target}: {opts}. Which one would you like?",
                "pending": {"kind": "disambiguate", "action": act.action, "candidates": m.candidates},
                "matched": ", ".join(c.name for c in m.candidates),
                "verification": "ambiguous",
            }
        if m.status == "low" and not confirmed:
            return {
                "reply": f"Did you mean {m.app.name}? Say yes to {act.action} it.",
                "pending": {"kind": "confirm_action", "actions": [AppAction(act.action, m.app.name)]},
                "matched": m.app.name,
                "verification": "low_confidence",
            }
        if m.status == "none" or m.app is None:
            results.append(f"I couldn't find an installed or running application named {act.target}.")
            verifications.append("not_found")
            continue

        entry = m.app
        matched_names.append(entry.name)
        proc_name = Path(entry.process_hint or entry.launch).stem if entry.process_hint else entry.name
        if act.action == "open":
            msg = launch_entry(entry)
            results.append(msg)
            verifications.append("opened")
        elif act.action in ("minimize", "maximize", "restore", "focus"):
            msg = reg.window_action(proc_name, act.action)
            results.append(msg)
            verifications.append(act.action)
        elif act.action == "close":
            status, msg = reg.close_application(proc_name, force=act.force, display_name=entry.name)
            verifications.append(status)
            if status in ("unsaved", "tray"):
                return {
                    "reply": msg,
                    "pending": {"kind": "force_close", "actions": [AppAction("close", proc_name, force=True)]},
                    "matched": entry.name,
                    "verification": status,
                }
            results.append(msg)

    return {
        "reply": " ".join(results),
        "pending": None,
        "matched": ", ".join(matched_names),
        "verification": ", ".join(verifications),
    }
