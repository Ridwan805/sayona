"""Email & Calendar Agent (Gmail & Google Calendar REST + OAuth token, safe disconnected fallback)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import re
from urllib.parse import quote_plus
from urllib.request import Request, urlopen

from agents.base_agent import AgentRequest, AgentResponse, BaseAgent
from core.permission_manager import PermissionManager


class EmailCalendarAgent(BaseAgent):
    name = "email_calendar_agent"
    display_name = "Email & Calendar"
    status_label = "Checking Email & Calendar"
    description = "Summarizes unread/job emails, drafts replies, checks meetings, and schedules events with confirmation."
    capabilities = ("unread_emails", "interview_emails", "draft_reply", "upcoming_meetings", "schedule_meeting")

    def __init__(self, get_token_fn=None, model_manager=None):
        self.get_token_fn = get_token_fn or (lambda: "")
        self.model_manager = model_manager

    def is_connected(self) -> bool:
        return bool((self.get_token_fn() or "").strip())

    def can_handle(self, prompt: str, intent: str = "") -> bool:
        if intent in {"email_task", "calendar_task"}:
            return True
        low = (prompt or "").casefold()
        return bool(re.search(
            r"\b(emails?|gmail|inbox|unread|interview invitations?|draft a reply|"
            r"meetings?|calendar|schedule a meeting|appointments?)\b",
            low,
        ))

    def _api_get(self, url: str, token: str) -> dict:
        req = Request(url, headers={"Authorization": f"Bearer {token}"})
        with urlopen(req, timeout=8) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def _api_post(self, url: str, token: str, payload: dict) -> dict:
        req = Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        )
        with urlopen(req, timeout=8) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def handle(self, request: AgentRequest) -> AgentResponse:
        token = (self.get_token_fn() or "").strip()
        if not token:
            return AgentResponse(
                self.name,
                "No email or calendar account is connected. Connect an OAuth token in Settings → Agent Management.",
                status="unavailable",
            )

        low = request.prompt.casefold()
        try:
            # Calendar write (requires confirmation)
            if re.search(r"\b(schedule|create|add|book)\b.*\b(meeting|event|appointment)\b", low):
                if not request.confirmed:
                    return AgentResponse(
                        self.name,
                        f"Please confirm creating this calendar event: '{request.prompt}'. Say yes to proceed.",
                        needs_confirm=True,
                        confirm_prompt="Confirm creating calendar event?",
                        pending_action={"agent": self.name, "prompt": request.prompt, "action": "modify_calendar"},
                        status="needs_confirm",
                    )
                start = (datetime.now(timezone.utc) + timedelta(days=1)).replace(hour=16, minute=0, second=0, microsecond=0)
                end = start + timedelta(hours=1)
                ev = self._api_post(
                    "https://www.googleapis.com/calendar/v3/calendars/primary/events",
                    token,
                    {
                        "summary": request.prompt[:120],
                        "start": {"dateTime": start.isoformat()},
                        "end": {"dateTime": end.isoformat()},
                    },
                )
                return AgentResponse(self.name, f"Calendar event created: {ev.get('summary', 'Meeting')}.")

            # Calendar read
            if re.search(r"\b(meetings?|calendar|schedule|appointments?)\b", low):
                now_iso = quote_plus(datetime.now(timezone.utc).isoformat())
                data = self._api_get(
                    f"https://www.googleapis.com/calendar/v3/calendars/primary/events?timeMin={now_iso}&maxResults=6&singleEvents=true&orderBy=startTime",
                    token,
                )
                items = data.get("items", [])
                if not items:
                    return AgentResponse(self.name, "You have no upcoming meetings on your calendar.")
                lines = [f"{it.get('summary', 'Meeting')} ({(it.get('start') or {}).get('dateTime', (it.get('start') or {}).get('date', ''))})" for it in items[:4]]
                return AgentResponse(self.name, "Upcoming meetings: " + "; ".join(lines) + ".")

            # Email draft / send confirmation
            if "draft" in low or "reply" in low:
                if not request.confirmed and "send" in low:
                    return AgentResponse(
                        self.name,
                        "Please confirm before sending any email. Would you like me to draft it first?",
                        needs_confirm=True,
                        status="needs_confirm",
                    )
                if self.model_manager:
                    draft = self.model_manager.chat([
                        {"role": "system", "content": "Draft a concise, polite professional email reply (3-4 sentences)."},
                        {"role": "user", "content": request.prompt},
                    ], max_tokens=200)
                    return AgentResponse(self.name, f"Draft reply (not sent): {draft}")

            # Email read
            q = "is:unread"
            if "interview" in low or "job" in low or "internship" in low:
                q = "interview OR internship OR job"
            lst = self._api_get(f"https://gmail.googleapis.com/gmail/v1/users/me/messages?q={quote_plus(q)}&maxResults=5", token)
            msgs = lst.get("messages", [])
            if not msgs:
                return AgentResponse(self.name, "No matching emails found.")
            summaries = []
            for m in msgs[:4]:
                detail = self._api_get(
                    f"https://gmail.googleapis.com/gmail/v1/users/me/messages/{m['id']}?format=metadata&metadataHeaders=Subject&metadataHeaders=From",
                    token,
                )
                hdrs = {h["name"].casefold(): h["value"] for h in (detail.get("payload") or {}).get("headers", [])}
                subj = PermissionManager.sanitize_untrusted(hdrs.get("subject", "(No subject)"), 100)
                frm = PermissionManager.sanitize_untrusted(hdrs.get("from", "Unknown"), 60)
                summaries.append(f"From {frm}: {subj}")
            return AgentResponse(self.name, f"Found {len(msgs)} emails. " + "; ".join(summaries) + ".")
        except Exception as exc:
            return AgentResponse(self.name, f"Could not access email/calendar: {exc}", status="error")
