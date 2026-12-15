"""Intelligent browser control, URL-encoded web search, and contextual search follow-ups."""
from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import subprocess
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import webbrowser

from controllers import app_launcher
from tools import assistant_search as search


BROWSER_CHOICES = (
    ("chrome", "Google Chrome"),
    ("edge", "Microsoft Edge"),
    ("firefox", "Firefox"),
    ("brave", "Brave"),
    ("opera", "Opera"),
    ("default", "Default Windows Browser"),
)

_BROWSER_TO_LAUNCHER = {
    "chrome": "Google Chrome",
    "edge": "Microsoft Edge",
    "firefox": "Firefox",
    "brave": "Brave",
    "opera": "Opera",
}

_BROWSER_SYNONYMS = {
    "chrome": "chrome",
    "google chrome": "chrome",
    "the chrome": "chrome",
    "my chrome": "chrome",
    "edge": "edge",
    "microsoft edge": "edge",
    "ms edge": "edge",
    "firefox": "firefox",
    "mozilla firefox": "firefox",
    "brave": "brave",
    "brave browser": "brave",
    "opera": "opera",
    "opera browser": "opera",
    "default browser": "default",
    "default": "default",
}

PLATFORM_URLS = {
    "google": ("https://www.google.com/search", "q", {}),
    "youtube": ("https://www.youtube.com/results", "search_query", {}),
    "github": ("https://github.com/search", "q", {"type": "repositories"}),
    "startech": ("https://www.startech.com.bd/product/search", "search", {}),
    "ryans": ("https://www.ryans.com/search", "q", {}),
    "daraz": ("https://www.daraz.com.bd/catalog/", "q", {}),
    "amazon": ("https://www.amazon.com/s", "k", {}),
    "wikipedia": ("https://en.wikipedia.org/w/index.php", "search", {}),
    "bing": ("https://www.bing.com/search", "q", {}),
    "duckduckgo": ("https://duckduckgo.com/", "q", {}),
}

_PLATFORM_SYNONYMS = {
    "google": "google",
    "youtube": "youtube",
    "yt": "youtube",
    "github": "github",
    "star tech": "startech",
    "startech": "startech",
    "ryans": "ryans",
    "ryans computers": "ryans",
    "ryan's": "ryans",
    "daraz": "daraz",
    "amazon": "amazon",
    "wikipedia": "wikipedia",
    "wiki": "wikipedia",
    "bing": "bing",
    "duckduckgo": "duckduckgo",
}

DIRECT_SITES = {
    "facebook": ("Facebook", "https://www.facebook.com/"),
    "fb": ("Facebook", "https://www.facebook.com/"),
    "gmail": ("Gmail", "https://mail.google.com/"),
    "my gmail": ("Gmail", "https://mail.google.com/"),
    "youtube": ("YouTube", "https://www.youtube.com/"),
    "github": ("GitHub", "https://github.com/"),
    "google": ("Google", "https://www.google.com/"),
    "star tech": ("Star Tech", "https://www.startech.com.bd/"),
    "startech": ("Star Tech", "https://www.startech.com.bd/"),
    "ryans": ("Ryans", "https://www.ryans.com/"),
    "daraz": ("Daraz", "https://www.daraz.com.bd/"),
    "linkedin": ("LinkedIn", "https://www.linkedin.com/"),
    "reddit": ("Reddit", "https://www.reddit.com/"),
    "chatgpt": ("ChatGPT", "https://chatgpt.com/"),
}

_PLATFORM_NAMES = {
    "google": "Google",
    "youtube": "YouTube",
    "github": "GitHub",
    "startech": "Star Tech",
    "ryans": "Ryans",
    "daraz": "Daraz",
    "amazon": "Amazon",
    "wikipedia": "Wikipedia",
    "bing": "Bing",
    "duckduckgo": "DuckDuckGo",
}

_PREFIX_RE = re.compile(
    r"^(?:(?:hey|hi|ok|okay)[,\s]+)*(?:sayona[,\s]+)?(?:(?:can|could|would|will)\s+you\s+)?(?:please\s+)?",
    re.I,
)

_BROWSER_CLAUSE_RE = re.compile(
    r"(?:(?:open|launch|start|use|go\s+to|in|on)\s+(?:the\s+|my\s+)?)"
    r"(google\s+chrome|chrome|microsoft\s+edge|ms\s+edge|edge|mozilla\s+firefox|firefox|brave(?:\s+browser)?|opera(?:\s+browser)?)"
    r"(?:\s+(?:and|then|to|,)\s+|\s+)",
    re.I,
)

