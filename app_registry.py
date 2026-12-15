"""Universal Windows application discovery, fuzzy matching, and process/window control.

Discovery and name-folding algorithms adapted from Mark LVIII
(core/installed_apps.py and core/appidentity.py) by FatihMakes,
licensed under CC BY-NC 4.0 (https://creativecommons.org/licenses/by-nc/4.0/).
"""
from __future__ import annotations

from dataclasses import dataclass, field
import difflib
import glob
import json
import os
from pathlib import Path
import re
import subprocess
import threading
import time
import unicodedata

_PUNCT = re.compile(r"[^\w]|_", re.UNICODE)
CACHE_S = 600
MIN_SHARED = 4
SHARED_RATIO = 0.72
GOOD_ENOUGH = 60
LOW_CONFIDENCE = 45

BUILTIN_ALIASES = {
    "vs code": "Visual Studio Code",
    "vscode": "Visual Studio Code",
    "vs-code": "Visual Studio Code",
    "vs coat": "Visual Studio Code",
    "code": "Visual Studio Code",
    "chrome": "Google Chrome",
    "crome": "Google Chrome",
    "google chrome": "Google Chrome",
    "edge": "Microsoft Edge",
    "firefox": "Mozilla Firefox",
    "word": "Microsoft Word",
    "excel": "Microsoft Excel",
    "ppt": "Microsoft PowerPoint",
    "powerpoint": "Microsoft PowerPoint",
    "antigravity": "Google Antigravity",
    "anti gravity": "Google Antigravity",
    "calc": "Calculator",
    "explorer": "File Explorer",
    "windows explorer": "File Explorer",
    "terminal": "Windows Terminal",
    "discord": "Discord",
    "dischord": "Discord",
    "this cord": "Discord",
    "spotify": "Spotify",
    "spot if i": "Spotify",
    "spot if y": "Spotify",
    "steam": "Steam",
    "riot": "Riot Client",
    "riot games": "Riot Client",
    "notepad": "Notepad",
    "note pad": "Notepad",
}

PROCESS_NAMES_FOR_APP = {
    "visual studio code": ["Code"],
    "google chrome": ["chrome"],
    "chrome": ["chrome"],
    "calculator": ["CalculatorApp", "calc"],
    "google antigravity": ["Antigravity IDE", "Antigravity"],
    "antigravity": ["Antigravity IDE", "Antigravity"],
    "antigravity ide": ["Antigravity IDE", "Antigravity"],
    "discord": ["Discord"],
    "spotify": ["Spotify"],
    "steam": ["steam"],
    "notepad": ["Notepad", "notepad"],
    "microsoft edge": ["msedge"],
    "edge": ["msedge"],
    "mozilla firefox": ["firefox"],
    "windows terminal": ["WindowsTerminal"],
    "microsoft word": ["WINWORD"],
    "microsoft excel": ["EXCEL"],
    "microsoft powerpoint": ["POWERPNT"],
    "wallpaper engine": ["wallpaper64", "wallpaper32"],
}

PROCESS_TO_FRIENDLY = {
    "code": "Visual Studio Code",
    "chrome": "Google Chrome",
    "calculatorapp": "Calculator",
    "antigravity": "Google Antigravity",
    "antigravity ide": "Antigravity IDE",
    "winword": "Microsoft Word",
    "powerpnt": "Microsoft PowerPoint",
    "msedge": "Microsoft Edge",
    "windowsterminal": "Windows Terminal",
    "wallpaper64": "Wallpaper Engine",
    "wallpaper32": "Wallpaper Engine",
}

PROTECTED_PROCESSES = {
    "explorer", "dwm", "csrss", "wininit", "winlogon", "lsass", "services",
    "svchost", "smss", "system", "idle", "taskmgr", "searchhost", "searchindexer",
    "shellexperiencehost", "startmenuexperiencehost", "runtimebroker", "conhost",
    "sihost", "ctfmon", "audiodg", "fontdrvhost", "spoolsv", "registry",
    "memory compression", "systemsettings", "applicationframehost", "securityhealthservice",
}

