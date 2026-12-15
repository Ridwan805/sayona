# Sayona for Windows

Extract the folder somewhere permanent on Windows before enabling startup.
Open that folder in PowerShell and run:

    python -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt
    .\.venv\Scripts\python.exe -m voice.setup_voice
    .\.venv\Scripts\python.exe sayona.py

To run the automated test suite or build the standalone Windows executable (`dist\Sayona.exe`):

    .\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -v
    .\scripts\build_exe.bat

## Project Structure

- `sayona.py` — Main application entry point
- `core/` — Orchestrator, agent registry, model/permission/task managers, AI providers, intent engine, and `paths.py`
- `agents/` — Specialized AI agents (`vision`, `email_calendar`, `coding`, `document`, `system`, `research`, `finance`) and `project_builder.py`
- `controllers/` — App discovery/launch/close, browser, keyboard, desktop, and Spotify controllers
- `hud/` — JARVIS Mark 58 HUD components, theme, reactor, telemetry, voice & agent settings, and `design.py`
- `voice/` — Speech recognition (`speech_engine.py`), Kokoro neural TTS (`tts.py`), speech normalization (`voice_speech.py`), and `setup_voice.py`
- `sports/` — Live/historical scoreboards, sports assistant, and team badges
- `memory/` — SQLite long-term/short-term memory (`memory_store.py`) and `vector_store.py`
- `tools/` — Web/paper/file search (`assistant_search.py`) and `price_extractor.py`
- `assets/` — Bundled `icons/`, `styles/`, and `data/`
- `scripts/` — Build and utility scripts (`build_exe.bat`)
- `docs/` — Architecture & recovery docs (`PROJECT_STATE.md`, `RECOVERY_LOG.md`)
- `tests/` — Automated unit and integration tests (`test_*.py`)
- `dist/` — Built production executable (`Sayona.exe`)

Installation downloads the dependencies and a verified English Whisper model
(about 148 MB). You can skip the model download if you only want to type.
Live data, online searches and streaming still need a connection. The
briefing uses BBC World and Al Jazeera feeds. Activate a headline to open it.

## Hands-free voice

Sayona opens on the Assistant HUD. It greets you on launch, when reopened
from the tray, on restore and after waking up. Under **Voice & Wake**, edit
your name, the wake phrase, the greeting or the automatic speech setting.
The greeting accepts `{name}` and `{time_of_day}`.

1. Wait for **READY**, then say **Hey Sayona, what's on my schedule today?**
2. When the HUD says **LISTENING**, ask a follow-up without repeating the
   wake phrase. Each spoken reply gives you another 25 seconds. Say
   **Stand by** to end the conversation early.
3. Use **Mute mic** in the sidebar, **Ctrl+Shift+M** with Sayona focused, or
   the tray's **Mute microphone** option. You can also say **Hey Sayona,
   mute my mic**. Muting stops input, discards pending recognition and stays
   on across restarts. Use the same controls to unmute. Mute affects only
   Sayona's microphone input. You can still hear the greeting and replies.
4. Listening pauses while Sayona speaks. Hidden and minimized listening is
   off by default. Enable it separately in **Voice & Wake** if desired.

Hands-free mode processes microphone audio locally with Whisper to detect
the wake phrase and transcribe English speech. It does not save recordings.
Recognized commands can send text to online services for requests such as
web searches. Use the Windows default input device. If the level meter stays
flat, check Windows microphone access and the selected input, then toggle
**Hands-free** off and back on to retry.

## Check the installation

1. Open Reminders. Add a task due in one minute, then close the window.
2. Find Sayona in the Windows tray or hidden icons. Check for the notification
   and reopen the briefing from its icon. Windows notification settings apply.
3. Open My PC to check accessible drives and recent Windows system events.
4. To test sign-in, right-click the tray icon and enable Start at sign-in.
   Sign out and back in. Turn the setting off in the same menu if desired.
5. Sleep the PC for at least 15 seconds and wake it. Sayona detects a
   gap in its timer as a signal to reopen and refresh the briefing.

Tasks and cached news are stored under %LOCALAPPDATA%\Sayona. Exiting from
the tray stops background checks. Missed reminders can appear after relaunch.