_TRAILING_BROWSER_RE = re.compile(
    r"\s+(?:in|on|using|with)\s+(?:the\s+|my\s+)?"
    r"(google\s+chrome|chrome|microsoft\s+edge|ms\s+edge|edge|mozilla\s+firefox|firefox|brave(?:\s+browser)?|opera(?:\s+browser)?)$",
    re.I,
)


@dataclass
class BrowserAction:
    action: str          # "web_search" | "open_url" | "find_and_tell"
    browser: str         # "chrome" | "edge" | "firefox" | "brave" | "opera" | "default"
    platform: str        # "google" | "youtube" | "github" | "startech" | "ryans" | ...
    query: str = ""
    url: str = ""
    site_label: str = ""
    clarification: str = ""


def build_search_url(platform: str, query: str) -> str:
    plat = _PLATFORM_SYNONYMS.get((platform or "google").casefold(), "google")
    base, param, extra = PLATFORM_URLS.get(plat, PLATFORM_URLS["google"])
    params = dict(extra)
    params[param] = " ".join((query or "").split())
    return f"{base}?{urlencode(params)}"


def _clean_query(text: str) -> str:
    q = " ".join((text or "").split()).strip(" .?!,")
    q = re.sub(r"^(?:for|about|me|some|to|the)\s+", "", q, flags=re.I)
    q = re.sub(r"^(?:for|about|me|some|the)\s+", "", q, flags=re.I)
    q = re.sub(r"\s+(?:for me|please|right now|online)$", "", q, flags=re.I)
    return q.strip(" .?!,")


def _extract_browser(text: str, preferred_browser: str = "chrome") -> tuple[str, str, bool]:
    """Return (browser_key, remaining_text, browser_explicitly_mentioned)."""
    m = _BROWSER_CLAUSE_RE.match(text)
    if m:
        b = _BROWSER_SYNONYMS.get(m.group(1).casefold(), preferred_browser)
        return b, text[m.end():].strip(), True
    m2 = _TRAILING_BROWSER_RE.search(text)
    if m2:
        b = _BROWSER_SYNONYMS.get(m2.group(1).casefold(), preferred_browser)
        return b, text[:m2.start()].strip(), True
    return preferred_browser or "chrome", text, False


def _merge_refinement(prev_query: str, qualifier: str) -> str:
    q = _clean_query(qualifier)
    # Remove leading "only", "show me", "ones", etc.
    q = re.sub(r"^(?:only|just|show me|give me|make it)\s+", "", q, flags=re.I)
    q = re.sub(r"\s+ones?$", "", q, flags=re.I).strip()
    if not prev_query:
        return q
    if not q:
        return prev_query
    if q.casefold() in prev_query.casefold():
        return prev_query
    # Insert modifier before generic nouns like "RAM prices", "monitors", "laptops"
    return f"{q} {prev_query}".strip()


