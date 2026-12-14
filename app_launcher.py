"""Local Windows app launching. Only fixed targets can be sent to the shell."""
import os
from pathlib import Path
import re


# Resolve installed programs without searching the current working directory.
TARGETS = {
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
    "chrome": "Google Chrome", "edge": "Microsoft Edge", "mozilla firefox": "Firefox",
    "visual studio code": "VS Code", "vscode": "VS Code", "vs-code": "VS Code",
    "explorer": "File Explorer", "windows explorer": "File Explorer", "calc": "Calculator",
    "spotify music": "Spotify", "brave browser": "Brave", "opera browser": "Opera",
})


def requested_app(prompt):
    """Match one explicit command, never a question about status or a quoted instruction."""
    words = " ".join(prompt.casefold().replace(",", " ").split()).strip(" .!?")
    command = re.fullmatch(
        r"(?:(?:hey |hi )?sayona )?(?:(?:can|could|would) you )?(?:please )?"
        r"(?:open|launch|start) (?:the )?(.+?)(?: app)?(?: for me)?(?: please)?", words)
    return ALIASES.get(command[1]) if command else None


def installed_target(name):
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


def launch(name):
    if name not in TARGETS:
        return "Choose an app from the Open app menu."
    if os.name != "nt":
        return "The app launcher requires Windows."
    try:
        target = installed_target(name)
        if not target:
            return f"I couldn't find {name} in its usual Windows locations. Check its installation."
        os.startfile(target)
    except OSError as error:
        return f"Windows couldn't open {name}. {error.strerror or 'Check the app installation.'}"
    return f"Opening {name}."