Keep `assets/`, `hud/`, `controllers/`, `core/`, `agents/`, `voice/`, `sports/`, `memory/`, and `tools/` together with `sayona.py`.
When switching versions, right-click Sayona in the Windows tray and choose
Quit before launching the updated copy. Closing the main window hides it.

## Scheduling

Use the separate Date and Time fields. Time accepts AM/PM and follows your
Windows time zone. To move an existing reminder, select it, choose a new
date and time, and press Reschedule selected.

## News catch-up and alerts

Mark caught up after reading the briefing. Turn on New only to see headlines
fetched since then. On the News Alerts tab, enter comma-separated phrases,
enable desktop alerts, and save. Alerts apply to newly fetched articles
published within six hours after each feed has established its baseline.

## Sports

Open Sports to see Today, including live games and matches scheduled or finished
in Windows local time. Live also includes multi-day events already in progress.
Select Cricket, Football, NFL or More sports. For cricket, use All competitions
to switch between international and domestic matches. Search by team or
tournament and double-click a match to open its scorecard when available.

Click a future game's bell to schedule a reminder. A filled bell means it is
saved. Click again to cancel, or edit it under Reminders. Settings controls
the lead time for new reminders. If that time has passed, the reminder fires
at kickoff. A reminder keeps its saved time if a fixture is later changed.

Click competitions in Preferences and use Save & refresh for Following only.
Choosing a sport resets the search and shows all competitions in that sport.
Existing saved preferences remain available. Drag the dividers to resize panels.

Sayona uses public ESPN daily scoreboards, including concurrent international
and domestic cricket series and football tournaments. Coverage and timing vary.
Feeds with live events are checked about every 45 seconds while Briefing or
Sports is visible. Other scoreboards are checked every two minutes, or every
five minutes when the app is in the background. Refresh scores retries now.
Headlines refresh separately every five minutes from BBC, ESPN, Google News
and other RSS feeds. No API key is required.

## Desktop dashboard

Use the sidebar to switch between Briefing, Sports, Reminders, My PC,
News Alerts, and Assistant. The Assistant reads the app's loaded information
through local text commands. Click the tray icon for a quick briefing or
right-click for startup settings and Quit. Sports includes Live, Upcoming,
Results, and a searchable competition list under Preferences.

## Open a Windows app

Choose **Assistant → Open app** or type "Open Spotify" in either chat. For hands-free voice,
say "Hey Sayona, open Spotify."
"Is Spotify open?" only checks its status. "Show open apps" lists open windows.

The local launcher handles Spotify, Chrome, Edge, Brave, Firefox, Opera, VS Code,
Steam, File Explorer, Notepad and Calculator. It checks standard installation
paths and can use the Spotify protocol for the Microsoft Store edition. Menu
entries list supported apps, including those that may not be installed.
Launching works without Ollama or an internet connection. A launch response
means Windows accepted the request. For music, use the commands below.

## Play music on Spotify

Sign in to Spotify Desktop on Windows. Sayona uses spotify_cli.exe from
the same installation folder as Spotify.exe. No separate API key is needed.
Type in Assistant or the floating chat, or say "Hey Sayona" followed by
a command. Hands-free requests run directly. **Auto-play music** controls
only the optional one-shot dictation button with an empty message field.

- “Play I Want It That Way by Backstreet Boys” searches for a matching track.
- “Open Spotify and play Yellow by Coldplay” works as a single request.
- “Play a song” resumes the current Spotify queue.
- “Pause music”, “Resume music”, “Next song” and “Previous song” control Spotify.

Sayona asks Spotify to open if needed. Playback follows Spotify's selected
device. Choose this PC in Spotify if sound goes to another device. Catalog
search and streaming require internet access. Playback depends on the account
and Spotify Desktop being available. Sayona checks the current track before
reporting that a requested song is playing.

## Local Ollama assistant

Start Ollama with qwen2.5:3b already installed, then open the Assistant tab.
General chat uses the local Ollama service on 127.0.0.1:11434. A question
such as "Is Chrome open?" uses the Windows process list. A running process
may have no visible window. For optional one-shot dictation, click the
microphone in the message field and review the text before sending.

