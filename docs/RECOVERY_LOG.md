# Sayona — Recovery Log

**Date**: 2026-12-15  
**Primary Directory**: `G:\sayona`  
**Backup Location**: `G:\sayona_backup_20261215_174425` (source + `sayona.sqlite3`)  
**Git Branch**: `recovery/sayona-restoration` (from `origin/main` `af20432`)

## Phase 0 Findings
- `C:\workspace\Sayona` and `C:\Users\pc\Downloads\briefing` are no longer present on disk; `G:\sayona` is the consolidated repository.
- Windows Startup contains `Ollama.lnk` only (no stale Sayona startup shortcut).
- `C:\Users\pc\AppData\Local\Sayona\sayona.sqlite3` is intact (2 reminders, 153 news items, 31 preferences, 603 completed games, 694 upcoming games, 427 indexed apps).
- `G:\sayona\.voice-runtime` contains `kokoro-v1.0.onnx`, `voices-v1.0.bin`, and `ggml-base.en.bin`.
- `ollama list` detected `llama3.1:8b` and `qwen2.5:3b`.

## Key Fixes & Recoveries Applied
1. **HUD Overlay Navigation Lock (`sayona.py`)**:
   - Fixed `← Return to HUD` and `open_overlay_tab()` getting stuck when `voice_settings_page` or `agent_settings_page` was open (`navigation.currentRow()` stayed at `5`). Added `return_to_hud()` and cleared `navigation` selection for all non-list overlays in `sync_navigation()`.
2. **Voice-to-Text & Packaging (`voice.py`, `hud/voice_settings.py`, `build_exe.bat`, `sayona.py`)**:
   - Pre-warmed the user's configured `(model_name, device_mode)` in `dictate()` instead of defaulting to `small`.
   - Downloaded and cached `Systran/faster-whisper-medium` locally so `Whisper Medium` no longer blocks on first use.
   - Updated `build_exe.bat` to use `--collect-all _sounddevice_data` instead of `--collect-binaries sounddevice`.
   - Mirrored dictation status (`LISTENING`, `TRANSCRIBED`, `NO SPEECH DETECTED`, `MIC MUTED`) to `status_console.status_label`.
3. **E.D.I.T.H.-Inspired Voice Controls (`tts.py`, `sayona.py`)**:
   - Added `volume` scaling in `tts.play_samples()`, `sayona_tts_speed` and `sayona_tts_volume` settings, `Mute speaker` (`sayona_speaker_muted`) toggle, `stop_speaking()`, and TTS job error surfacing.
4. **Speech Normalization (`voice_speech.py`)**:
   - Added `GHz`, `MHz`, and `RTX <model>` normalization.
5. **Portable Paths**:
   - Replaced all remaining hardcoded `C:\workspace\Sayona` references in `setup_voice.py`, `agents/coding_agent.py`, `core/permission_manager.py`, `hud/agent_settings.py`, and 5 `test_*.py` files.
6. **Regression Tests**:
   - Added `test_overlay_return_to_hud_and_speaker_mute` in `test_dashboard.py` and `GHz`/`RTX 5070` assertions in `test_agents_and_orchestrator.py`.
   - Full suite passed: **101 tests in 28.475s (`OK`)**.
