"""Research & Fact-Check Agent using arXiv, Crossref, OpenAlex, and Wikipedia (no fabricated citations)."""
from __future__ import annotations

import json
import re
from urllib.parse import quote_plus
import xml.etree.ElementTree as ET

import requests

from agents.base_agent import AgentRequest, AgentResponse, BaseAgent
from core.permission_manager import PermissionManager


def search_arxiv(query: str, limit: int = 4) -> list[dict]:
    url = f"http://export.arxiv.org/api/query?search_query=all:{quote_plus(query)}&start=0&max_results={limit}"
    resp = requests.get(url, timeout=8)
    resp.raise_for_status()
    root = ET.fromstring(resp.text)
    ns = {"a": "http://www.w3.org/2005/Atom"}
    out = []
    for entry in root.findall("a:entry", ns):
        title = " ".join((entry.findtext("a:title", "", ns) or "").split())
        summary = " ".join((entry.findtext("a:summary", "", ns) or "").split())[:320]
        link = entry.findtext("a:id", "", ns).strip()
        pub = (entry.findtext("a:published", "", ns) or "")[:4]
        authors = [a.findtext("a:name", "", ns) for a in entry.findall("a:author", ns)[:3]]
        if title:
            out.append({"title": title, "year": pub, "authors": ", ".join(authors), "summary": summary, "url": link, "source": "arXiv"})
    return out


def search_openalex(query: str, limit: int = 4) -> list[dict]:
    url = f"https://api.openalex.org/works?search={quote_plus(query)}&per-page={limit}"
    resp = requests.get(url, timeout=8)
    resp.raise_for_status()
    data = json.loads(resp.text)
    out = []
    for w in data.get("results", []):
        title = (w.get("title") or "").strip()
        year = str(w.get("publication_year") or "")
        doi = w.get("doi") or w.get("id") or ""
        if title:
            out.append({"title": title, "year": year, "authors": "", "summary": "", "url": doi, "source": "OpenAlex"})
    return out


class ResearchAgent(BaseAgent):
    name = "research_agent"
    display_name = "Research & Fact-Check"
    status_label = "Researching"
    description = "Searches arXiv, OpenAlex, and verified references for papers, datasets, and fact-checks."
    capabilities = ("arxiv_papers", "openalex_papers", "datasets", "fact_check", "methodology_compare")

    def __init__(self, model_manager=None):
        self.model_manager = model_manager

    def can_handle(self, prompt: str, intent: str = "") -> bool:
        if intent == "research_task":
            return True
        low = (prompt or "").casefold()
        return bool(re.search(
            r"\b(recent research papers?|arxiv|openalex|crossref|feature fusion|"
            r"research gaps?|datasets? related|verify whether|fact.?check|"
            r"compare.*methodolog|compare these.*papers?)\b",
            low,
        ))

    def handle(self, request: AgentRequest) -> AgentResponse:
        clean_q = re.sub(
            r"^(?:find|search|get|show me|locate|verify whether)\s+(?:recent\s+)?(?:research\s+)?(?:papers?\s+(?:on|about|related to)\s+)?",
            "",
            request.prompt.strip(),
            flags=re.I,
        ).strip(" .?!")
        papers: list[dict] = []
        try:
            papers.extend(search_arxiv(clean_q, limit=3))
        except Exception:
            pass
        if len(papers) < 3:
            try:
                papers.extend(search_openalex(clean_q, limit=3))
            except Exception:
                pass

        if not papers:
            return AgentResponse(
                self.name,
                f"I couldn't retrieve verified papers for '{clean_q}'. Check your internet connection and try again.",
                status="unavailable",
            )

        sources = [(f"{p['title']} ({p['source']} {p['year']})", p["url"]) for p in papers[:5] if p.get("url")]
        facts = "\n".join(
            f"- {PermissionManager.sanitize_untrusted(p['title'], 140)} ({p['source']} {p['year']}): {PermissionManager.sanitize_untrusted(p['summary'], 220)}"
            for p in papers[:4]
        )
        if self.model_manager:
            try:
                model = self.model_manager.select_model("general")
                ans = self.model_manager.chat([
                    {"role": "system", "content": (
                        "Synthesize these verified academic papers concisely in 2-3 sentences. "
                        "Never invent authors, DOIs, or findings not present in the provided list."
                    )},
                    {"role": "user", "content": f"Question: {request.prompt}\n\nVerified papers:\n{facts}"},
                ], model=model, max_tokens=220)
                if ans:
                    return AgentResponse(self.name, ans, sources=sources, data={"papers": papers[:5]})
            except Exception:
                pass

        top = papers[0]
        return AgentResponse(
            self.name,
            f"Found {len(papers)} papers. Top match: {top['title']} ({top['source']} {top['year']}).",
            sources=sources,
            data={"papers": papers[:5]},
        )