_NOISE_EXE = re.compile(r"^(?:unins\d*|uninstall|setup|install|updater?|crashreporter|helper|elevate|service|daemon|redist|vcredist)", re.I)


def fold(text: str) -> str:
    """Normalize unicode, strip combining marks and punctuation, and casefold."""
    norm = unicodedata.normalize("NFKD", str(text or ""))
    stripped = "".join(ch for ch in norm if not unicodedata.combining(ch))
    return _PUNCT.sub("", stripped).casefold()


def _words(text: str) -> list[str]:
    return [w for w in (fold(p) for p in re.split(r"[\s._\-/\\]+", text or "")) if w]


def _ids_of(text: str) -> list[str]:
    parts = []
    for raw in re.split(r"[\W_]+", text or ""):
        part = fold(raw)
        if len(part) < 3 or part.isdigit() or part in ("exe", "app", "lnk", "appref", "ms"):
            continue
        if re.fullmatch(r"[0-9a-f]{8,}", part) or (sum(c.isdigit() for c in part) >= 3 and len(part) >= 8):
            continue
        parts.append(part)
    return parts


@dataclass
class AppEntry:
    name: str
    launch: str
    kind: str       # "path" | "appid" | "running"
    source: str     # "Start Menu" | "Store" | "Desktop" | "Program Files" | "LocalAppData" | "Registry" | "Custom" | "Running"
    ids: list[str] = field(default_factory=list)
    process_hint: str = ""


@dataclass
class RunningApp:
    name: str
    process_name: str
    pid: int
    exe_path: str = ""
    has_window: bool = False
    cpu_s: float = 0.0
    mem_mb: float = 0.0


@dataclass
class MatchResult:
    status: str     # "match" | "ambiguous" | "low" | "none"
    app: AppEntry | None = None
    candidates: list[AppEntry] = field(default_factory=list)
    score: int = 0


_lock = threading.Lock()
_cache: tuple[float, list[AppEntry]] = (0.0, [])


def _scan_shortcuts(folder: Path, source: str, apps: list[AppEntry]) -> None:
    if not folder.is_dir():
        return
    for ext in ("*.lnk", "*.appref-ms"):
        for path in folder.rglob(ext):
            if not path.is_file():
                continue
            stem = path.stem
            if any(bad in stem.casefold() for bad in ("uninstall", "readme", "help", "manual", "website")):
                continue
            parent_label = path.parent.name if path.parent != folder else ""
            ids = _ids_of(f"{parent_label} {stem}".strip())
            if parent_label:
                pf = fold(parent_label)
                if pf and pf not in ids:
                    ids.append(pf)
            apps.append(AppEntry(name=stem, launch=str(path), kind="path", source=source, ids=ids))


def _scan_exe_dir(root: Path, source: str, apps: list[AppEntry], max_depth: int = 2) -> None:
    if not root.is_dir():
        return
    try:
        entries = list(root.iterdir())
    except OSError:
        return
    for item in entries:
        if not item.is_dir():
            continue
        # Squirrel/Electron versioned app-* folders (e.g. Discord, Slack, Postman)
        app_sub = sorted(item.glob("app-*/*.exe"), reverse=True)
        for exe in app_sub[:3]:
            if not _NOISE_EXE.match(exe.stem):
                apps.append(AppEntry(
                    name=item.name if exe.stem.casefold() == item.name.casefold() else exe.stem,
                    launch=str(exe), kind="path", source=source,
                    ids=_ids_of(f"{item.name} {exe.stem}"), process_hint=exe.name,
                ))
        if max_depth >= 1:
            try:
                for sub in item.iterdir():
                    if sub.is_file() and sub.suffix.casefold() == ".exe" and not _NOISE_EXE.match(sub.stem):
                        apps.append(AppEntry(
                            name=item.name if sub.stem.casefold() in (item.name.casefold(), "launcher", "code") else sub.stem,
                            launch=str(sub), kind="path", source=source,
                            ids=_ids_of(f"{item.name} {sub.stem}"), process_hint=sub.name,
                        ))
                    elif max_depth >= 2 and sub.is_dir():
                        for deep in sub.glob("*.exe"):
                            if deep.is_file() and not _NOISE_EXE.match(deep.stem):
                                apps.append(AppEntry(
                                    name=deep.stem, launch=str(deep), kind="path", source=source,
                                    ids=_ids_of(f"{item.name} {sub.name} {deep.stem}"), process_hint=deep.name,
                                ))
            except OSError:
                continue


