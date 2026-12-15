"""Context-aware speech normalization: separates display formatting from natural spoken text."""
from __future__ import annotations

import re


def to_spoken_text(text: str) -> str:
    """Convert display/markdown text into natural conversational speech."""
    s = (text or "").strip()
    if not s:
        return ""

    # Strip HTML tags & URLs
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"https?://\S+", "", s)

    # Strip markdown formatting & bullet prefixes
    s = re.sub(r"```[\s\S]*?```", " code snippet ", s)
    s = re.sub(r"`([^`]+)`", r"\1", s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"\1", s)
    s = re.sub(r"\*([^*]+)\*", r"\1", s)
    s = re.sub(r"(?m)^\s*#{1,6}\s+", "", s)
    s = re.sub(r"(?m)^\s*[-*•]\s+", "", s)

    # Preserve ISO dates (2026-12-15) before range conversion
    s = re.sub(r"\b(\d{4})-(\d{2})-(\d{2})\b", r"\1 \2 \3", s)

    # Negative numbers/temperatures: "-5°C" -> "minus 5 degrees Celsius"
    s = re.sub(r"(?<!\d)-(\d+(?:\.\d+)?)\s*°\s*C\b", r"minus \1 degrees Celsius", s, flags=re.I)
    s = re.sub(r"(?<!\d)-(\d+(?:\.\d+)?)\b", r"minus \1", s)

    # Currency ranges & symbols: "৳7,000–7,500" -> "7,000 to 7,500 taka", "$1,250" -> "1,250 dollars"
    s = re.sub(
        r"(?:৳|Tk\.?)\s*(\d[\d,]*(?:\.\d+)?)\s*[-–—]\s*(?:৳|Tk\.?)?\s*(\d[\d,]*(?:\.\d+)?)",
        r"\1 to \2 taka",
        s,
        flags=re.I,
    )
    s = re.sub(r"(?:৳|Tk\.?)\s*(\d[\d,]*(?:\.\d+)?)", r"\1 taka", s, flags=re.I)
    s = re.sub(r"(\d[\d,]*(?:\.\d+)?)\s*(?:BDT|Tk\.?)\b", r"\1 taka", s, flags=re.I)
    s = re.sub(r"\$\s*(\d[\d,]*(?:\.\d+)?)", r"\1 dollars", s)

    # Numeric & temperature ranges (avoid touching model codes like DDR5-6000 or RTX-5070)
    s = re.sub(
        r"\b(\d[\d,]*(?:\.\d+)?)\s*°\s*C\s*[-–—]\s*(\d[\d,]*(?:\.\d+)?)\s*°\s*C\b",
        r"\1 to \2 degrees Celsius",
        s,
        flags=re.I,
    )
    s = re.sub(r"\b(\d[\d,]*(?:\.\d+)?)\s*[-–—]\s*(\d[\d,]*(?:\.\d+)?)\b", r"\1 to \2", s)

    # Temperatures & percentages
    s = re.sub(r"\b(\d+(?:\.\d+)?)\s*°\s*C\b", r"\1 degrees Celsius", s, flags=re.I)
    s = re.sub(r"\b(\d+(?:\.\d+)?)\s*°\s*F\b", r"\1 degrees Fahrenheit", s, flags=re.I)
    s = re.sub(r"\b(\d+(?:\.\d+)?)\s*%", r"\1 percent", s)

    # Storage, memory & frequency units
    s = re.sub(r"\b(\d+(?:\.\d+)?)\s*GB\b", r"\1 gigabytes", s, flags=re.I)
    s = re.sub(r"\b(\d+(?:\.\d+)?)\s*TB\b", r"\1 terabytes", s, flags=re.I)
    s = re.sub(r"\b(\d+(?:\.\d+)?)\s*MB\b", r"\1 megabytes", s, flags=re.I)
    s = re.sub(r"\b(\d+(?:\.\d+)?)\s*GHz\b", r"\1 gigahertz", s, flags=re.I)
    s = re.sub(r"\b(\d+(?:\.\d+)?)\s*MHz\b", r"\1 megahertz", s, flags=re.I)

    # Times: "3:30 PM" -> "3:30 in the afternoon", "9:00 AM" -> "9 in the morning"
    def _time_repl(m):
        hr = int(m.group(1))
        mn = m.group(2)
        ap = m.group(3).replace(".", "").casefold()
        mn_spoken = "" if mn == "00" else f" {mn}"
        if ap == "am":
            period = "in the morning"
        elif hr == 12 or hr < 5:
            period = "in the afternoon"
        elif hr < 9:
            period = "in the evening"
        else:
            period = "at night"
        return f"{hr}{mn_spoken} {period}"

    s = re.sub(r"\b(\d{1,2}):(\d{2})\s*(a\.?m\.?|p\.?m\.?)\b", _time_repl, s, flags=re.I)

    # Technical abbreviations & word-acronyms
    s = re.sub(r"\bRTX[-\s]?(\d{2})(\d{2})\b", r"R T X \1 \2", s, flags=re.I)
    s = re.sub(r"\bDDR5\b", "DDR five", s, flags=re.I)
    s = re.sub(r"\bDDR4\b", "DDR four", s, flags=re.I)
    s = re.sub(r"\bRAM\b", "ram", s)
    s = re.sub(r"\bVRAM\b", "vee ram", s)
    s = re.sub(r"\bHUD\b", "hud", s)

    # Visual separators -> natural pause
    s = re.sub(r"\s*[·•|—]\s*", ", ", s)
    return " ".join(s.split()).strip(" ,")
