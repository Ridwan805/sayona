"""Speech recognition (STT), neural text-to-speech (TTS), and speech normalization."""
from voice import setup_voice, speech_engine, tts, voice_speech
from voice.speech_engine import *  # noqa: F401, F403

__all__ = [
    "setup_voice",
    "speech_engine",
    "tts",
    "voice_speech",
]


def __getattr__(name: str):
    """Delegate private/helper lookups (e.g. _cached_faster_engine) to speech_engine."""
    return getattr(speech_engine, name)