def discover_apps(extra_folders: list[str] | None = None) -> list[AppEntry]:
    """Discover installed Windows apps from Start Menu, Store, Desktop, Registry, Program Files, AppData, and custom folders."""
    apps: list[AppEntry] = []
    if os.name == "nt":
        # 1. Start Menu shortcuts
        for env in ("APPDATA", "ProgramData"):
            base = os.environ.get(env)
            if base:
                _scan_shortcuts(Path(base) / "Microsoft" / "Windows" / "Start Menu" / "Programs", "Start Menu", apps)

        # 2. Desktop shortcuts
        for p in (Path.home() / "Desktop", Path(os.environ.get("PUBLIC", "")) / "Desktop"):
            if p.is_dir():
                for lnk in p.glob("*.lnk"):
                    if lnk.is_file():
                        apps.append(AppEntry(name=lnk.stem, launch=str(lnk), kind="path", source="Desktop", ids=_ids_of(lnk.stem)))

        # 3. Microsoft Store & Start Apps (Get-StartApps)
        try:
            out = subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                 "[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
                 "Get-StartApps | Select-Object Name,AppID | ConvertTo-Json -Compress"],
                capture_output=True, timeout=10,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            ).stdout.decode("utf-8", "replace")
            rows = json.loads(out or "[]")
            for row in (rows if isinstance(rows, list) else [rows]):
                name, appid = str(row.get("Name") or "").strip(), str(row.get("AppID") or "").strip()
                if not name or not appid or re.match(r"https?://", appid, re.I):
                    continue
                apps.append(AppEntry(name=name, launch=f"shell:AppsFolder\\{appid}", kind="appid", source="Store", ids=_ids_of(f"{name} {appid}")))
        except (OSError, subprocess.SubprocessError, ValueError):
            pass

        # 4. Windows Registered Applications (App Paths)
        import winreg
        for root_key in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            sub = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths"
            try:
                with winreg.OpenKey(root_key, sub) as hkey:
                    idx = 0
                    while True:
                        try:
                            exe_name = winreg.EnumKey(hkey, idx)
                            idx += 1
                            with winreg.OpenKey(hkey, exe_name) as appkey:
                                val, _ = winreg.QueryValueEx(appkey, "")
                            exe_path = str(val).strip('" ')
                            if exe_path and Path(exe_path).is_file():
                                stem = Path(exe_name).stem
                                apps.append(AppEntry(
                                    name=stem, launch=exe_path, kind="path", source="Registry",
                                    ids=_ids_of(stem), process_hint=Path(exe_path).name,
                                ))
                        except OSError:
                            break
            except OSError:
                pass

        # 5. Program Files & AppData (bounded depth)
        for env, label in (("ProgramFiles", "Program Files"), ("ProgramFiles(x86)", "Program Files"),
                           ("LOCALAPPDATA", "LocalAppData"), ("APPDATA", "AppData")):
            val = os.environ.get(env)
            if val:
                _scan_exe_dir(Path(val), label, apps, max_depth=2)

    # 6. User-selected custom folders (e.g. D:\Apps)
    for folder in (extra_folders or []):
        p = Path(folder.strip())
        if p.is_dir():
            _scan_shortcuts(p, "Custom", apps)
            _scan_exe_dir(p, "Custom", apps, max_depth=2)

    # Deduplicate by folded name + source preference (Start Menu / Store / Registry > Program Files)
    priority = {"Start Menu": 0, "Store": 1, "Registry": 2, "Desktop": 3, "LocalAppData": 4, "Program Files": 5, "AppData": 6, "Custom": 7}
    deduped: dict[str, AppEntry] = {}
    for app in sorted(apps, key=lambda a: priority.get(a.source, 9)):
        key = fold(app.name)
        if key and key not in deduped:
            deduped[key] = app
    return sorted(deduped.values(), key=lambda a: a.name.casefold())


