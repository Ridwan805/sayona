"""Local offline Kokoro TTS with subtle E.D.I.T.H.-inspired clarity and live reactor amplitude sync."""
from functools import lru_cache
import math
import re
import threading

import numpy as np

from voice.setup_voice import RUNTIME

KOKORO_MODEL = RUNTIME / "kokoro-v1.0.onnx"
KOKORO_VOICES = RUNTIME / "voices-v1.0.bin"

VOICE_CHOICES = (
    ("af_heart", "af_heart — Mature, calm American female (Default)"),
    ("af_bella", "af_bella — Clear, crisp American female"),
    ("af_sarah", "af_sarah — Warm, steady American female"),
    ("af_nova", "af_nova — Bright, articulate American female"),
    ("af_nicole", "af_nicole — Soft, composed American female"),
)


def kokoro_available() -> bool:
    return KOKORO_MODEL.is_file() and KOKORO_VOICES.is_file()


@lru_cache(maxsize=1)
def _engine():
    import onnxruntime as ort
    from kokoro_onnx import Kokoro
    sess = ort.InferenceSession(str(KOKORO_MODEL), providers=["CPUExecutionProvider"])
    return Kokoro.from_session(sess, str(KOKORO_VOICES))


def polish_audio(samples: np.ndarray, sr: int = 24000, enabled: bool = True) -> np.ndarray:
    """Apply subtle headset clarity and micro-ambience without robotic distortion."""
    if not len(samples):
        return samples
    audio = samples.astype(np.float32, copy=True)
    if enabled and len(audio) > 400:
        # Gentle high-frequency presence (+1.5 dB feel)
        diff = np.empty_like(audio)
        diff[0] = 0.0
        diff[1:] = audio[1:] - audio[:-1]
        audio = audio + 0.055 * diff
        # Subtle 14ms headset-room reflection
        delay = int(sr * 0.014)
        if delay < len(audio):
            audio[delay:] += 0.055 * audio[:-delay]
    peak = float(np.max(np.abs(audio)))
    if peak > 0.01:
        audio *= min(1.5, 0.88 / peak)
    return np.clip(audio, -1.0, 1.0)


from voice import voice_speech


def clean_for_speech(text: str) -> str:
    """Normalize ranges, Bangladeshi currency, and punctuation so TTS speaks naturally."""
    return voice_speech.to_spoken_text(text)


def synthesize(text: str, voice: str = "af_heart", speed: float = 1.02, polish: bool = True):
    """Synthesize speech locally with Kokoro ONNX, returning (float32_samples, sample_rate)."""
    clean = clean_for_speech(text)
    if not clean:
        return np.zeros(0, dtype=np.float32), 24000
    samples, sr = _engine().create(clean, voice=voice or "af_heart", speed=speed, lang="en-us")
    return polish_audio(samples, sr, enabled=polish), sr


def play_samples(
    samples: np.ndarray,
    sr: int,
    stop_event: threading.Event | None = None,
    on_level=None,
    volume: float = 1.0,
) -> None:
    """Play float32 audio via sounddevice in 20ms chunks, reporting real RMS level to the HUD reactor."""
    if not len(samples):
        return
    import sounddevice as sd
    vol = max(0.0, min(1.5, float(volume)))
    chunk = max(1, int(sr * 0.02))  # 20ms
    with sd.OutputStream(samplerate=sr, channels=1, dtype="float32") as stream:
        for start in range(0, len(samples), chunk):
            if stop_event is not None and stop_event.is_set():
                break
            block = np.clip(samples[start:start + chunk] * vol, -1.0, 1.0)
            if on_level is not None:
                rms = math.sqrt(float(np.mean(block * block))) if len(block) else 0.0
                on_level(min(1300.0, rms * 3600.0))
            stream.write(block.reshape(-1, 1))
    if on_level is not None:
        on_level(0.0)
