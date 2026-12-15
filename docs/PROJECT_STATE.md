# Sayona — Project State

**Authoritative Directory**: `G:\sayona`  
**Git Branch**: `recovery/sayona-restoration` (branched from `origin/main` at `af20432`)  
**Python Environment**: `G:\sayona\.venv` (Python `3.14.6`, PyInstaller `6.22.3`)  
**Database**: `C:\Users\pc\AppData\Local\Sayona\sayona.sqlite3`

## Architecture Overview

- **Main UI & Orchestration**: `sayona.py`, `design.py`, `theme.qss`, `sayona.ico`
- **JARVIS Mark 58 HUD**: `hud/` (`agent_settings.py`, `background.py`, `navigation.py`, `overlays.py`, `panel.py`, `reactor.py`, `startup_animation.py`, `telemetry.py`, `theme.py`, `voice_settings.py`, `voice_visualizer.py`)
- **Voice & Speech**:
  - STT: `voice.py` (`faster-whisper` with `small` / `medium` / `large-v3-turbo`, Silero VAD, `pywhispercpp` fallback with `.voice-runtime/ggml-base.en.bin`)
  - TTS: `tts.py` (`kokoro-onnx` on `CPUExecutionProvider` with `.voice-runtime/kokoro-v1.0.onnx` & `.voice-runtime/voices-v1.0.bin`, E.D.I.T.H.-inspired `af_heart` default, speed/volume/polish/speaker-mute controls)
  - Speech Normalization: `voice_speech.py` (currency, ranges, temperatures, units including `GHz`/`MHz`, GPU codes `RTX`, dates, times, markdown/URL stripping)
- **Multi-Agent Core**: `core/` (`orchestrator.py`, `agent_registry.py`, `model_manager.py`, `permission_manager.py`, `task_manager.py`) and 7 agents in `agents/` (`vision_agent.py`, `email_calendar_agent.py`, `coding_agent.py`, `document_agent.py`, `system_agent.py`, `research_agent.py`, `finance_agent.py`)
- **Desktop, Browser, Media & Sports**: `app_controller.py`, `app_launcher.py`, `app_registry.py`, `browser_control.py`, `keyboard_control.py`, `assistant_search.py`, `spotify_player.py`, `sports_assistant.py`, `scoreboards.py`, `team_badges.py`, `tools/price_extractor.py`
- **Memory**: `memory_store.py`, `memory/vector_store.py`

## Detected Local AI & Voice Assets

- **Ollama Models**: `llama3.1:8b` (4.9 GB), `qwen2.5:3b` (1.9 GB)
- **Voice Runtime (`G:\sayona\.voice-runtime`)**:
  - `kokoro-v1.0.onnx` (325 MB)
  - `voices-v1.0.bin` (28 MB)
  - `ggml-base.en.bin` (148 MB)
- **HuggingFace Whisper Cache**: `faster-whisper-small`, `faster-whisper-medium`

## Feature Verification Status

| Feature | Status | Notes |
|---|---|---|
| JARVIS Mark 58 HUD & Reactor | WORKING AND VERIFIED | Overlay `Return to HUD` & toggle fixed (`sayona.py`) |
| Kokoro Neural TTS (E.D.I.T.H. profile) | RECOVERED AND VERIFIED | `af_heart` synthesized 29,184 samples @ 24kHz; speed/volume/speaker-mute added |
| Speech Normalization (`voice_speech.py`) | WORKING AND VERIFIED | Added `GHz`, `MHz`, `RTX` normalization |
| Continuous Voice Recognition (`voice.py`) | RECOVERED AND VERIFIED | Pre-warms selected model/device; `medium` cached; `_sounddevice_data` bundled |
| Multi-Agent Orchestrator (7 agents) | WORKING AND VERIFIED | Verified in `test_agents_and_orchestrator.py` |
| Universal App & Browser Control | WORKING AND VERIFIED | Verified in `test_app_control.py`, `test_browser_control.py` |
| Spotify & Sports Intelligence | WORKING AND VERIFIED | Verified in `test_spotify_player.py`, `test_scoreboards.py`, `test_sports_assistant.py` |
| Portable Paths & Packaging | RECOVERED AND VERIFIED | Removed all hardcoded `C:\workspace\Sayona` paths |
| Live Mic / Live Spotify / OAuth Email | IMPLEMENTED BUT REQUIRES MANUAL TESTING | Hardware/external account interactions |