def catalog(refresh: bool = False, extra_folders: list[str] | None = None) -> list[AppEntry]:
    global _cache
    with _lock:
        stamp, apps = _cache
        if apps and not refresh and time.monotonic() - stamp < CACHE_S:
            return apps
    discovered = discover_apps(extra_folders)
    with _lock:
        _cache = (time.monotonic(), discovered)
    return discovered


def save_index_to_db(db, apps: list[AppEntry]) -> None:
    with db:
        db.execute("DELETE FROM app_index")
        db.executemany(
            "INSERT OR REPLACE INTO app_index(name, launch, kind, source, ids, process_hint) VALUES (?,?,?,?,?,?)",
            [(a.name, a.launch, a.kind, a.source, json.dumps(a.ids), a.process_hint) for a in apps],
        )


def load_index_from_db(db) -> list[AppEntry]:
    try:
        rows = db.execute("SELECT name, launch, kind, source, ids, process_hint FROM app_index ORDER BY name").fetchall()
        apps = [AppEntry(name=r[0], launch=r[1], kind=r[2], source=r[3], ids=json.loads(r[4] or "[]"), process_hint=r[5] or "")
                for r in rows]
        if apps:
            with _lock:
                global _cache
                _cache = (time.monotonic(), apps)
        return apps
    except Exception:
        return []


def list_running_apps() -> list[RunningApp]:
    """Return currently running Windows applications with optional CPU/memory and exe path."""
    if os.name != "nt":
        return []
    script = (
        "[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
        "$sid=(Get-Process -Id $PID).SessionId; "
        "Get-Process | Where-Object { $_.SessionId -eq $sid -and $_.MainWindowHandle -ne 0 } | "
        "Select-Object ProcessName,Id,@{n='CPU';e={[math]::Round([double]($_.CPU),1)}},"
        "@{n='Mem';e={[math]::Round($_.WorkingSet64/1MB,1)}},"
        "@{n='Path';e={try{$_.Path}catch{''}}} | ConvertTo-Json -Compress"
    )
    try:
        out = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True, text=True, timeout=6,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout.strip()
        rows = json.loads(out or "[]")
        if isinstance(rows, dict):
            rows = [rows]
        own_pid = os.getpid()
        result = []
        for r in rows:
            pname = str(r.get("ProcessName") or "").strip()
            pid = int(r.get("Id") or 0)
            if not pname or pid == own_pid:
                continue
            result.append(RunningApp(
                name=pname, process_name=pname, pid=pid,
                exe_path=str(r.get("Path") or ""), has_window=True,
                cpu_s=float(r.get("CPU") or 0.0), mem_mb=float(r.get("Mem") or 0.0),
            ))
        return result
    except (OSError, subprocess.SubprocessError, ValueError):
        return []


def _shared(a: str, b: str, both: bool = False) -> float:
    if not a or not b:
        return 0.0
    m = difflib.SequenceMatcher(None, a, b, autojunk=False).find_longest_match(0, len(a), 0, len(b))
    if m.size < MIN_SHARED:
        return 0.0
    return m.size / (max(len(a), len(b)) if both else min(len(a), len(b)))


def score_app(query: str, app: AppEntry) -> int:
    stem = re.sub(r"\.(exe|app|lnk)$", "", (query or "").strip(), flags=re.I)
    q, name = fold(stem), fold(app.name)
    if not q or not name:
        return 0
    if q == name:
        return 100
    if q in app.ids:
        return 90
    qw, nw = _words(stem), _words(app.name)
    if qw and nw and (set(qw) <= set(nw) or (set(nw) <= set(qw) and len(qw) <= len(nw) + 1 and len(nw) >= 2)):
        return max(68, 84 - abs(len(qw) - len(nw)) * 4)
    shared = max([_shared(q, name, both=True)] + [_shared(q, i) for i in app.ids])
    if shared >= SHARED_RATIO:
        return int(60 + 15 * (shared - SHARED_RATIO) / (1 - SHARED_RATIO))
    ratio = difflib.SequenceMatcher(None, q, name).ratio()
    if ratio >= 0.72:
        return int(50 + 20 * (ratio - 0.72) / 0.28)
    if ratio >= 0.56:
        return int(45 + 10 * (ratio - 0.56) / 0.16)
    return 0


