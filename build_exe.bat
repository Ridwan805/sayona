@echo off
setlocal
set "APP_DIR=%~dp0"
if "%APP_DIR:~-1%"=="\" set "APP_DIR=%APP_DIR:~0,-1%"

if exist "%APP_DIR%\.venv\Scripts\python.exe" (
    set "PYTHON_EXE=%APP_DIR%\.venv\Scripts\python.exe"
) else if defined VIRTUAL_ENV (
    set "PYTHON_EXE=%VIRTUAL_ENV%\Scripts\python.exe"
) else (
    set "PYTHON_EXE=python"
)

taskkill /IM Sayona.exe /F >nul 2>&1

if exist "%APP_DIR%\Sayona.exe" (
    echo Backing up existing Sayona.exe to Sayona.exe.bak...
    copy /Y "%APP_DIR%\Sayona.exe" "%APP_DIR%\Sayona.exe.bak" >nul
)

set "BUILD_TMP=%TEMP%\sayona_pyinstaller_build"
if exist "%BUILD_TMP%" rmdir /S /Q "%BUILD_TMP%"
mkdir "%BUILD_TMP%\work" "%BUILD_TMP%\spec"

echo Building Sayona.exe from %APP_DIR%\sayona.py...
"%PYTHON_EXE%" -m PyInstaller ^
    --noconfirm ^
    --clean ^
    --onefile ^
    --windowed ^
    --name Sayona ^
    --icon "%APP_DIR%\sayona.ico" ^
    --distpath "%APP_DIR%" ^
    --workpath "%BUILD_TMP%\work" ^
    --specpath "%BUILD_TMP%\spec" ^
    --paths "%APP_DIR%" ^
    --exclude-module tests ^
    --add-data "%APP_DIR%\theme.qss;." ^
    --add-data "%APP_DIR%\team-logos.json;." ^
    --add-data "%APP_DIR%\sports-fixtures.jsonl;." ^
    --add-data "%APP_DIR%\football-results.jsonl;." ^
    --add-data "%APP_DIR%\hud;hud" ^
    --add-data "%APP_DIR%\core;core" ^
    --add-data "%APP_DIR%\agents;agents" ^
    --add-data "%APP_DIR%\tools;tools" ^
    --add-data "%APP_DIR%\memory;memory" ^
    --collect-data faster_whisper ^
    --collect-all kokoro_onnx ^
    --collect-all language_tags ^
    --collect-all espeakng_loader ^
    --collect-binaries ctranslate2 ^
    --collect-all _sounddevice_data ^
    --hidden-import PySide6.QtTextToSpeech ^
    --hidden-import PySide6.QtSvg ^
    --hidden-import faster_whisper ^
    --hidden-import ctranslate2 ^
    --hidden-import onnxruntime ^
    --hidden-import kokoro_onnx ^
    --hidden-import sounddevice ^
    --hidden-import numpy ^
    --hidden-import ai_providers ^
    --hidden-import browser_control ^
    --hidden-import coding_agent ^
    --hidden-import intent_engine ^
    --hidden-import keyboard_control ^
    --hidden-import memory_store ^
    --hidden-import app_controller ^
    --hidden-import app_launcher ^
    --hidden-import app_registry ^
    --hidden-import assistant_search ^
    --hidden-import spotify_player ^
    --hidden-import sports_assistant ^
    --hidden-import scoreboards ^
    --hidden-import team_badges ^
    --hidden-import design ^
    --hidden-import desktop ^
    --hidden-import voice ^
    --hidden-import voice_speech ^
    --hidden-import tts ^
    --hidden-import setup_voice ^
    --hidden-import hud.agent_settings ^
    --hidden-import hud.background ^
    --hidden-import hud.navigation ^
    --hidden-import hud.overlays ^
    --hidden-import hud.panel ^
    --hidden-import hud.reactor ^
    --hidden-import hud.startup_animation ^
    --hidden-import hud.telemetry ^
    --hidden-import hud.theme ^
    --hidden-import hud.voice_settings ^
    --hidden-import hud.voice_visualizer ^
    "%APP_DIR%\sayona.py"

if errorlevel 1 (
    echo [ERROR] PyInstaller build failed!
    exit /b 1
)

if exist "%BUILD_TMP%" rmdir /S /Q "%BUILD_TMP%"
echo [OK] Built %APP_DIR%\Sayona.exe successfully.
endlocal
