"""Optional OpenAI (GPT) and Google Gemini providers with local Ollama fallback and adaptive learning."""
from __future__ import annotations

import json
import re
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


PROVIDER_CHOICES = (
    ("ollama", "Local Ollama only (Offline / Default)"),
    ("auto", "Auto (Linked GPT/Gemini, Ollama fallback)"),
    ("openai", "OpenAI (ChatGPT / GPT)"),
    ("gemini", "Google Gemini"),
)


def openai_reply(messages: list[dict], api_key: str, model: str = "gpt-4o-mini") -> str:
    key = (api_key or "").strip()
    if not key:
        raise ValueError("OpenAI API key is not configured.")
    payload = json.dumps({
        "model": model or "gpt-4o-mini",
        "messages": messages,
        "temperature": 0.5,
        "max_tokens": 350,
    }).encode("utf-8")
    req = Request(
        "https://api.openai.com/v1/chat/completions",
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {key}",
        },
    )
    with urlopen(req, timeout=20) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    return body["choices"][0]["message"]["content"].strip()


def gemini_reply(messages: list[dict], api_key: str, model: str = "gemini-2.5-flash") -> str:
    key = (api_key or "").strip()
    if not key:
        raise ValueError("Gemini API key is not configured.")
    system_parts = [m["content"] for m in messages if m.get("role") == "system" and m.get("content")]
    contents = []
    for m in messages:
        role = m.get("role")
        if role == "system":
            continue
        g_role = "model" if role == "assistant" else "user"
        contents.append({"role": g_role, "parts": [{"text": m.get("content", "")}]})
    body_obj: dict = {
        "contents": contents,
        "generationConfig": {"temperature": 0.5, "maxOutputTokens": 350},
    }
    if system_parts:
        body_obj["systemInstruction"] = {"parts": [{"text": "\n".join(system_parts)}]}
    mdl = (model or "gemini-2.5-flash").strip()
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{mdl}:generateContent?key={key}"
    req = Request(url, data=json.dumps(body_obj).encode("utf-8"), headers={"Content-Type": "application/json"})
    with urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    candidates = data.get("candidates") or []
    parts = (candidates[0].get("content") or {}).get("parts") or [] if candidates else []
    text = "".join(p.get("text", "") for p in parts).strip()
    if not text:
        raise ValueError("Empty Gemini response.")
    return text


def smart_reply(
    messages: list[dict],
    provider: str,
    ollama_fn,
    openai_key: str = "",
    gemini_key: str = "",
    openai_model: str = "gpt-4o-mini",
    gemini_model: str = "gemini-2.5-flash",
) -> str:
    """Route to linked GPT/Gemini or local Ollama, falling back to Ollama on any error."""
    prov = (provider or "ollama").strip().casefold()
    if prov == "openai" or (prov == "auto" and openai_key.strip()):
        try:
            return openai_reply(messages, openai_key, model=openai_model)
        except (OSError, URLError, HTTPError, ValueError, KeyError, IndexError):
            if prov == "openai" and not ollama_fn:
                return "OpenAI is unavailable. Check your API key and internet connection."
    if prov == "gemini" or (prov == "auto" and gemini_key.strip()):
        try:
            return gemini_reply(messages, gemini_key, model=gemini_model)
        except (OSError, URLError, HTTPError, ValueError, KeyError, IndexError):
            if prov == "gemini" and not ollama_fn:
                return "Gemini is unavailable. Check your API key and internet connection."
    return ollama_fn(messages)


def learn_from_interaction(long_term_memory, prompt: str) -> None:
    """Passively adapt response style/preferences from natural user feedback (never storing secrets)."""
    if long_term_memory is None or not prompt:
        return
    if long_term_memory.is_sensitive(prompt):
        return
    low = " ".join(prompt.casefold().split())
    if re.search(r"\b(be more concise|shorter answers?|keep it short|too long)\b", low):
        long_term_memory.set_memory("response_style", "concise, 1-2 short sentences", category="learned")
    elif re.search(r"\b(give me more detail|be more detailed|explain in detail)\b", low):
        long_term_memory.set_memory("response_style", "detailed when asked", category="learned")
    elif m := re.match(r"^(?:please\s+)?call me\s+([A-Za-z][A-Za-z\s]{1,24})$", prompt.strip(), re.I):
        long_term_memory.set_memory("user_name", m.group(1).strip(), category="learned")
