"""Explicit, read-only lookups for Sayona. Chat and PC data stay out of web requests."""
from collections import deque
from dataclasses import dataclass
from html import unescape
import json
import os
from pathlib import Path
import re
import time
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET


@dataclass(frozen=True)
class Search:
    kind: str
    query: str


@dataclass(frozen=True)
class Hit:
    title: str
    detail: str
    link: str = ""
    path: Path | None = None

    def line(self, index):
        domain = urlsplit(self.link).hostname if self.link else ""
        source = f"   ·   {domain}" if domain else ""
        return f"{index}. {self.title}{source}\n{self.detail}".strip()


@dataclass(frozen=True)
class Results:
    message: str
    hits: list[Hit]


PREFIX = r"^(?:(?:hey |hi )?sayona[, ]+)?(?:(?:can|could|would|will) you )?(?:please )?"
PRIVATE = re.compile(
    r"\b(?:my|our|myself|desktop|downloads|documents|onedrive|passwords?|passcode|api key|"
    r"secret|credentials?|private|local files?|on (?:this|the) (?:pc|computer|laptop))\b"
    r"|[\\@]|[a-z]:/|(?:^|\s)[~/]|\.(?:pdf|docx?|xlsx?|pptx?|txt|csv|zip|py|tex|png|jpg)\b", re.I)
LOOKUP = r"(?:find|locate|look for|look up|search(?: for)?|retrieve)(?: me)?"
TYPE = r"(?:files?|folders?|documents?|pdfs?|spreadsheets?|presentations?)"
ORDINALS = ["first", "second", "third", "fourth", "fifth"]


def clean_prompt(prompt):
    text = " ".join(prompt.split()).strip(" ?!.")
    return re.sub(PREFIX, "", text, flags=re.I)


def parse(prompt):
    text = clean_prompt(prompt)
    explicit = re.fullmatch(
        r"(?:search (?:the )?(?:web|internet|net|online)|(?:web|google) search|google|"
        r"look (?:it )?up online|find online)(?: for)?[: ]+(.+)", text, re.I)
    if not explicit:
        explicit = re.fullmatch(LOOKUP + r" (.+?) (?:online|on (?:the )?(?:web|internet|google))", text, re.I)
    if explicit:
        term = explicit[1].strip()
        # Never put a pasted Windows path or a credential into a provider URL.
        if re.search(r"[\\@]|[a-z]:/|\b(password|passcode|api key|secret token|credentials?)\b", term, re.I):
            return Search("private", "")
        return Search("web", term)
    local = re.fullmatch(r"(?:search (?:my |this )?(?:pc|computer|laptop|files|downloads|documents|desktop)"
                         r"(?: folder)?(?: for)?[: ]+)(.+)", text, re.I)
    if local:
        return Search("files", local[1])
    match = re.fullmatch(LOOKUP + r" (.+)", text, re.I)
    where = re.fullmatch(r"(?:where (?:is|are)|where did i save|show me|list) (.+)", text, re.I)
    term = (match or where)[1] if match or where else text
    if (match or where) and (PRIVATE.search(term) or re.search(r"\b" + TYPE + r"\b", term, re.I)):
        term = re.sub(r"^(?:all )?(?:my |a |the |our )?", "", term, flags=re.I)
        term = re.sub(r"^(?:files?|documents?) (?:called |named |containing |about |for )?", "", term, flags=re.I)
        term = re.sub(r" (?:on|in|from) (?:my |this |the )?(?:pc|laptop|computer|desktop|downloads|documents)(?: folder)?$", "", term, flags=re.I)
        return Search("files", term)
    if PRIVATE.search(term):
        return None
    papers = re.fullmatch(r"(?:(?:show me|give me|get me) )?(?:(?:latest|recent|some|a|the) )*"
                          r"(?:(?:academic|research|scientific) )?(?:papers?|studies|articles|publications) "
                          r"(?:about|on|for|related to) (.+)", term, re.I)
    if papers and (match or re.match(r"show me|give me|get me|research papers", text, re.I)):
        return Search("papers", papers[1])
    news = re.fullmatch(r"(?:(?:what(?:'s| is| are)|show me|give me|get me|tell me) )?(?:the )?"
                        r"(?:latest |recent |breaking |today's )?(?:news|headlines|updates) "
                        r"(?:about|on|for|from|in) (.+)", term, re.I)
    if news:
        return Search("news", news[1])
    if match:
        if re.match(r"(?:latest |recent )?.+ (?:news|headlines)$", term, re.I):
            return Search("news", term)
        return Search("web", term)
    return None


