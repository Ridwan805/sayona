"""Structured natural-language intent interpretation with Ollama llama3.1:8b and contextual memory."""
from dataclasses import dataclass, field
from datetime import datetime, timedelta
import json
import re
from urllib.error import URLError
from urllib.request import Request, urlopen

from memory.memory_store import LongTermMemory, ShortTermMemory, parse_memory_command


ALLOWED_INTENTS = frozenset({
    "open_application",
    "close_application",
    "minimize_application",
    "maximize_application",
    "focus_application",
    "weather_query",
    "sports_query",
    "music_control",
    "reminders_query",
    "add_reminder",
    "news_query",
    "pc_status",
    "memory_command",
    "sleep_listening",
    "multi_action",
    "chat",
})


@dataclass
class IntentResult:
    intent: str
    args: dict = field(default_factory=dict)
    confidence: float = 1.0
    needs_confirm: bool = False
    clarification: str = ""
    actions: list["IntentResult"] = field(default_factory=list)


_SLEEP_PHRASES = re.compile(
    r"^(?:stop listening|go to sleep|sleep now|that'?s all(?: for now)?|standby|mute yourself)$",
    re.IGNORECASE,
)


def _fast_contextual_intent(
    prompt: str,
    short_term: ShortTermMemory,
    long_term: LongTermMemory | None = None,
) -> IntentResult | None:
    text = " ".join((prompt or "").split()).strip()
    if not text:
        return None
    low = text.casefold().rstrip(".!?")

    # 1. Sleep / pause listening
    if _SLEEP_PHRASES.match(low):
        return IntentResult(intent="sleep_listening", confidence=1.0)

    # 2. Memory commands ("Remember that...", "What do you remember...", "Forget...")
    mem = parse_memory_command(text)
    if mem is not None:
        return IntentResult(intent="memory_command", args=mem, confidence=1.0)

    # 3. Pending clarification confirmation ("yes", "yeah", "do it", "confirm")
    if short_term.pending_clarification:
        if low in {"yes", "yeah", "yep", "sure", "do it", "confirm", "go ahead", "please do", "ok", "okay"}:
            pend = short_term.pending_clarification
            return IntentResult(
                intent=pend.get("intent", "chat"),
                args=dict(pend.get("args") or {}),
                confidence=1.0,
                needs_confirm=False,
            )
        if low in {"no", "nope", "cancel", "never mind", "nevermind", "don't", "stop"}:
            return IntentResult(intent="chat", args={"direct_reply": "Cancelled."}, confidence=1.0)

    # 4. Indirect application close ("I don't need Discord anymore", "Done with Spotify")
    if m := re.match(
        r"^(?:i\s+don'?t\s+need|i'?m\s+done\s+with|get\s+rid\s+of|you\s+can\s+close)\s+(.+?)(?:\s+anymore|\s+now|\s+please)?$",
        low,
    ):
        target = m.group(1).strip()
        if target in {"it", "that", "this", "that app"}:
            target = short_term.last_app
        if not target:
            return IntentResult(
                intent="close_application",
                args={"app": ""},
                confidence=0.4,
                needs_confirm=True,
                clarification="Which application would you like me to close?",
            )
        return IntentResult(
            intent="close_application",
            args={"app": target},
            confidence=0.75,
            needs_confirm=True,
            clarification=f"Should I close {target.title()}?",
        )

    # 5. Pronoun or recent-app control ("Close it", "Close the application I just opened", "Minimize it", etc.)
    if m := re.match(
        r"^(?:(?:can|could|would|will)\s+you\s+)?(?:please\s+)?"
        r"(close|exit|quit|shut\s+down|shutdown|turn\s+off|minimize|minimise|maximize|maximise|restore|focus|switch\s+to|open)"
        r"\s+(?:the\s+)?(?:it|that|that\s+app|this\s+app|(?:app|application|program)\s+(?:i\s+)?(?:just\s+)?(?:opened|launched|started)|last\s+(?:app|application))"
        r"(?:\s+for\s+me)?(?:\s+please)?$",
        low,
    ):
        verb = re.sub(r"\s+", " ", m.group(1))
        target = short_term.last_app
        if not target:
            return IntentResult(
                intent="chat",
                args={"direct_reply": "Which application do you mean?"},
                confidence=0.4,
            )
        intent_map = {
            "close": "close_application",
            "exit": "close_application",
            "quit": "close_application",
            "shut down": "close_application",
            "shutdown": "close_application",
            "turn off": "close_application",
            "minimize": "minimize_application",
            "minimise": "minimize_application",
            "maximize": "maximize_application",
            "maximise": "maximize_application",
            "restore": "focus_application",
            "focus": "focus_application",
            "switch to": "focus_application",
            "open": "open_application",
        }
        return IntentResult(
            intent=intent_map[verb],
            args={"app": target},
            confidence=0.95,
            needs_confirm=False,
        )

    # 6. Indirect weather ("Do I need an umbrella today?", "Will I get wet?")
    if re.search(r"\b(umbrella|raincoat|get wet|need a jacket|chilly|freezing)\b", low):
        city = short_term.last_weather_location or (long_term.get_memory("preferred_city", "Dhaka") if long_term else "Dhaka")
        q = f"Will it rain in {city}?" if re.search(r"\b(umbrella|raincoat|get wet)\b", low) else f"What's the weather in {city}?"
        return IntentResult(intent="weather_query", args={"query": q, "location": city}, confidence=0.95)

    # 7. Contextual "What about tomorrow?" / "What about tonight?"
    if re.match(r"^(?:what|how)\s+about\s+(tomorrow|tonight|this weekend|yesterday)\b", low):
        when = re.search(r"(tomorrow|tonight|this weekend|yesterday)", low).group(1)
        if short_term.current_topic == "sports" or when == "yesterday":
            teams = " ".join(short_term.last_sports_teams) or (long_term.get_memory("favorite_teams", "") if long_term else "")
            q = f"{teams} matches {when}".strip()
            return IntentResult(intent="sports_query", args={"query": q}, confidence=0.9)
        city = short_term.last_weather_location or (long_term.get_memory("preferred_city", "Dhaka") if long_term else "Dhaka")
        return IntentResult(intent="weather_query", args={"query": f"weather in {city} {when}", "location": city}, confidence=0.9)

    # 8. Contextual sports follow-up ("Who won yesterday?", "Any matches today?")
    if re.search(r"\b(who won|did they win|what was the score|final score)\b", low):
        teams = " ".join(short_term.last_sports_teams) or (long_term.get_memory("favorite_teams", "") if long_term else "")
        when = "yesterday" if "yesterday" in low else "recent"
        q = f"{teams} results {when}".strip()
        return IntentResult(intent="sports_query", args={"query": q}, confidence=0.9)

    # 9. Contextual music replay ("Play that song again", "Replay it")
    if re.search(r"\b(play that(?: song| track)? again|replay(?: it| that)?|play it again)\b", low):
        if short_term.last_music_query:
            return IntentResult(intent="music_control", args={"query": f"play {short_term.last_music_query}"}, confidence=0.95)
        return IntentResult(intent="music_control", args={"query": "resume"}, confidence=0.8)

    # 10. Tasks / reminders ("What am I supposed to do today?", "What's on my schedule?")
    if re.search(r"\b(supposed to do today|my tasks|my schedule|pending tasks|my reminders|upcoming reminders)\b", low):
        return IntentResult(intent="reminders_query", args={"query": text}, confidence=0.95)

    # 11. Add / set reminder ("Remind me to call mom at 5 pm", "Set a reminder to ...")
    rem = parse_reminder_command(text)
    if rem is not None:
        title, due_ts = rem
        return IntentResult(intent="add_reminder", args={"title": title, "due": due_ts}, confidence=0.95)

    return None