def parse_browser_command(
    prompt: str,
    preferred_browser: str = "chrome",
    last_context: dict | None = None,
) -> BrowserAction | None:
    """Deterministically parse browser launching, direct site opening, web searches, and follow-ups."""
    raw = " ".join((prompt or "").split()).strip(" .!?")
    if not raw:
        return None
    text = _PREFIX_RE.sub("", raw).strip()
    if not text:
        return None

    # Never hijack local file/private searches (allow "my Chrome" / "my Gmail")
    if re.search(
        r"\b(?:my\s+(?:files?|documents?|downloads?|desktop|cv|resume|photos?|pictures?)|"
        r"passwords?|passcode|api\s*key|secret\s*token|credentials?|local\s+files?|"
        r"on\s+(?:this|the)\s+(?:pc|computer|laptop))\b|"
        r"[\\@]|[a-z]:/|\.(?:pdf|docx?|xlsx?|pptx?|txt|csv|zip|py|tex|png|jpg)\b",
        text,
        re.I,
    ):
        return None

    ctx = last_context or {}
    last_query = str(ctx.get("query") or "").strip()
    last_platform = str(ctx.get("platform") or "google").strip()
    last_browser = str(ctx.get("browser") or preferred_browser or "chrome").strip()

    browser, rest, explicit_browser = _extract_browser(text, preferred_browser or "chrome")
    rest_low = rest.casefold()

    # 1. Contextual follow-ups when a previous search exists
    if last_query and not explicit_browser:
        # "Search on Star Tech" / "Try Star Tech" / "What about Ryans?"
        plat_names = "|".join(sorted((re.escape(k) for k in _PLATFORM_SYNONYMS), key=len, reverse=True))
        if m_plat := re.fullmatch(
            rf"(?:(?:search|check|try|look)\s+(?:it\s+|that\s+|for\s+it\s+)?(?:on|in)|what\s+about|how\s+about|on)\s+({plat_names})",
            rest_low,
        ):
            plat = _PLATFORM_SYNONYMS[m_plat.group(1).casefold()]
            return BrowserAction(
                action="web_search",
                browser=last_browser,
                platform=plat,
                query=last_query,
                url=build_search_url(plat, last_query),
            )
        # "Only DDR5", "Show me 32GB ones", "Just 144Hz"
        if re.match(r"^(?:only|just)\s+.+$", rest_low) or re.match(r"^(?:show me|give me|make it)\s+.+\s+ones?$", rest_low):
            refined = _merge_refinement(last_query, rest)
            return BrowserAction(
                action="web_search",
                browser=last_browser,
                platform=last_platform,
                query=refined,
                url=build_search_url(last_platform, refined),
            )

    # 2. "Find out and tell me ..." -> retrieve & summarize online info inside Sayona
    if m_tell := re.match(r"^(?:find\s+out\s+and\s+tell\s+me|look\s+up\s+and\s+tell\s+me|tell\s+me\s+about)\s+(.+)$", rest, re.I):
        q = _clean_query(m_tell.group(1))
        if q:
            return BrowserAction(action="find_and_tell", browser=browser, platform="google", query=q)

    # 3. Direct site open: "Open Facebook", "Open my Gmail", "Go to YouTube"
    if m_site := re.fullmatch(r"(?:open|go\s+to|launch|visit)\s+(?:my\s+|the\s+)?(.+?)(?:\s+website|\s+site)?", rest, re.I):
        site_key = m_site.group(1).strip().casefold()
        if site_key in DIRECT_SITES:
            label, url = DIRECT_SITES[site_key]
            return BrowserAction(
                action="open_url",
                browser=browser,
                platform=_PLATFORM_SYNONYMS.get(site_key, site_key),
                url=url,
                site_label=label,
            )

    # 4. Platform + search: "Open YouTube and search for Python tutorials", "Search GitHub for AI assistants"
    plat_names = "|".join(sorted((re.escape(k) for k in _PLATFORM_SYNONYMS), key=len, reverse=True))
    if m_ps := re.match(
        rf"^(?:(?:open|go\s+to|visit)\s+({plat_names})\s+(?:and|to)\s+)?(?:search|find|look\s+up)\s+(?:on\s+)?(?:({plat_names})\s+)?(?:for\s+)?(.+)$",
        rest,
        re.I,
    ):
        p1 = m_ps.group(1) or m_ps.group(2)
        if p1:
            plat = _PLATFORM_SYNONYMS[p1.casefold()]
            q = _clean_query(m_ps.group(3))
            if not q:
                return BrowserAction(
                    action="web_search", browser=browser, platform=plat,
                    clarification=f"What would you like me to search on {_PLATFORM_NAMES.get(plat, plat)}?",
                )
            return BrowserAction(
                action="web_search",
                browser=browser,
                platform=plat,
                query=q,
                url=build_search_url(plat, q),
            )

    # 5. Trailing platform: "Search for RAM prices on Star Tech" or "Search MrBeast channel YouTube"
    if m_trail := re.match(
        rf"^(?:search|find|look\s+up|check)\s+(?:me\s+)?(.+?)\s+(?:(?:on|in)\s+)?({plat_names})$",
        rest,
        re.I,
    ):
        q = _clean_query(m_trail.group(1))
        plat = _PLATFORM_SYNONYMS[m_trail.group(2).casefold()]
        if q:
            return BrowserAction(
                action="web_search",
                browser=browser,
                platform=plat,
                query=q,
                url=build_search_url(plat, q),
            )

    # 6. General web search: "Search for RAM prices", "Look up the current dollar rate",
    #    "Find me some gaming monitors", or after browser clause ("Go to Chrome and find me...")
    m_gen = re.match(
        r"^(?:search(?:\s+(?:the\s+)?(?:web|internet|online|google))?(?:\s+for)?|"
        r"google|look\s+up|find(?:\s+me)?)\s+(.+)$",
        rest,
        re.I,
    )
    if m_gen:
        q = _clean_query(m_gen.group(1))
        # Avoid hijacking local file / sports / weather queries unless a browser was explicitly named
        if not explicit_browser:
            if re.search(r"\b(weather|forecast|temperature|rain|humidity|news|headlines|papers?|studies)\b", q, re.I):
                return None
            if re.search(r"\b(scores?|fixtures?|standings?|table|lineup)\b", q, re.I):
                return None
        if not q:
            return BrowserAction(
                action="web_search", browser=browser, platform="google",
                clarification="What would you like me to search for?",
            )
        target_plat = last_platform if (not explicit_browser and last_platform in PLATFORM_URLS and last_platform != "google") else "google"
        return BrowserAction(
            action="web_search",
            browser=browser,
            platform=target_plat,
            query=q,
            url=build_search_url(target_plat, q),
        )

    # 7. Direct product/price queries without explicit "search" (e.g. "RAM prices", "how much is DDR5 RAM in Bangladesh")
    if m_price := re.match(
        r"^(?:(?:tell\s+me\s+(?:the\s+)?|what(?:'s| is| are)\s+(?:the\s+)?|how\s+much\s+(?:is|are|does|do)\s+(?:a\s+|the\s+)?)?(?:current\s+)?)?"
        r"(.+?(?:\b(?:prices?|cost|rates?)\b|how\s+much).*)$",
        rest,
        re.I,
    ):
        q = _clean_query(m_price.group(1))
        if q and len(q.split()) <= 8:
            return BrowserAction(
                action="web_search",
                browser=browser,
                platform="google",
                query=q,
                url=build_search_url("google", q),
            )
    if m_how := re.match(r"^how\s+much\s+(?:is|are|does|do)\s+(?:a\s+|the\s+)?(.+?)(?:\s+cost)?$", rest, re.I):
        q = _clean_query(m_how.group(1))
        if q and len(q.split()) <= 7:
            return BrowserAction(
                action="web_search",
                browser=browser,
                platform="google",
                query=f"{q} price",
                url=build_search_url("google", f"{q} price"),
            )

    # If user explicitly named a browser and gave a query like "In my Chrome RAM prices"
    if explicit_browser and rest and len(rest.split()) >= 2:
        q = _clean_query(rest)
        if q:
            return BrowserAction(
                action="web_search",
                browser=browser,
                platform="google",
                query=q,
                url=build_search_url("google", q),
            )

    return None