def result_number(prompt, count):
    text = clean_prompt(prompt).casefold()
    action = re.fullmatch(r"(?:open|show|visit|reveal|go to) (?:the )?"
                          r"(?:(?:result|link|file|source|paper|number) )?#?"
                          r"(first|second|third|fourth|fifth|last|\d{1,2})(?:st|nd|rd|th)?"
                          r"(?: one| result| link| file| source| paper)?", text)
    if not action:
        return None
    index = action[1]
    if index in ORDINALS:
        return ORDINALS.index(index) + 1
    return count if index == "last" else int(index)


def safe_link(url):
    try:
        parts = urlsplit(url)
        return (parts.scheme in ("https", "http") and bool(parts.hostname) and not parts.username
                and not parts.password and not re.search(r"[\s\\\x00-\x1f]", url))
    except ValueError:
        return False


def plain(value, limit=300):
    value = unescape(re.sub(r"<[^>]+>", " ", str(value)))
    return " ".join(value.split())[:limit]


def fetch(url):
    request = Request(url, headers={"User-Agent": "Sayona/1.0 (Windows desktop assistant)"})
    with urlopen(request, timeout=7) as response:
        return response.read(2_000_000)


def rss_results(data):
    for item in ET.fromstring(data).findall("./channel/item"):
        title = plain(item.findtext("title", ""), 160)
        url = item.findtext("link", "").strip()
        if not title or not safe_link(url):
            continue
        source = plain(item.findtext("source", ""))
        if source:
            detail = " · ".join(filter(None, [source, item.findtext("pubDate", "")]))
        else:
            detail = plain(item.findtext("description", ""))
        yield Hit(title, detail, url)


def wiki_results(query):
    params = urlencode({"action": "query", "format": "json", "list": "search", "srsearch": query, "srlimit": 5})
    data = json.loads(fetch("https://en.wikipedia.org/w/api.php?" + params))
    for doc in data["query"]["search"]:
        yield Hit(plain(doc["title"]), plain(doc["snippet"]),
                  "https://en.wikipedia.org/?curid=" + str(int(doc["pageid"])))


def paper_results(query):
    params = urlencode({"query.bibliographic": query, "rows": 8, "filter": "type:journal-article"})
    data = json.loads(fetch("https://api.crossref.org/works?" + params))
    for doc in data["message"]["items"]:
        title = (doc.get("title") or [""])[0]
        doi = doc.get("DOI", "")
        if not title or not doi:
            continue
        year = (doc.get("published", {}).get("date-parts") or [[""]])[0][0]
        journal = (doc.get("container-title") or [""])[0]
        detail = " · ".join(filter(None, [str(year), plain(journal, 100), doi]))
        yield Hit(plain(title, 195), detail, "https://doi.org/" + doi)