def match_apps(query: str, apps: list[AppEntry], aliases: dict[str, str] | None = None) -> MatchResult:
    """Match a natural-language app name against installed & running apps."""
    cleaned = " ".join((query or "").strip().split())
    if not cleaned:
        return MatchResult("none")
    alias_map = dict(BUILTIN_ALIASES)
    if aliases:
        for k, v in aliases.items():
            alias_map[k.strip().casefold()] = v.strip()
    mapped = alias_map.get(cleaned.casefold(), cleaned)

    _SRC_RANK = {"Start Menu": 4, "Desktop": 4, "Store": 3, "Registry": 2, "Custom": 2, "Running": 1}
    scored = []
    for app in apps:
        s = max(score_app(mapped, app), score_app(cleaned, app))
        if s >= LOW_CONFIDENCE:
            scored.append((s, _SRC_RANK.get(app.source, 0), -len(app.name), app))
    if not scored:
        return MatchResult("none")
    scored.sort(key=lambda r: (r[0], r[1], r[2]), reverse=True)
    top_score, _, _, top_app = scored[0]

    # Detect ambiguity: another distinct app within 5 points when top_score < 98
    close = [top_app]
    for s, _, _, app in scored[1:]:
        if top_score < 98 and top_score - s <= 5 and fold(app.name) != fold(top_app.name):
            close.append(app)
        if len(close) >= 4:
            break
    if len(close) > 1 and top_score >= GOOD_ENOUGH:
        return MatchResult("ambiguous", candidates=close, score=top_score)
    if top_score < GOOD_ENOUGH:
        return MatchResult("low", app=top_app, candidates=close, score=top_score)
    return MatchResult("match", app=top_app, candidates=[top_app], score=top_score)


def is_protected(name_or_process: str) -> bool:
    stem = fold(re.sub(r"\.exe$", "", name_or_process or "", flags=re.I))
    return stem in PROTECTED_PROCESSES or "sayona" in stem


def window_action(process_name: str, action: str) -> str:
    """Perform minimize, maximize, restore, or focus on a running Windows application."""
    if os.name != "nt":
        return f"Window control requires Windows ({action} {process_name})."
    sw_code = {"minimize": 6, "maximize": 3, "restore": 9, "focus": 9}.get(action, 9)
    safe = re.sub(r"[^A-Za-z0-9_.\- ]", "", re.sub(r"\.exe$", "", process_name, flags=re.I))
    script = (
        "$ErrorActionPreference='SilentlyContinue'; "
        "Add-Type -TypeDefinition 'using System; using System.Runtime.InteropServices; "
        "public static class W32 { "
        "[DllImport(\"user32.dll\")] public static extern bool ShowWindowAsync(IntPtr h, int c); "
        "[DllImport(\"user32.dll\")] public static extern bool SetForegroundWindow(IntPtr h); }'; "
        f"$p = Get-Process | Where-Object {{ $_.ProcessName -like '*{safe}*' -and $_.MainWindowHandle -ne 0 }} | Select-Object -First 1; "
        f"if ($p) {{ [W32]::ShowWindowAsync($p.MainWindowHandle, {sw_code}) | Out-Null; "
        + ("[W32]::SetForegroundWindow($p.MainWindowHandle) | Out-Null; " if action in ("focus", "restore", "maximize") else "")
        + "'OK' }"
    )
    try:
        out = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True, text=True, timeout=5,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout
        if "OK" in out:
            verb = {"minimize": "Minimized", "maximize": "Maximized", "restore": "Restored", "focus": "Switched to"}[action]
            return f"{verb} {process_name}."
    except (OSError, subprocess.SubprocessError):
        pass
    return f"{process_name} does not have an open window right now."


