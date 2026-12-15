"""Safe Windows keyboard typing and shortcut control via Win32 SendInput."""
from __future__ import annotations

from dataclasses import dataclass
import os
import re
import time


_PREFIX_RE = re.compile(
    r"^(?:(?:hey|hi|ok|okay)[,\s]+)*(?:sayona[,\s]+)?(?:(?:can|could|would|will)\s+you\s+)?(?:please\s+)?",
    re.I,
)


@dataclass
class KeyboardAction:
    kind: str        # "type" | "key" | "hotkey"
    text: str = ""
    vk: int = 0
    modifiers: tuple[int, ...] = ()
    label: str = ""


_SPECIAL_KEYS = {
    "enter": (0x0D, "Enter"),
    "return": (0x0D, "Enter"),
    "tab": (0x09, "Tab"),
    "escape": (0x1B, "Escape"),
    "esc": (0x1B, "Escape"),
    "backspace": (0x08, "Backspace"),
    "space": (0x20, "Space"),
    "spacebar": (0x20, "Space"),
}

_HOTKEYS = {
    "select all": ((0x11,), 0x41, "Select all"),
    "copy": ((0x11,), 0x43, "Copy"),
    "copy that": ((0x11,), 0x43, "Copy"),
    "paste": ((0x11,), 0x56, "Paste"),
    "paste it": ((0x11,), 0x56, "Paste"),
    "undo": ((0x11,), 0x5A, "Undo"),
    "undo that": ((0x11,), 0x5A, "Undo"),
    "redo": ((0x11,), 0x59, "Redo"),
}


def parse_keyboard_command(prompt: str) -> KeyboardAction | None:
    raw = " ".join((prompt or "").split()).strip()
    if not raw:
        return None
    text = _PREFIX_RE.sub("", raw).strip()
    low = text.casefold().rstrip(".!?")

    if low in _HOTKEYS:
        mods, vk, label = _HOTKEYS[low]
        return KeyboardAction(kind="hotkey", vk=vk, modifiers=mods, label=label)

    if m_key := re.fullmatch(r"(?:press|hit|tap)\s+(?:the\s+)?(\w+)(?:\s+key)?", low):
        spec = _SPECIAL_KEYS.get(m_key.group(1))
        if spec:
            return KeyboardAction(kind="key", vk=spec[0], label=spec[1])

    if m_type := re.match(r"^(?:type|write)(?:\s+(?:this|out))?(?::|\s+)\s*(.+)$", text, re.I):
        payload = m_type.group(1).strip()
        if payload.startswith('"') and payload.endswith('"') and len(payload) >= 2:
            payload = payload[1:-1]
        # Do not hijack "write a poem/essay/story/code" — only explicit typing or short literal text
        if re.match(r"^(?:a|an|me\s+a)\s+(?:poem|essay|story|summary|email|letter|script|code|python|function)\b", payload, re.I):
            return None
        if payload:
            return KeyboardAction(kind="type", text=payload, label=payload[:40])

    return None


def _send_unicode_text(text: str) -> None:
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    INPUT_KEYBOARD = 1
    KEYEVENTF_UNICODE = 0x0004
    KEYEVENTF_KEYUP = 0x0002

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [
            ("wVk", wintypes.WORD),
            ("wScan", wintypes.WORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ctypes.c_size_t),
        ]

    class _INPUTUNION(ctypes.Union):
        _fields_ = [("ki", KEYBDINPUT), ("padding", ctypes.c_byte * 28)]

    class INPUT(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("union", _INPUTUNION)]

    for ch in text:
        if ch == "\n":
            _send_vk_combo((), 0x0D)
            continue
        code = ord(ch)
        down = INPUT(type=INPUT_KEYBOARD)
        down.union.ki = KEYBDINPUT(wVk=0, wScan=code, dwFlags=KEYEVENTF_UNICODE, time=0, dwExtraInfo=0)
        up = INPUT(type=INPUT_KEYBOARD)
        up.union.ki = KEYBDINPUT(wVk=0, wScan=code, dwFlags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, time=0, dwExtraInfo=0)
        arr = (INPUT * 2)(down, up)
        user32.SendInput(2, arr, ctypes.sizeof(INPUT))
        time.sleep(0.004)


def _send_vk_combo(modifiers: tuple[int, ...], vk: int) -> None:
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    INPUT_KEYBOARD = 1
    KEYEVENTF_KEYUP = 0x0002

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [
            ("wVk", wintypes.WORD),
            ("wScan", wintypes.WORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ctypes.c_size_t),
        ]

    class _INPUTUNION(ctypes.Union):
        _fields_ = [("ki", KEYBDINPUT), ("padding", ctypes.c_byte * 28)]

    class INPUT(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("union", _INPUTUNION)]

    inputs = []
    for mod in modifiers:
        inp = INPUT(type=INPUT_KEYBOARD)
        inp.union.ki = KEYBDINPUT(wVk=mod, wScan=0, dwFlags=0, time=0, dwExtraInfo=0)
        inputs.append(inp)
    down = INPUT(type=INPUT_KEYBOARD)
    down.union.ki = KEYBDINPUT(wVk=vk, wScan=0, dwFlags=0, time=0, dwExtraInfo=0)
    up = INPUT(type=INPUT_KEYBOARD)
    up.union.ki = KEYBDINPUT(wVk=vk, wScan=0, dwFlags=KEYEVENTF_KEYUP, time=0, dwExtraInfo=0)
    inputs.extend([down, up])
    for mod in reversed(modifiers):
        inp = INPUT(type=INPUT_KEYBOARD)
        inp.union.ki = KEYBDINPUT(wVk=mod, wScan=0, dwFlags=KEYEVENTF_KEYUP, time=0, dwExtraInfo=0)
        inputs.append(inp)
    arr = (INPUT * len(inputs))(*inputs)
    user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))


def execute_keyboard_action(action: KeyboardAction) -> str:
    if os.name != "nt":
        return "Keyboard control requires Windows."
    try:
        if action.kind == "type":
            _send_unicode_text(action.text)
            return f"Typed: {action.label}"
        if action.kind == "key":
            _send_vk_combo((), action.vk)
            return f"Pressed {action.label}."
        if action.kind == "hotkey":
            _send_vk_combo(action.modifiers, action.vk)
            return f"Executed {action.label}."
    except OSError as exc:
        return f"Keyboard input failed: {exc}"
    return "Done."