def interpret_browser_with_ollama(
    prompt: str,
    preferred_browser: str = "chrome",
    model: str = "llama3.1:8b",
) -> BrowserAction | None:
    """Use local Ollama to parse messy or self-corrected browser/search commands into validated JSON."""
    system = (
        "Extract a browser/web search intent as JSON ONLY: "
        '{"action":"web_search|open_url|find_and_tell|none","browser":"chrome|edge|firefox|brave|opera|default",'
        '"platform":"google|youtube|github|startech|ryans|daraz|amazon|wikipedia","query":"clean search query","url":""}. '
        "Remove conversational filler words while keeping important search terms. "
        "Return {\"action\":\"none\"} if not a browser or web search request."
    )
    payload = json.dumps({
        "model": model or "llama3.1:8b",
        "stream": False,
        "format": "json",
        "options": {"temperature": 0.0, "num_predict": 140},
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ],
    }).encode("utf-8")
    req = Request("http://127.0.0.1:11434/api/chat", data=payload, headers={"Content-Type": "application/json"})
    try:
        with urlopen(req, timeout=6) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        obj = json.loads(body.get("message", {}).get("content", "{}"))
    except (OSError, URLError, ValueError, TypeError):
        return None
    if not isinstance(obj, dict):
        return None
    act = str(obj.get("action") or "none").strip()
    if act not in {"web_search", "open_url", "find_and_tell"}:
        return None
    browser = _BROWSER_SYNONYMS.get(str(obj.get("browser") or "").casefold(), preferred_browser or "chrome")
    plat = _PLATFORM_SYNONYMS.get(str(obj.get("platform") or "").casefold(), "google")
    query = _clean_query(str(obj.get("query") or ""))
    url = str(obj.get("url") or "").strip()
    if act == "web_search":
        if not query:
            return None
        url = build_search_url(plat, query)
    elif act == "open_url":
        if not search.safe_link(url):
            return None
    return BrowserAction(action=act, browser=browser, platform=plat, query=query, url=url)