In Settings, change the dashboard name, animation, spoken replies to typed
messages, match reminder timing or the road destination. Road traffic opens
directions in Google Maps.
Enable the floating assistant to chat with the main window hidden. Drag the
orb to move it, click to chat, and use its bell for recent notifications.

My PC samples CPU, memory and GPU while the page is visible. Hardware counters
and Windows events depend on Windows permissions and driver support. Check
open apps takes a snapshot of app names and keeps it for this session only.

## Chat, search and follow-ups

Open Assistant or the floating chat. Ask a question normally for local chat
with Ollama. The last eight exchanges stay in memory for follow-up questions.
Choose **New chat** or type “clear chat” to clear the conversation, search
results and match context. Closing the dashboard to the tray keeps the session.

| Try saying | What happens |
| --- | --- |
| Find a Python tutorial | Searches Bing with Wikipedia as a fallback |
| Find news about Dhaka | Looks for Google News headlines |
| Find research papers on EEG | Looks up journal articles through Crossref |
| Find my statistics PDF | Looks for matching filenames in Desktop, Documents and Downloads |
| Open the second one | Opens that web source or shows a local item in File Explorer |
| Summarize these results | Uses the local model to discuss the numbered previews |
| What am I supposed to do today? | Lists today's reminders and unfinished overdue tasks |

The search buttons insert editable prompts. Online searches send the query to
the selected provider. Local file search scans names only, skips hidden project
folders and junctions, and stops after 40,000 entries or five seconds. It
shows up to five matches, newest first. Double-click a result to open its
source or reveal a file. The model can see previews for follow-up questions.
It does not download the linked articles or read the files. Verify important
details at the original source.

## Ask for sports in Assistant

Try "fixtures of La Liga today", "live cricket scores", "Bangladesh cricket
results yesterday", "NBA fixtures tomorrow" or "UCL fixtures 2027-01-19".
Assistant looks up the requested competition independently of Following only.
The results are snapshots in Windows local time. Today's listing separates
next-day kickoffs before 6 AM. Ask again for a fresh score or open Sports
for automatic refreshes. Double-click a game to open its source if available.

For news, try "badminton news" or "sports news for pickleball". The app
looks up the sports topic on Google News. For sports without a direct
scoreboard it labels the headlines separately. Internet access is needed for
fresh scores, headlines and first-time logo downloads.

Keep team-logos.json beside the Python files. It maps the included fixtures
to ESPN team logos. Other team images come from the daily scoreboards.
Badges load as rows become visible, with initials while unavailable.
Images are cached under %LOCALAPPDATA%\Sayona\team-logos.

## Weather and saved results

Ask the Assistant for weather or tomorrow's forecast. Dhaka is the default;
include a city explicitly to look up another location. Open-Meteo requires
internet access for weather. Sports imports available recent finals and saves
them locally so scores remain visible in Results without a fresh response.

## Results history

Sports > Results shows up to 90 days of saved finals. While open, this view
downloads older results one day at a time, newest first. Select a sport to
load its history. All sports backfills cricket, football, the NFL and followed
sports. Premier League and La Liga can also use OpenFootball if ESPN fails.
Upcoming fetches the next six days in addition to today's remaining fixtures.
Keep scoreboards.py alongside sayona.py. Run python -m unittest test_scoreboards
to test the scoreboard parser without network access.


## Included football history

Keep football-results.jsonl next to sayona.py. It contains available Premier
League and Champions League finals from September to 13 December 2026.
Sayona imports it at launch and displays scores in the rolling 90-day view.
Follow both competitions and clear the team filter to see all their scores.

## Sports refresh and offline results

Sayona checks all supported scoreboards at launch and after sleep. Failed
feeds retry automatically. Offline, open Results or Upcoming to see saved
finals and fixtures. Live scores require a working internet connection.

The included archive also covers La Liga, including Real Madrid 5–0 Osasuna
on 13 December 2026. Select La Liga in Sports > Preferences and click
Save & refresh if you are already using a custom competition list.