def parse_reminder_command(text: str, now: datetime | None = None) -> tuple[str, int] | None:
    """Parse natural reminder creation commands into (title, unix_timestamp)."""
    raw = " ".join((text or "").split()).strip().rstrip(".!?")
    m = re.match(
        r"^(?:please\s+)?(?:remind\s+me\s+(?:to|about|that)?|set\s+(?:a\s+)?reminder\s+(?:to|for|about)?|add\s+(?:a\s+)?reminder\s+(?:to|for|about)?)\s+(.+)$",
        raw,
        re.IGNORECASE,
    )
    if not m:
        return None
    body = m.group(1).strip()
    if not body:
        return None
    ref = now or datetime.now()

    # Relative time: "in 30 minutes", "in 2 hours"
    rel = re.search(r"\s+in\s+(\d+)\s+(minutes?|mins?|hours?|hrs?)$", body, re.IGNORECASE)
    if rel:
        qty = int(rel.group(1))
        unit = rel.group(2).casefold()
        delta = timedelta(hours=qty) if unit.startswith(("h",)) else timedelta(minutes=qty)
        title = body[:rel.start()].strip() or "Reminder"
        return title, int((ref + delta).timestamp())

    # Clock time: "(today|tomorrow)? (at)? HH(:MM)? (am|pm)?"
    tm = re.search(
        r"(?:\s+(today|tomorrow))?\s+(?:at\s+)?(\d{1,2})(?::(\d{2}))?\s*(a\.?m\.?|p\.?m\.?)?(?:\s+(today|tomorrow))?$",
        body,
        re.IGNORECASE,
    )
    if tm and (tm.group(4) or tm.group(3) or " at " in body[tm.start():].lower()):
        day_word = (tm.group(1) or tm.group(5) or "").casefold()
        hour = int(tm.group(2))
        minute = int(tm.group(3) or 0)
        ampm = (tm.group(4) or "").replace(".", "").casefold()
        if ampm == "pm" and hour < 12:
            hour += 12
        elif ampm == "am" and hour == 12:
            hour = 0
        if 0 <= hour <= 23 and 0 <= minute <= 59:
            target = ref.replace(hour=hour, minute=minute, second=0, microsecond=0)
            if day_word == "tomorrow" or (day_word != "today" and target <= ref):
                target += timedelta(days=1)
            title = body[:tm.start()].strip() or "Reminder"
            return title, int(target.timestamp())

    # "tomorrow" without clock time -> 9:00 AM tomorrow
    if re.search(r"\btomorrow$", body, re.IGNORECASE):
        title = re.sub(r"\s+tomorrow$", "", body, flags=re.IGNORECASE).strip() or "Reminder"
        target = (ref + timedelta(days=1)).replace(hour=9, minute=0, second=0, microsecond=0)
        return title, int(target.timestamp())

    # No time given -> default 1 hour from now
    return body, int((ref + timedelta(hours=1)).timestamp())


