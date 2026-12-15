"""Local Windows app launching. Only fixed targets can be sent to the shell.

Start-menu AppID discovery adapted from Mark LVIII (core/installed_apps.py)
by FatihMakes, licensed under CC BY-NC 4.0 (https://creativecommons.org/licenses/by-nc/4.0/).
"""
import json
import os
from pathlib import Path
import re
import subprocess
import time


# Resolve installed programs without searching the current working directory.
TARGETS = {
    "Discord": (("LOCALAPPDATA", "Discord/Update.exe"),),
    "Spotify": (("APPDATA", "Spotify/Spotify.exe"),
                ("LOCALAPPDATA", "Microsoft/WindowsApps/Spotify.exe")),
    "Google Chrome": (("ProgramFiles", "Google/Chrome/Application/chrome.exe"),
                      ("ProgramFiles(x86)", "Google/Chrome/Application/chrome.exe"),
                      ("LOCALAPPDATA", "Google/Chrome/Application/chrome.exe")),
    "Microsoft Edge": (("ProgramFiles(x86)", "Microsoft/Edge/Application/msedge.exe"),
                       ("ProgramFiles", "Microsoft/Edge/Application/msedge.exe")),
    "Firefox": (("ProgramFiles", "Mozilla Firefox/firefox.exe"),
                ("ProgramFiles(x86)", "Mozilla Firefox/firefox.exe")),
    "Brave": (("ProgramFiles", "BraveSoftware/Brave-Browser/Application/brave.exe"),
              ("LOCALAPPDATA", "BraveSoftware/Brave-Browser/Application/brave.exe")),
    "Opera": (("LOCALAPPDATA", "Programs/Opera/launcher.exe"),
              ("ProgramFiles", "Opera/launcher.exe")),
    "VS Code": (("LOCALAPPDATA", "Programs/Microsoft VS Code/Code.exe"),
                ("ProgramFiles", "Microsoft VS Code/Code.exe")),
    "Steam": (("ProgramFiles(x86)", "Steam/steam.exe"), ("ProgramFiles", "Steam/steam.exe")),
    "File Explorer": (("SystemRoot", "explorer.exe"),),
    "Notepad": (("SystemRoot", "System32/notepad.exe"),),
    "Calculator": (("SystemRoot", "System32/calc.exe"),),
}
ALIASES = {name.casefold(): name for name in TARGETS}
ALIASES.update({
    "discord app": "Discord",
    "chrome": "Google Chrome", "edge": "Microsoft Edge", "mozilla firefox": "Firefox",
    "visual studio code": "VS Code", "vscode": "VS Code", "vs-code": "VS Code",
    "explorer": "File Explorer", "windows explorer": "File Explorer", "calc": "Calculator",
    "spotify music": "Spotify", "brave browser": "Brave", "opera browser": "Opera",
})
PROCESS_NAMES = {
    "Discord": "Discord.exe",
    "Spotify": "Spotify.exe",
    "Google Chrome": "chrome.exe",
    "Microsoft Edge": "msedge.exe",
    "Firefox": "firefox.exe",
    "Brave": "brave.exe",
    "Opera": "opera.exe",
    "VS Code": "Code.exe",
}


def requested_app(prompt):
    """Match one explicit command, never a question about status or a quoted instruction."""
    words = " ".join(prompt.casefold().replace(",", " ").split()).strip(" .!?")
    command = re.fullmatch(
        r"(?:(?:hey |hi )?sayona )?(?:(?:can|could|would) you )?(?:please )?"
        r"(?:open|launch|start|bring up) (?:the )?(.+?)(?: app)?(?: for me)?(?: please)?", words)
    return ALIASES.get(command[1]) if command else None