def find_browser_exe(browser: str) -> str | None:
    """Locate the installed browser executable path on Windows."""
    target_name = _BROWSER_TO_LAUNCHER.get((browser or "").casefold())
    if not target_name:
        return None
    exe = app_launcher.installed_target(target_name)
    if exe and Path(exe).is_file():
        return exe
    if os.name == "nt":
        import winreg
        exe_names = {
            "chrome": "chrome.exe",
            "edge": "msedge.exe",
            "firefox": "firefox.exe",
            "brave": "brave.exe",
            "opera": "opera.exe",
        }
        img = exe_names.get(browser.casefold(), "")
        if img:
            for root_key in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
                try:
                    with winreg.OpenKey(root_key, rf"Software\Microsoft\Windows\CurrentVersion\App Paths\{img}") as key:
                        val, _ = winreg.QueryValueEx(key, "")
                        p = Path(str(val).strip('"'))
                        if p.is_file():
                            return str(p)
                except OSError:
                    pass
    return None


_ORDINALS = {
    "first": 1, "1st": 1, "one": 1, "1": 1,
    "second": 2, "2nd": 2, "two": 2, "2": 2,
    "third": 3, "3rd": 3, "three": 3, "3": 3,
    "fourth": 4, "4th": 4, "four": 4, "4": 4,
    "fifth": 5, "5th": 5, "five": 5, "5": 5,
    "sixth": 6, "6th": 6, "six": 6, "6": 6,
}


def parse_click_command(
    prompt: str,
    preferred_browser: str = "chrome",
    last_context: dict | None = None,
) -> BrowserAction | None:
    """Parse 'click the first link', 'open the Star Tech link', 'click TechLand BD', etc."""
    raw = " ".join((prompt or "").split()).strip(" .!?")
    if not raw:
        return None
    text = _PREFIX_RE.sub("", raw).strip()
    m = re.fullmatch(
        r"(?:click|press|select|open|follow)\s+(?:on\s+)?(?:the\s+)?(.+?)(?:\s+(?:link|result|website|site|page|one))?",
        text,
        re.I,
    )
    if not m:
        return None
    target = m.group(1).strip().strip("\"'")
    # Only handle if user explicitly said link/result OR an ordinal OR it's a follow-up to a web search
    explicit_link_word = bool(re.search(r"\b(link|result)\b", text, re.I))
    ord_val = _ORDINALS.get(target.casefold())
    if not explicit_link_word and ord_val is None and not (last_context and last_context.get("query")):
        return None
    if not target:
        return None
    browser = (last_context or {}).get("browser") or preferred_browser or "chrome"
    return BrowserAction(
        action="click_link",
        browser=browser,
        platform=(last_context or {}).get("platform") or "google",
        query=str(ord_val) if ord_val is not None else target,
    )


def _uia_click_browser_link(target: str, browser: str = "chrome") -> str | None:
    """Try clicking a visible hyperlink in the active browser window via Windows UI Automation."""
    if os.name != "nt":
        return None
    proc_map = {"chrome": "chrome", "edge": "msedge", "firefox": "firefox", "brave": "brave", "opera": "opera"}
    proc = proc_map.get(browser.casefold(), "chrome")
    safe_target = target.replace("'", "''")
    script = (
        "$ErrorActionPreference='SilentlyContinue'; "
        "Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes; "
        f"$p = Get-Process -Name '{proc}' | Where-Object {{ $_.MainWindowHandle -ne 0 }} | Select-Object -First 1; "
        "if (-not $p) { return }; "
        "$root = [System.Windows.Automation.AutomationElement]::FromHandle($p.MainWindowHandle); "
        "$cond = New-Object System.Windows.Automation.PropertyCondition("
        "[System.Windows.Automation.AutomationElement]::ControlTypeProperty, "
        "[System.Windows.Automation.ControlType]::Hyperlink); "
        "$links = $root.FindAll([System.Windows.Automation.TreeScope]::Descendants, $cond); "
        "$vis = @($links | Where-Object { $_.Current.Name -and $_.Current.Name.Length -gt 2 -and -not $_.Current.IsOffscreen }); "
        "if ($vis.Count -eq 0) { return }; "
        f"$t = '{safe_target}'; "
        "$pick = $null; "
        "if ($t -match '^\\d+$') { $idx = [int]$t - 1; if ($idx -ge 0 -and $idx -lt $vis.Count) { $pick = $vis[$idx] } } "
        "else { $pick = $vis | Where-Object { $_.Current.Name -imatch [regex]::Escape($t) } | Select-Object -First 1 }; "
        "if ($pick) { "
        "$inv = $pick.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern); "
        "if ($inv) { $inv.Invoke(); Write-Output ('CLICKED:' + $pick.Current.Name) } "
        "}"
    )
    try:
        out = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True, text=True, timeout=6,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout.strip()
        if out.startswith("CLICKED:"):
            return out[8:].strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return None