def _validate_llm_json(raw_obj: dict) -> IntentResult:
    if not isinstance(raw_obj, dict):
        return IntentResult(intent="chat")
    intent = str(raw_obj.get("intent", "chat")).strip()
    if intent not in ALLOWED_INTENTS:
        return IntentResult(intent="chat")
    args = raw_obj.get("args") if isinstance(raw_obj.get("args"), dict) else {}
    # Strip any unsafe keys
    safe_args = {str(k): v for k, v in args.items() if k in {"app", "query", "location", "op", "key", "value"}}
    if intent in {"open_application", "close_application", "minimize_application", "maximize_application", "focus_application"}:
        app_val = str(safe_args.get("app") or "").strip()
        if not app_val or len(app_val.split()) > 4 or re.search(r"\b(your|my|me|configuring|checking|system|conversation|topic)\b", app_val, re.I):
            return IntentResult(intent="chat")
    actions = []
    if intent == "multi_action" and isinstance(raw_obj.get("actions"), list):
        for item in raw_obj["actions"][:5]:
            sub = _validate_llm_json(item)
            if sub.intent not in {"chat", "multi_action"}:
                actions.append(sub)
    return IntentResult(
        intent=intent,
        args=safe_args,
        confidence=float(raw_obj.get("confidence", 0.8)),
        needs_confirm=bool(raw_obj.get("needs_confirm", False)),
        clarification=str(raw_obj.get("clarification", "")),
        actions=actions,
    )


def ollama_extract_intent(
    prompt: str,
    short_term: ShortTermMemory,
    long_term: LongTermMemory | None = None,
    model: str = "llama3.1:8b",
) -> IntentResult:
    """Use local Ollama (llama3.1:8b / qwen2.5:3b) to classify indirect or complex requests into safe JSON."""
    mem_ctx = short_term.context_summary()
    lt_ctx = long_term.context_block() if long_term else ""
    system = (
        "You are an intent classifier for Sayona, a desktop personal assistant. "
        "Classify the user's message into ONE JSON object with keys: "
        '{"intent": str, "args": dict, "confidence": float, "needs_confirm": bool, "clarification": str, "actions": list}. '
        "Allowed intents: open_application, close_application, minimize_application, maximize_application, "
        "focus_application, weather_query, sports_query, music_control, reminders_query, news_query, "
        "pc_status, memory_command, sleep_listening, multi_action, chat. "
        "Use 'chat' for general questions or conversation. Never invent shell commands. "
        f"Context: {mem_ctx}\n{lt_ctx}\nRespond ONLY with valid JSON."
    )
    payload = json.dumps({
        "model": model or "llama3.1:8b",
        "stream": False,
        "format": "json",
        "options": {"temperature": 0.0, "num_predict": 160},
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ],
    }).encode("utf-8")
    req = Request("http://127.0.0.1:11434/api/chat", data=payload, headers={"Content-Type": "application/json"})
    try:
        with urlopen(req, timeout=6) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        content = body.get("message", {}).get("content", "{}")
        parsed = json.loads(content)
        return _validate_llm_json(parsed)
    except (OSError, URLError, ValueError, TypeError):
        return IntentResult(intent="chat")


def interpret_intent(
    prompt: str,
    short_term: ShortTermMemory,
    long_term: LongTermMemory | None = None,
    model: str = "llama3.1:8b",
    use_llm: bool = True,
) -> IntentResult:
    """Resolve user utterance into a validated IntentResult using fast context rules, then Ollama if needed."""
    fast = _fast_contextual_intent(prompt, short_term, long_term)
    if fast is not None:
        return fast
    if not use_llm:
        return IntentResult(intent="chat")
    # Only invoke LLM intent classifier for plausible action/indirect phrases to keep normal chat fast
    low = (prompt or "").casefold()
    action_cues = (
        "open ", "launch ", "start ", "close ", "exit ", "quit ", "minimize ", "maximize ",
        "switch to ", "bring up ", "play ", "pause ", "resume ", "next track", "remind",
        "umbrella", "weather", "rain", "score", "match", "news", "headline", "cpu", "ram", "gpu",
    )
    if any(cue in low for cue in action_cues):
        return ollama_extract_intent(prompt, short_term, long_term, model=model)
    return IntentResult(intent="chat")