def find_discord():
    """Locate Discord desktop installation across versioned LocalAppData folders, Start Menu, and registry."""
    local_app = os.environ.get("LOCALAPPDATA", "")
    if local_app:
        discord_root = Path(local_app) / "Discord"
        if discord_root.is_dir():
            # Version-changing folders such as app-1.0.9165/Discord.exe (newest first).
            app_exes = sorted(discord_root.glob("app-*/Discord.exe"), reverse=True)
            for exe in app_exes:
                if exe.is_file():
                    return str(exe)
        update_exe = discord_root / "Update.exe"
        if update_exe.is_file():
            return str(update_exe)

    for env_var in ("APPDATA", "ProgramData"):
        base = os.environ.get(env_var, "")
        if not base:
            continue
        programs = Path(base) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
        if programs.is_dir():
            for lnk in sorted(programs.rglob("*Discord*.lnk")):
                if lnk.is_file():
                    return str(lnk)

    if os.name == "nt":
        import winreg
        for root_key, subkey in (
            (winreg.HKEY_CLASSES_ROOT, r"Discord\shell\open\command"),
            (winreg.HKEY_CLASSES_ROOT, r"discord\shell\open\command"),
            (winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\App Paths\Discord.exe"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\Discord.exe"),
        ):
            try:
                with winreg.OpenKey(root_key, subkey) as key:
                    val, _ = winreg.QueryValueEx(key, "")
                    match = re.search(r'"([^"]+Discord[^"]*\.exe)"|(\S+Discord\S*\.exe)', str(val), re.I)
                    if match:
                        exe_path = Path(match.group(1) or match.group(2))
                        if exe_path.is_file():
                            return str(exe_path)
            except OSError:
                pass
        try:
            with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, "discord") as key:
                winreg.QueryValueEx(key, "URL Protocol")
                return "discord:"
        except OSError:
            pass
        try:
            out = subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                 "[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
                 "Get-StartApps | Where-Object { $_.Name -like '*Discord*' } | "
                 "Select-Object -First 1 -ExpandProperty AppID"],
                capture_output=True, text=True, timeout=6,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            ).stdout.strip()
            if out and not re.match(r"https?://", out, re.I):
                return f"shell:AppsFolder\\{out}"
        except (OSError, subprocess.SubprocessError):
            pass
    return None


def installed_target(name):
    if name == "Discord":
        return find_discord()
    for variable, relative in TARGETS.get(name, ()):
        root = os.environ.get(variable)
        if root:
            path = Path(root) / relative
            if path.is_absolute() and path.is_file():
                return str(path)
    # The Store edition registers its own protocol even without a desktop exe.
    if name == "Spotify" and os.name == "nt":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, "spotify") as key:
                winreg.QueryValueEx(key, "URL Protocol")
                return "spotify:"
        except OSError:
            pass
    return None


def is_process_running(image_name):
    """Return True if a Windows process with image_name is currently running."""
    if os.name != "nt" or not image_name:
        return False
    try:
        result = subprocess.run(
            ["tasklist.exe", "/FI", f"IMAGENAME eq {image_name}", "/FO", "CSV", "/NH"],
            capture_output=True, text=True, errors="replace", timeout=4,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return image_name.casefold() in result.stdout.casefold()
    except (OSError, subprocess.SubprocessError):
        return False


def focus_app_window(process_stem):
    """Bring an existing or minimized application window to the foreground."""
    if os.name != "nt" or not process_stem:
        return False
    safe_stem = re.sub(r"[^A-Za-z0-9_.-]", "", process_stem)
    script = (
        "$ErrorActionPreference='SilentlyContinue'; "
        "Add-Type -TypeDefinition 'using System; using System.Runtime.InteropServices; "
        "public static class W32 { "
        "[DllImport(\"user32.dll\")] public static extern bool ShowWindowAsync(IntPtr h, int c); "
        "[DllImport(\"user32.dll\")] public static extern bool SetForegroundWindow(IntPtr h); }'; "
        f"$p = Get-Process -Name '{safe_stem}' | Where-Object {{ $_.MainWindowHandle -ne 0 }} | Select-Object -First 1; "
        "if ($p) { [W32]::ShowWindowAsync($p.MainWindowHandle, 9) | Out-Null; "
        "[W32]::SetForegroundWindow($p.MainWindowHandle) | Out-Null; 'OK' }"
    )
    try:
        res = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True, text=True, timeout=5,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return "OK" in res.stdout
    except (OSError, subprocess.SubprocessError):
        return False


def verify_opened(image_name, timeout=2.5):
    """Poll briefly on the worker thread to confirm the launched process is running."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if is_process_running(image_name):
            return True
        time.sleep(0.25)
    return False


def launch(name):
    if name not in TARGETS:
        return "Choose an app from the Open app menu."
    if os.name != "nt":
        return "The app launcher requires Windows."
    process_image = PROCESS_NAMES.get(name, "")
    if name == "Discord" and is_process_running(process_image):
        if focus_app_window("Discord"):
            return "Opening Discord."
    try:
        target = installed_target(name)
        if not target:
            return f"I couldn't find {name} in its usual Windows locations. Check its installation."
        if name == "Discord" and Path(target).name.casefold() == "update.exe":
            subprocess.Popen(
                [target, "--processStart", "Discord.exe"],
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        else:
            os.startfile(target)
        if name == "Discord" and not verify_opened(process_image):
            return "Discord did not start in time. Check your Discord installation."
    except OSError as error:
        return f"Windows couldn't open {name}. {error.strerror or 'Check the app installation.'}"
    return f"Opening {name}."