def online(request):
    query = request.query.strip()
    if not query or len(query) > 350:
        return Results("Use a short search phrase of up to 350 characters.", [])
    if request.kind == "news":
        url = "https://news.google.com/rss/search?" + urlencode(
            {"q": query, "hl": "en", "gl": "BD", "ceid": "BD:en"})
        sources = [("Google News", lambda: rss_results(fetch(url)))]
    elif request.kind == "papers":
        sources = [("Crossref", lambda: paper_results(query))]
    elif request.kind == "web":
        url = "https://www.bing.com/search?" + urlencode({"q": query, "format": "rss"})
        sources = [("Bing", lambda: rss_results(fetch(url))), ("Wikipedia", lambda: wiki_results(query))]
    else:
        return Results("I kept that search local. Use Find my file followed by its name.", [])
    failed = False
    for provider, get_hits in sources:
        hits, seen = [], set()
        try:
            for hit in get_hits():
                if safe_link(hit.link) and hit.link not in seen:
                    hits.append(hit)
                    seen.add(hit.link)
                if len(hits) == 5:
                    break
        except (OSError, ValueError, ET.ParseError, TypeError, KeyError, IndexError):
            failed = True
        if hits:
            top_domain = urlsplit(hits[0].link).hostname or ""
            top_domain = re.sub(r"^www\.", "", top_domain)
            if request.kind == "news":
                src = hits[0].detail.split(" · ")[0].strip() or top_domain or "news sources"
                return Results(f'Top news for “{query}” from {src}: {hits[0].title}.', hits)
            if provider == "Wikipedia":
                return Results(f'Wikipedia results for “{query}”. Double-click a source or say “open result 1”.', hits)
            src_note = f" from {top_domain}" if top_domain else ""
            return Results(f'Found {len(hits)} results for “{query}”{src_note}. Double-click a source or say “open result 1”.', hits)
    if failed:
        return Results("Search is unavailable. Check your connection and try again. Local chat still works.", [])
    return Results(f'I found no results for “{query}”. Try a shorter phrase.', [])


def folders():
    home = Path.home()
    roots = [home / name for name in ("Desktop", "Documents", "Downloads")]
    if os.environ.get("OneDrive"):
        roots.extend(Path(os.environ["OneDrive"]) / name for name in ("Desktop", "Documents"))
    return list(dict.fromkeys(roots))


def is_redirect(path):
    return path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction())


def files(query, roots=None):
    """Bound name-only search. Do not read contents or traverse junctions."""
    pending = deque(folders() if roots is None else roots)
    term = query.casefold().strip(' "“”')
    directories = bool(re.search(r"\bfolders?\b", term))
    extensions = set()
    types = {"pdf": ("pdf",), "spreadsheet": ("xls", "xlsx", "csv"), "excel": ("xls", "xlsx"),
             "presentation": ("pptx", "ppt"), "word document": ("doc", "docx")}
    for label, suffixes in types.items():
        pattern = rf"\b{label}s?\b"
        if not directories and re.search(pattern, term):
            extensions.update(suffixes)
            term = re.sub(pattern, " ", term)
    tokens = [word for word in re.findall(r"\w+", term.replace("_", " "))
              if word not in ("documents", "document", "files", "file", "named", "called", "the", "my", "folder", "folders",
                              "latest", "recent", "from", "on", "containing", "about", "all")]
    if not tokens and not extensions:
        return Results("What filename should I look for? Try “Find my CV” or “Find my statistics PDF”.", [])
    deadline = time.monotonic() + 5
    count, partial, matches = 0, False, []
    while pending:
        directory = pending.popleft()
        if time.monotonic() > deadline or count >= 40000:
            partial = True
            break
        try:
            if is_redirect(directory) or not directory.is_dir():
                continue
            for path in directory.iterdir():
                count += 1
                if count > 40000 or time.monotonic() > deadline:
                    partial = True
                    break
                if path.name.startswith((".", "~", "$")) or is_redirect(path):
                    continue
                name = path.name.casefold()
                if path.is_dir():
                    if name not in ("node_modules", "venv", "__pycache__", "appdata"):
                        pending.append(path)
                        if directories and all(word in name for word in tokens):
                            matches.append((path.stat().st_mtime, path))
                    continue
                if directories:
                    continue
                if extensions and path.suffix[1:].lower() not in extensions:
                    continue
                if all(word in name for word in tokens) and path.is_file():
                    matches.append((path.stat().st_mtime, path))
        except OSError:
            partial = True
    hits = [Hit(path.name, str(path.parent), path=path)
            for _, path in sorted(matches, key=lambda pair: pair[0], reverse=True)[:5]]
    scope = "Desktop, Documents and Downloads"
    msg = (f"Matches in {scope}, newest first. Double-click to show in File Explorer."
           if hits else f"No matching filenames found in {scope}. Try part of the name.")
    if partial:
        msg += " Some locations could not be checked."
    return Results(msg, hits)
