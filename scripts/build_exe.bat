@echo off
setlocal
for %%I in ("%~dp0..") do set "APP_DIR=%%~fI"

if exist "%APP_DIR%\.venv\Scripts\python.exe" (
    set "PYTHON_EXE=%APP_DIR%\.venv\Scripts\python.exe"
) else if defined VIRTUAL_ENV (
    set "PYTHON_EXE=%VIRTUAL_ENV%\Scripts\python.exe"
) else (
    set "PYTHON_EXE=python"
)

taskkill /IM Sayona.exe /F >nul 2>&1

if not exist "%APP_DIR%\dist" mkdir "%APP_DIR%\dist"
if exist "%APP_DIR%\dist\Sayona.exe" (
    echo Backing up existing dist\Sayona.exe to dist\Sayona.exe.bak...
    copy /Y "%APP_DIR%\dist\Sayona.exe" "%APP_DIR%\dist\Sayona.exe.bak" >nul
)

set "BUILD_TMP=%TEMP%\sayona_pyinstaller_build"
if exist "%BUILD_TMP%" rmdir /S /Q "%BUILD_TMP%"
mkdir "%BUILD_TMP%\work" "%BUILD_TMP%\spec"

echo Building dist\Sayona.exe from %APP_DIR%\sayona.py...
"%PYTHON_EXE%" -m PyInstaller ^
    --noconfirm ^
    --clean ^
    --onefile ^
    --windowed ^
    --name Sayona ^
    --icon "%APP_DIR%\assets\icons\sayona.ico" ^
    --distpath "%APP_DIR%\dist" ^
    --workpath "%BUILD_TMP%\work" ^
    --specpath "%BUILD_TMP%\spec" ^
    --paths "%APP_DIR%" ^
    --exclude-module tests ^
    --add-data "%APP_DIR%\assets;assets" ^
    --add-data "%APP_DIR%\hud;hud" ^
    --add-data "%APP_DIR%\core;core" ^
    --add-data "%APP_DIR%\agents;agents" ^
    --add-data "%APP_DIR%\controllers;controllers" ^
    --add-data "%APP_DIR%\sports;sports" ^
    --add-data "%APP_DIR%\voice;voice" ^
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
    --hidden-import core.ai_providers ^
    --hidden-import core.intent_engine ^
    --hidden-import core.paths ^
    --hidden-import controllers.app_controller ^
    --hidden-import controllers.app_launcher ^
    --hidden-import controllers.app_registry ^
    --hidden-import controllers.browser_control ^
    --hidden-import controllers.desktop ^
    --hidden-import controllers.keyboard_control ^
    --hidden-import controllers.spotify_player ^
    --hidden-import agents.project_builder ^
    --hidden-import memory.memory_store ^
    --hidden-import tools.assistant_search ^
    --hidden-import sports.sports_assistant ^
    --hidden-import sports.scoreboards ^
    --hidden-import sports.team_badges ^
    --hidden-import voice ^
    --hidden-import voice.speech_engine ^
    --hidden-import voice.voice_speech ^
    --hidden-import voice.tts ^
    --hidden-import voice.setup_voice ^
    --hidden-import hud.design ^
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
echo [OK] Built %APP_DIR%\dist\Sayona.exe successfully.
endlocal