def resolve_process_stems(name_or_proc: str) -> list[str]:
    """Return candidate Windows process stems for a friendly app name or executable."""
    raw = re.sub(r"\.exe$", "", (name_or_proc or "").strip(), flags=re.I)
    if not raw:
        return []
    key = raw.casefold()
    mapped = BUILTIN_ALIASES.get(key, raw)
    stems = list(PROCESS_NAMES_FOR_APP.get(mapped.casefold(), []))
    stems.extend(PROCESS_NAMES_FOR_APP.get(key, []))
    if raw not in stems:
        stems.append(raw)
    seen = set()
    out = []
    for s in stems:
        sf = s.casefold()
        if sf not in seen:
            seen.add(sf)
            out.append(re.sub(r"[^A-Za-z0-9_.\- ]", "", s))
    return [s for s in out if s]


def _win32_windows_for_pids(target_pids: set[int]) -> list[tuple[int, int, str]]:
    """Enumerate top-level desktop windows belonging to target_pids: [(hwnd, pid, title)]."""
    if os.name != "nt" or not target_pids:
        return []
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    found: list[tuple[int, int, str]] = []
    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def _cb(hwnd, _lp):
        if not user32.IsWindowVisible(hwnd):
            return True
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value in target_pids:
            length = user32.GetWindowTextLengthW(hwnd)
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            found.append((int(hwnd), int(pid.value), buf.value))
        return True

    user32.EnumWindows(WNDENUMPROC(_cb), 0)
    return found


def _post_wm_close(hwnds: list[int]) -> None:
    if os.name != "nt" or not hwnds:
        return
    import ctypes
    user32 = ctypes.windll.user32
    WM_CLOSE = 0x0010
    for hwnd in hwnds:
        user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)


def discover_running_targets() -> list[AppEntry]:
    """Dynamically inspect all running user-session processes (including tray apps) and metadata."""
    if os.name != "nt":
        return []
    script = (
        "[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
        "$sid=(Get-Process -Id $PID).SessionId; "
        "Get-Process | Where-Object { $_.SessionId -eq $sid } | Group-Object ProcessName | ForEach-Object { "
        "$g=$_.Group; $w=($g | Where-Object { $_.MainWindowHandle -ne 0 } | Select-Object -First 1); "
        "if (-not $w) { $w=$g[0] }; "
        "$p=''; $desc=''; $prod=''; "
        "try { $p=$w.Path } catch {}; "
        "try { $desc=$w.MainModule.FileVersionInfo.FileDescription; $prod=$w.MainModule.FileVersionInfo.ProductName } catch {}; "
        "[PSCustomObject]@{ ProcessName=$_.Name; HasWin=[bool]($g | Where-Object { $_.MainWindowHandle -ne 0 }); "
        "Title=$w.MainWindowTitle; Path=$p; Desc=$desc; Prod=$prod } } | ConvertTo-Json -Compress"
    )
    try:
        out = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True, text=True, timeout=7,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout.strip()
        rows = json.loads(out or "[]")
        if isinstance(rows, dict):
            rows = [rows]
        entries: list[AppEntry] = []
        for r in rows:
            pname = str(r.get("ProcessName") or "").strip()
            if not pname or is_protected(pname):
                continue
            desc = str(r.get("Desc") or "").strip()
            prod = str(r.get("Prod") or "").strip()
            title = str(r.get("Title") or "").strip()
            path = str(r.get("Path") or "").strip()
            friendly = PROCESS_TO_FRIENDLY.get(pname.casefold()) or desc or prod or pname
            parent_name = Path(path).parent.name if path else ""
            id_parts = _ids_of(friendly) + _ids_of(pname) + _ids_of(desc) + _ids_of(prod) + _ids_of(parent_name)
            if title:
                id_parts.extend(_ids_of(title.split(" - ")[-1]))
            ids = list(dict.fromkeys(i for i in id_parts if i))
            entries.append(AppEntry(
                name=friendly,
                launch=path or pname,
                kind="running",
                source="Running",
                ids=ids,
                process_hint=f"{pname}.exe",
            ))
        return entries
    except (OSError, subprocess.SubprocessError, ValueError):
        return []


