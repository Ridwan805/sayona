# Sayona — Phase 1 starter

Extract the folder somewhere permanent on Windows before enabling startup.
Open that folder in PowerShell and run:

    python -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt
    .\.venv\Scripts\python.exe sayona.py

An internet connection is required to install PySide6 and fetch headlines. The
starter uses BBC World and Al Jazeera feeds. Activate a headline to open it.

## Check the first build

1. Open Reminders. Add a task due in one minute, then close the window.
2. Find Sayona in the Windows tray or hidden icons. Check for the notification
   and reopen the briefing from its icon. Windows notification settings apply.
3. Open My PC to check accessible drives and recent Windows system events.
4. To test sign-in, right-click the tray icon and enable Start at sign-in.
   Sign out and back in. Turn the setting off in the same menu if desired.
5. Sleep the PC for at least 15 seconds and wake it. This starter detects a
   gap in its timer as a signal to reopen and refresh the briefing.

Tasks and cached news are stored under %LOCALAPPDATA%\Sayona. Exiting from
the tray stops background checks. Missed reminders can appear after relaunch.

This starter includes one-time reminders and a cached headline list.
Since-last-briefing filtering, breaking-event alerts, recurring reminders,
voice commands, live traffic and YouTube are future build stages.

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

Open Sports and click entries in the competition list to select or deselect them. Optionally enter team or event names separated by commas.
Save & refresh applies the preferences. Fixtures show seven days in Windows local
time. While the tab is open the app checks the public ESPN scoreboards about once
a minute. Sports headlines come from BBC Sport or ESPN, depending on the selection.


## Dashboard redesign

Use the sidebar to switch between Briefing, Sports, Reminders, My PC,
News Alerts, and Assistant. The Assistant reads the app's loaded information
through local text commands. Click the tray icon for a quick briefing or
right-click for startup settings and Quit. Sports includes Live, Upcoming,
Results, and a searchable competition list under Preferences.

## Local Ollama assistant

Start Ollama with qwen2.5:3b already installed, then open the Assistant tab.
General chat uses the local Ollama service on 127.0.0.1:11434. A question
such as "Is Chrome open?" uses the Windows process list. A running process
may have no visible window. Voice, browser actions and email are future work.

## Weather and saved results

Ask the Assistant for weather or tomorrow's forecast. Dhaka is the default;
include a city explicitly to look up another location. Open-Meteo requires
internet access for weather. Sports imports available recent finals and saves
them locally so scores remain visible in Results without a fresh response.

## Results history

Sports > Results fetches available completed scores from the last 90 days
and saves them locally. Save & refresh reapplies filters and retries the
history download. Premier League and La Liga can use OpenFootball when
ESPN returns no completed scores.


## Included football history

Keep football-results.jsonl next to sayona.py. It contains available Premier
League and Champions League finals from September to 13 December 2026.
Sayona imports it at launch and displays scores in the rolling 90-day view.
Follow both competitions and clear the team filter to see all their scores.

## Sports refresh and offline results

Sayona checks your followed competitions at launch and after sleep. It
refreshes approximately every minute while Briefing or Sports is visible,
and every five minutes in the background. Unavailable feeds retry
automatically. Offline, open Sports > Results to see saved finals.

The included archive also covers La Liga, including Real Madrid 5–0 Osasuna
on 13 December 2026. Select La Liga in Sports > Preferences and click
Save & refresh if you are already using a custom competition list.