def click_browser_link(
    action: BrowserAction,
    last_hits: list | tuple = (),
    last_context: dict | None = None,
) -> str:
    """Click a link in the active browser via UIA, or resolve & open the matching search result."""
    target = (action.query or "").strip()
    if not target:
        return "Which link would you like me to click?"

    # 1. Try direct UI Automation click on the open browser tab
    clicked_name = _uia_click_browser_link(target, action.browser)
    if clicked_name:
        return f"Opening {clicked_name}."

    # 2. Match against cached hits (ordinal or name/domain)
    hits = list(last_hits or ())
    last_query = str((last_context or {}).get("query") or "").strip()
    if not hits and last_query:
        q_search = last_query if target.isdigit() else f"{last_query} {target}"
        res = search.online(search.Search("web", q_search))
        hits = list(res.hits)

    chosen = None
    if target.isdigit():
        idx = int(target) - 1
        if 0 <= idx < len(hits):
            chosen = hits[idx]
    else:
        t_low = target.casefold()
        for h in hits:
            if t_low in h.title.casefold() or t_low in h.link.casefold() or t_low in h.detail.casefold():
                chosen = h
                break
        if chosen is None and hits:
            chosen = hits[0]

    if chosen and chosen.link and search.safe_link(chosen.link):
        open_act = BrowserAction(
            action="open_url",
            browser=action.browser,
            platform=action.platform,
            url=chosen.link,
            site_label=chosen.title,
        )
        return execute_browser_action(open_act)

    # 3. Known site shortcut fallback (e.g. "Click Star Tech link")
    t_plat = _PLATFORM_SYNONYMS.get(target.casefold())
    if t_plat and last_query:
        return execute_browser_action(BrowserAction(
            action="web_search", browser=action.browser, platform=t_plat,
            query=last_query, url=build_search_url(t_plat, last_query),
        ))
    if target.casefold() in DIRECT_SITES:
        label, url = DIRECT_SITES[target.casefold()]
        return execute_browser_action(BrowserAction(
            action="open_url", browser=action.browser, platform=target.casefold(),
            url=url, site_label=label,
        ))

    return f"I couldn't find a link matching {target}."


def execute_browser_action(action: BrowserAction) -> str:
    """Open the validated URL directly in the requested browser (new tab if already running)."""
    if action.clarification:
        return action.clarification
    if not action.url or not search.safe_link(action.url):
        return "I couldn't build a safe web link for that request."

    b_key = (action.browser or "chrome").casefold()
    b_label = dict(BROWSER_CHOICES).get(b_key, "Chrome")
    exe = find_browser_exe(b_key) if b_key != "default" else None

    if exe:
        args = [exe]
        proc_name = Path(exe).name
        if b_key in {"chrome", "edge", "brave", "opera"}:
            if app_launcher.is_process_running(proc_name):
                args.append("--new-tab")
            elif b_key == "chrome":
                args.append("--force-renderer-accessibility")
        elif b_key == "firefox" and app_launcher.is_process_running(proc_name):
            args.append("-new-tab")
        args.append(action.url)
        try:
            subprocess.Popen(
                args,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except OSError:
            webbrowser.open_new_tab(action.url)
            b_label = "your browser"
    else:
        webbrowser.open_new_tab(action.url)
        if b_key != "default":
            b_label = "your default browser"

    if action.action == "open_url":
        return f"Opening {action.site_label or action.platform} in {b_label}."
    plat_name = _PLATFORM_NAMES.get(action.platform, action.platform.title())
    return f"Searching {plat_name} for {action.query} in {b_label}."