def _matching_pids(stems: list[str]) -> list[int]:
    if os.name != "nt" or not stems:
        return []
    exact_conds = " -or ".join(f"$_.ProcessName -eq '{s}'" for s in stems)
    like_conds = " -or ".join(f"$_.ProcessName -like '*{s}*'" for s in stems)
    script = (
        "$ErrorActionPreference='SilentlyContinue'; "
        f"$p = Get-Process | Where-Object {{ ({exact_conds}) -and $_.Id -ne $PID }}; "
        f"if (-not $p) {{ $p = Get-Process | Where-Object {{ ({like_conds}) -and $_.Id -ne $PID }} }}; "
        "if ($p) { ($p | Select-Object -ExpandProperty Id) -join ',' }"
    )
    try:
        out = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True, text=True, timeout=5,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout.strip()
        return [int(x) for x in out.split(",") if x.strip().isdigit()]
    except (OSError, subprocess.SubprocessError, ValueError):
        return []


def close_application(process_name: str, force: bool = False, display_name: str = "") -> tuple[str, str]:
    """Safely close a Windows application, preserving unsaved-work prompts unless force=True.

    Returns (status, message) where status is
    'closed' | 'tray' | 'unsaved' | 'protected' | 'not_running' | 'error'.
    """
    label = (display_name or re.sub(r"\.exe$", "", process_name or "", flags=re.I)).strip() or "Application"
    stems = resolve_process_stems(process_name)
    if any(is_protected(s) for s in stems) or is_protected(process_name):
        return "protected", f"I cannot close {label} because it is an essential system or Sayona process."
    if os.name != "nt":
        return "error", "Application closing requires Windows."

    pids = _matching_pids(stems)
    if not pids:
        return "not_running", f"{label} isn't currently running."

    if force:
        id_list = ",".join(str(p) for p in pids)
        script = (
            "$ErrorActionPreference='SilentlyContinue'; "
            f"Stop-Process -Id {id_list} -Force; 'KILLED'"
        )
        try:
            subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                capture_output=True, text=True, timeout=5,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except (OSError, subprocess.SubprocessError) as exc:
            return "error", f"Could not close {label}: {exc}"
        time.sleep(0.35)
        if not _matching_pids(stems):
            return "closed", f"{label} has been closed."
        return "error", f"I couldn't close {label}."

    # Normal Windows close request via EnumWindows + WM_CLOSE, plus CloseMainWindow fallback
    windows = _win32_windows_for_pids(set(pids))
    had_windows = bool(windows)
    if windows:
        _post_wm_close([hwnd for hwnd, _pid, _title in windows])
    else:
        id_list = ",".join(str(p) for p in pids)
        subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
             f"$ErrorActionPreference='SilentlyContinue'; Get-Process -Id {id_list} | ForEach-Object {{ $_.CloseMainWindow() | Out-Null }}"],
            capture_output=True, text=True, timeout=4,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )

    # Poll up to ~1.4s to verify actual state
    deadline = time.monotonic() + 1.4
    while time.monotonic() < deadline:
        time.sleep(0.25)
        rem_pids = _matching_pids(stems)
        if not rem_pids:
            return "closed", f"{label} has been closed."

    rem_pids = _matching_pids(stems)
    if not rem_pids:
        return "closed", f"{label} has been closed."
    rem_windows = _win32_windows_for_pids(set(rem_pids))
    ignored_titles = {"", "discord overlay", "discord overlay input trap", "default ime", "msctfime ui"}
    real_rem_windows = [w for w in rem_windows if w[2].strip().casefold() not in ignored_titles]
    if real_rem_windows:
        return "unsaved", f"{label} is waiting for your confirmation."

    # No visible document/confirmation windows remain (app hid to tray or is tray-only).
    # Exit the remaining tray/background processes cleanly and verify.
    id_list = ",".join(str(p) for p in rem_pids)
    try:
        subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
             f"$ErrorActionPreference='SilentlyContinue'; Stop-Process -Id {id_list} -Force"],
            capture_output=True, text=True, timeout=5,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError):
        pass
    time.sleep(0.35)
    if not _matching_pids(stems):
        return "closed", f"{label} has been closed."
    return "tray", f"{label} is still running in the system tray."
