"""One local, cancellable input stream. No microphone data is written or uploaded."""
import atexit
from collections import deque
from dataclasses import dataclass
from functools import lru_cache
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import time

from voice.setup_voice import MODEL, RUNTIME

RATE = 16000
FRAMES = 512  # 32 ms @ 16 kHz (native Silero VAD frame size)
LIB = RUNTIME / "Lib"
if LIB.is_dir() and str(LIB) not in sys.path:
    sys.path.append(str(LIB))

DEFAULT_VOCABULARY = [
    "Sayona", "Ridwan", "Dhaka", "Bangladesh", "Discord", "Spotify",
    "Antigravity", "GitHub", "Ollama", "Chrome", "Real Madrid",
    "Barcelona", "Champions League", "Premier League",
]

WHISPER_MODELS = (
    ("base", "Whisper Base — Fast, lightweight"),
    ("small", "Whisper Small — Recommended accuracy"),
    ("medium", "Whisper Medium — High accuracy"),
    ("large-v3-turbo", "Whisper Large V3 Turbo — Maximum accuracy"),
)

LANGUAGE_MODES = (
    ("en", "English (Bangladeshi & Global)"),
    ("bn", "Bangla"),
    ("auto", "Mixed Bangla & English (Auto)"),
)

_HALLUCINATION_RE = re.compile(
    r"(?i)^(?:\[[^]]*\]|\([^)]*\)|[.?!…,\s]+|"
    r"thank you(?: very much)? for watching[.!]?|"
    r"thanks for watching[.!]?|"
    r"please subscribe[.!]?|"
    r"you[.!]?|bye[.!]?|so[.!]?|uh+[.!]?|um+[.!]?)$"
)

_SLEEP_RE = re.compile(
    r"^(?:stop listening|go to sleep|sleep now|that'?s all(?: for now)?|standby|mute yourself)$",
    re.IGNORECASE,
)

_CUDA_PATH_ADDED = False
_LAST_TRANSCRIPT = {"text": "", "time": 0.0}
_LAST_LOCK = threading.Lock()


class VoiceError(Exception):
    """A short, actionable message suitable for the HUD."""


@dataclass
class HardwareProfile:
    cpu_cores: int
    ram_gb: float
    gpu_name: str
    vram_gb: float
    cuda_available: bool
    recommended_model: str
    recommended_device: str


@dataclass
class TranscriptResult:
    text: str
    latency_ms: int = 0
    language: str = "en"
    confidence: float = 1.0


def _ensure_cuda_path():
    global _CUDA_PATH_ADDED
    if _CUDA_PATH_ADDED:
        return
    _CUDA_PATH_ADDED = True
    local = Path(os.environ.get("LOCALAPPDATA", ""))
    candidates = [
        local / "Programs" / "Ollama" / "lib" / "ollama" / "cuda_v12",
        local / "Programs" / "Ollama" / "lib" / "ollama",
    ]
    existing = os.environ.get("PATH", "")
    additions = [str(p) for p in candidates if p.is_dir() and str(p) not in existing]
    if additions:
        os.environ["PATH"] = os.pathsep.join(additions + [existing])


def _system_ram_gb() -> float:
    try:
        import ctypes

        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [
                ("dwLength", ctypes.c_ulong),
                ("dwMemoryLoad", ctypes.c_ulong),
                ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong),
                ("ullTotalPageFile", ctypes.c_ulonglong),
                ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong),
                ("ullAvailVirtual", ctypes.c_ulonglong),
                ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
            ]

        stat = MEMORYSTATUSEX()
        stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat))
        return round(stat.ullTotalPhys / (1024 ** 3), 1)
    except Exception:
        return 8.0


@lru_cache(maxsize=1)
def detect_hardware() -> HardwareProfile:
    cpu_cores = os.cpu_count() or 4
    ram_gb = _system_ram_gb()
    gpu_name = ""
    vram_gb = 0.0
    cuda_available = False
    try:
        import ctranslate2
        cuda_available = ctranslate2.get_cuda_device_count() > 0
    except Exception:
        cuda_available = False
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
            timeout=3,
            text=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).strip()
        if out:
            line = out.splitlines()[0]
            parts = [p.strip() for p in line.split(",")]
            gpu_name = parts[0]
            if len(parts) > 1:
                vram_gb = round(float(parts[1]) / 1024.0, 1)
    except Exception:
        pass
    # Recommend Whisper Small initially for fast, accurate local response.
    recommended_model = "small" if (ram_gb >= 6 or vram_gb >= 2) else "base"
    recommended_device = "auto" if cuda_available else "cpu"
    return HardwareProfile(
        cpu_cores=cpu_cores,
        ram_gb=ram_gb,
        gpu_name=gpu_name,
        vram_gb=vram_gb,
        cuda_available=cuda_available,
        recommended_model=recommended_model,
        recommended_device=recommended_device,
    )


def _normalize_model_name(model_name: str, language: str = "en") -> str:
    name = (model_name or "small").strip().lower()
    valid = {m[0] for m in WHISPER_MODELS}
    if name not in valid:
        name = "small"
    return name


class _FasterWhisperAdapter:
    """Thread-safe wrapper around faster-whisper with automatic CUDA -> CPU int8 fallback."""

    def __init__(self, model_name: str = "small", device_mode: str = "auto"):
        self.model_name = _normalize_model_name(model_name)
        self.device_mode = (device_mode or "auto").lower()
        self.active_device = "cpu"
        self.compute_type = "int8"
        self._lock = threading.Lock()
        self._model = self._load_model(self.device_mode)

    def _load_model(self, mode: str):
        from faster_whisper import WhisperModel
        _ensure_cuda_path()
        cpu_threads = max(2, min(8, (os.cpu_count() or 4) // 2))
        if mode in ("auto", "gpu", "cuda"):
            try:
                import ctranslate2
                if ctranslate2.get_cuda_device_count() > 0:
                    model = WhisperModel(
                        self.model_name,
                        device="cuda",
                        compute_type="int8_float16",
                    )
                    self.active_device = "cuda"
                    self.compute_type = "int8_float16"
                    return model
            except Exception:
                if mode == "gpu":
                    raise
        model = WhisperModel(
            self.model_name,
            device="cpu",
            compute_type="int8",
            cpu_threads=cpu_threads,
        )
        self.active_device = "cpu"
        self.compute_type = "int8"
        return model

    def transcribe(
        self,
        samples,
        initial_prompt: str = "",
        language: str | None = "en",
        beam_size: int = 3,
        abort_callback=None,
    ):
        with self._lock:
            lang = None if language in (None, "", "auto") else language
            try:
                segments, info = self._model.transcribe(
                    samples,
                    language=lang,
                    initial_prompt=initial_prompt or None,
                    beam_size=beam_size,
                    best_of=beam_size,
                    condition_on_previous_text=False,
                    vad_filter=False,
                    no_speech_threshold=0.65,
                    log_prob_threshold=-1.2,
                    compression_ratio_threshold=2.4,
                )
                out = []
                for seg in segments:
                    if abort_callback and abort_callback():
                        return [], getattr(info, "language", lang or "en")
                    out.append(seg)
                return out, getattr(info, "language", lang or "en")
            except RuntimeError as exc:
                # e.g., cublas64_12.dll missing at encode time -> fallback to CPU int8
                if self.active_device == "cuda" and self.device_mode == "auto":
                    self._model = self._load_model("cpu")
                    segments, info = self._model.transcribe(
                        samples,
                        language=lang,
                        initial_prompt=initial_prompt or None,
                        beam_size=beam_size,
                        condition_on_previous_text=False,
                        vad_filter=False,
                        no_speech_threshold=0.65,
                    )
                    return list(segments), getattr(info, "language", lang or "en")
                raise VoiceError(f"Speech engine error: {exc}") from exc


@lru_cache(maxsize=2)
def _cached_faster_engine(model_name: str, device_mode: str) -> _FasterWhisperAdapter:
    return _FasterWhisperAdapter(model_name=model_name, device_mode=device_mode)


@lru_cache(maxsize=1)
def engine(model_name: str = "small", device_mode: str = "auto"):
    """Return the cached recognition engine (faster-whisper preferred, whisper.cpp fallback)."""
    try:
        import faster_whisper  # noqa: F401
        return _cached_faster_engine(_normalize_model_name(model_name), (device_mode or "auto").lower())
    except ImportError:
        pass
    if not MODEL.is_file():
        raise VoiceError("Offline voice model missing. Run setup_voice.py and restart Sayona.")
    try:
        from pywhispercpp.model import Model
        return Model(
            str(MODEL), language="en", n_threads=4, no_context=True,
            print_progress=False, print_timestamps=False, print_realtime=False,
            redirect_whispercpp_logs_to=None,
        )
    except (ImportError, OSError, RuntimeError, ValueError) as exc:
        raise VoiceError("Offline voice engine unavailable. Install requirements.txt and restart.") from exc


atexit.register(engine.cache_clear)
atexit.register(_cached_faster_engine.cache_clear)


@lru_cache(maxsize=1)
def _silero_vad():
    try:
        from faster_whisper.vad import get_vad_model
        return get_vad_model()
    except Exception:
        return None


class SileroStreamVAD:
    """Streaming frame-by-frame Silero VAD probability tracker."""

    def __init__(self, threshold: float = 0.42):
        self.threshold = threshold
        self._model = _silero_vad()
        self._available = self._model is not None
        if self._available:
            import numpy as np
            self._h = np.zeros((1, 1, 128), dtype="float32")
            self._c = np.zeros((1, 1, 128), dtype="float32")
            self._context = np.zeros((1, 64), dtype="float32")

    @property
    def available(self) -> bool:
        return self._available

    def speech_prob(self, samples_f32) -> float:
        if not self._available or len(samples_f32) != 512:
            return 0.0
        import numpy as np
        frame = samples_f32.reshape(1, 512).astype("float32", copy=False)
        inp = np.concatenate([self._context, frame], axis=1)
        out, self._h, self._c = self._model.session.run(
            None, {"input": inp, "h": self._h, "c": self._c}
        )
        self._context = frame[:, -64:]
        return float(np.asarray(out).reshape(-1)[0])


class Detector:
    """Adaptive voice activity detector with pre-buffer, natural pause tolerance, and Silero VAD."""

    def __init__(
        self,
        silence_seconds: float | None = None,
        sensitivity: float = 1.0,
        use_vad: bool = True,
        max_seconds: float = 24.0,
        block_seconds: float = FRAMES / RATE,
    ):
        self.before = deque(maxlen=10)  # ~320-500 ms lead-in
        self.audio = []
        self.floor = 32.0
        self.levels = deque(maxlen=10)
        self.hits = 0
        self.quiet = 0
        self.sensitivity = max(0.3, min(2.5, float(sensitivity)))
        self.quiet_limit = (
            17 if silence_seconds is None else max(12, int(round(float(silence_seconds) / block_seconds)))
        )
        self.max_blocks = max(100, int(round(float(max_seconds) / block_seconds)))
        self._vad = SileroStreamVAD(threshold=max(0.25, min(0.75, 0.45 / self.sensitivity))) if use_vad else None

    def feed(self, raw, level, samples_f32=None):
        self.levels.append(level)
        # Learn steady background even if a fan opened the gate on the first blocks.
        if len(self.levels) == self.levels.maxlen and max(self.levels) <= max(1.0, min(self.levels)) * 1.28:
            background = sum(self.levels) / len(self.levels)
            self.floor = min(1800.0, background)
            if 0 < len(self.audio) <= len(self.levels) * 2 and self.quiet == 0:
                self.audio.clear()
                self.hits = 0
                self.before.clear()

        vad_speech = False
        if self._vad and self._vad.available and samples_f32 is not None and len(samples_f32) == 512:
            vad_speech = self._vad.speech_prob(samples_f32) >= self._vad.threshold

        gate_on = max(48.0 / self.sensitivity, self.floor * (1.85 / self.sensitivity))
        gate_hold = max(42.0 / self.sensitivity, self.floor * (1.45 / self.sensitivity))

        if not self.audio:
            self.before.append(raw)
            if level >= gate_on or (vad_speech and level >= max(22.0, self.floor * 1.15)):
                self.hits += 1
                if self.hits >= 3:
                    self.audio = list(self.before)
            else:
                self.hits = 0
                self.floor = min(1800.0, self.floor * 0.90 + level * 0.10)
        else:
            self.audio.append(raw)
            is_speech = level >= gate_hold or (vad_speech and level >= max(20.0, self.floor * 1.1))
            self.quiet = 0 if is_speech else self.quiet + 1
        return self.quiet >= self.quiet_limit or len(self.audio) >= self.max_blocks


def list_input_devices() -> list[tuple[int, str]]:
    """Return deduplicated (device_index, device_name) for available input microphones."""
    try:
        import sounddevice as sd
        devices = sd.query_devices()
        default_idx = sd.default.device[0] if isinstance(sd.default.device, (list, tuple)) else None
        seen = {}
        for idx, dev in enumerate(devices):
            if dev.get("max_input_channels", 0) <= 0:
                continue
            name = str(dev.get("name", f"Device {idx}")).strip()
            # Prefer default or first occurrence of each physical device name
            if name not in seen or idx == default_idx:
                seen[name] = idx
        return [(idx, name) for name, idx in seen.items()]
    except Exception:
        return []


def resolve_device_index(device_name: str = "") -> int | None:
    if not device_name:
        return None
    for idx, name in list_input_devices():
        if name.casefold() == device_name.casefold():
            return idx
    return None


def calibrate_microphone(device_name: str = "", duration: float = 1.4, on_level=None) -> dict:
    """Measure ambient noise floor and return recommended sensitivity settings."""
    try:
        import numpy as np
        import sounddevice as sd
    except (ImportError, OSError) as exc:
        raise VoiceError("Audio support missing.") from exc
    dev_idx = resolve_device_index(device_name)
    levels = []
    blocks = max(5, int(duration * RATE / FRAMES))
    try:
        with sd.RawInputStream(
            samplerate=RATE, channels=1, dtype="int16", blocksize=FRAMES, device=dev_idx
        ) as stream:
            for _ in range(blocks):
                data, _ = stream.read(FRAMES)
                samples = np.frombuffer(bytes(data), dtype="<i2").astype(np.float32)
                lv = math.sqrt(float(np.mean(samples * samples))) if len(samples) else 0.0
                levels.append(lv)
                if on_level:
                    on_level(lv)
    except Exception as exc:
        raise VoiceError(f"Microphone calibration failed: {exc}") from exc
    avg_floor = sum(levels) / max(1, len(levels))
    peak_floor = max(levels) if levels else avg_floor
    # Recommend higher sensitivity for very quiet mics, lower for noisy rooms
    if avg_floor < 40:
        sensitivity = 1.25
    elif avg_floor < 140:
        sensitivity = 1.0
    else:
        sensitivity = 0.8
    return {
        "noise_floor": round(avg_floor, 1),
        "peak_floor": round(peak_floor, 1),
        "recommended_sensitivity": sensitivity,
    }


def preprocess_audio(raw: bytes, noise_suppress: bool = True):
    """Remove DC offset, apply gentle noise-gate suppression, and normalize RMS cleanly."""
    import numpy as np
    samples = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    if not len(samples):
        return samples
    # High-pass DC removal
    samples = samples - float(np.mean(samples))
    peak = float(np.max(np.abs(samples)))
    if peak < 0.0018:
        return np.zeros(0, dtype=np.float32)
    if noise_suppress and len(samples) >= 512:
        # Soft spectral/RMS noise floor attenuation on quiet frames
        frame_len = 256
        n_frames = len(samples) // frame_len
        if n_frames >= 4:
            framed = samples[:n_frames * frame_len].reshape(n_frames, frame_len)
            rms_frames = np.sqrt(np.mean(framed * framed, axis=1))
            floor_est = float(np.percentile(rms_frames, 15))
            if floor_est > 0.0005:
                gains = np.clip((rms_frames - floor_est * 0.85) / np.maximum(rms_frames, 1e-6), 0.15, 1.0)
                framed *= gains[:, None]
    # Automatic volume normalization via RMS target with soft peak ceiling
    rms = float(np.sqrt(np.mean(samples * samples)))
    if rms > 1e-5:
        gain = min(10.0, 0.12 / rms, 0.88 / max(peak, 1e-5))
        samples = samples * gain
    return np.clip(samples, -1.0, 1.0).astype(np.float32, copy=False)


def wake_hint(phrase):
    phrase = " ".join(phrase.split()) or "Sayona"
    return phrase if re.match(r"^(hey|hi|ok|okay)[,\s]", phrase, re.I) else "Hey " + phrase


def build_initial_prompt(wake: str = "Sayona", custom_vocab: str = "", language: str = "en") -> str:
    extra = [w.strip() for w in re.split(r"[,;\n]+", custom_vocab or "") if w.strip()]
    merged = []
    seen = set()
    for word in [wake_hint(wake), *DEFAULT_VOCABULARY, *extra]:
        key = word.casefold()
        if key not in seen:
            seen.add(key)
            merged.append(word)
    return ", ".join(merged[:24]) + "."


def _clean_transcript(text: str, wake: str = "Sayona") -> str:
    text = " ".join((text or "").split()).strip()
    if not text or _HALLUCINATION_RE.fullmatch(text):
        return ""
    # Correct common Whisper misspellings of Sayona at start of phrase
    if wake.casefold() == "sayona":
        text = re.sub(
            r"^((?:hey|hi|ok|okay)[,\s]+)?(?:siona|say\s+ona|sayana|saiyona|sayonaa)\b",
            lambda m: f"{m.group(1) or ''}Sayona",
            text,
            flags=re.IGNORECASE,
        )
    return text


def _is_duplicate_transcript(text: str, window_sec: float = 1.5) -> bool:
    if not text:
        return False
    now = time.monotonic()
    norm = re.sub(r"[^\w\s]", "", text.casefold()).strip()
    with _LAST_LOCK:
        prev_text = _LAST_TRANSCRIPT["text"]
        prev_time = _LAST_TRANSCRIPT["time"]
        if norm and norm == prev_text and (now - prev_time) < window_sec:
            return True
        _LAST_TRANSCRIPT["text"] = norm
        _LAST_TRANSCRIPT["time"] = now
    return False


def transcribe_detailed(
    raw: bytes,
    stop: threading.Event,
    wake: str = "Sayona",
    model_name: str = "small",
    language: str = "en",
    device_mode: str = "auto",
    noise_suppress: bool = True,
    custom_vocab: str = "",
    dedupe: bool = True,
) -> TranscriptResult:
    samples = preprocess_audio(raw, noise_suppress=noise_suppress)
    if not len(samples) or stop.is_set():
        return TranscriptResult("")
    t0 = time.perf_counter()
    prompt = build_initial_prompt(wake, custom_vocab, language)
    eng = engine()
    if isinstance(eng, _FasterWhisperAdapter) or hasattr(eng, "active_device"):
        # If engine() was patched in tests, respect it; otherwise use configured cached adapter
        if type(eng) is _FasterWhisperAdapter:
            eng = _cached_faster_engine(_normalize_model_name(model_name), (device_mode or "auto").lower())
        segments, detected_lang = eng.transcribe(
            samples,
            initial_prompt=prompt,
            language=language,
            beam_size=3,
            abort_callback=stop.is_set,
        )
        if stop.is_set():
            return TranscriptResult("")
        pieces = []
        confs = []
        for seg in segments:
            seg_text = getattr(seg, "text", "").strip()
            if not seg_text:
                continue
            no_speech = getattr(seg, "no_speech_prob", 0.0)
            avg_logprob = getattr(seg, "avg_logprob", -0.3)
            if no_speech > 0.75 and avg_logprob < -1.0:
                continue
            pieces.append(seg_text)
            confs.append(math.exp(max(-3.0, min(0.0, avg_logprob))))
        raw_text = " ".join(pieces)
        conf = sum(confs) / len(confs) if confs else 1.0
    else:
        segments = eng.transcribe(
            samples,
            initial_prompt=prompt,
            extract_probability=True,
            abort_callback=stop.is_set,
        )
        if stop.is_set():
            return TranscriptResult("")
        pieces = [seg.text.strip() for seg in segments if getattr(seg, "probability", 1.0) >= 0.25]
        raw_text = " ".join(pieces)
        detected_lang = language or "en"
        conf = 1.0

    text = _clean_transcript(raw_text, wake=wake)
    if dedupe and _is_duplicate_transcript(text):
        return TranscriptResult("")
    latency_ms = int((time.perf_counter() - t0) * 1000)
    return TranscriptResult(text=text, latency_ms=latency_ms, language=detected_lang, confidence=conf)


def transcribe(
    raw,
    stop,
    wake="Sayona",
    model_name="small",
    language="en",
    device_mode="auto",
    noise_suppress=True,
    custom_vocab="",
):
    return transcribe_detailed(
        raw,
        stop,
        wake=wake,
        model_name=model_name,
        language=language,
        device_mode=device_mode,
        noise_suppress=noise_suppress,
        custom_vocab=custom_vocab,
        dedupe=False,
    ).text


def dictate(
    wait_seconds=7,
    stop_event=None,
    wake="Sayona",
    meter=None,
    device_name="",
    model_name="small",
    language="en",
    device_mode="auto",
    silence_seconds=1.6,
    sensitivity=1.0,
    noise_suppress=True,
    custom_vocab="",
    on_result=None,
):
    stop = stop_event or threading.Event()
    if stop.is_set():
        return ""
    eng = engine()
    if type(eng) is _FasterWhisperAdapter:
        _cached_faster_engine(_normalize_model_name(model_name), (device_mode or "auto").lower())
    try:
        import numpy as np
        import sounddevice as sd
    except (ImportError, OSError) as exc:
        raise VoiceError("Audio support missing. Install requirements.txt and restart.") from exc
    detector = Detector(silence_seconds=silence_seconds, sensitivity=sensitivity, use_vad=True)
    dev_idx = resolve_device_index(device_name)
    try:
        if stop.is_set():
            return ""
        with sd.RawInputStream(
            samplerate=RATE, channels=1, dtype="int16", blocksize=FRAMES, device=dev_idx
        ) as stream:
            elapsed = 0
            while not stop.is_set():
                data, overflow = stream.read(FRAMES)
                if stop.is_set():
                    return ""
                raw = bytes(data)
                samples_i16 = np.frombuffer(raw, dtype="<i2").astype(np.float32)
                samples_f32 = samples_i16 / 32768.0
                level = math.sqrt(float(np.mean(samples_i16 * samples_i16))) if len(samples_i16) else 0.0
                if meter:
                    meter(level)
                if detector.feed(raw, level, samples_f32=samples_f32):
                    break
                elapsed += FRAMES
                if wait_seconds and not detector.audio and elapsed >= RATE * wait_seconds:
                    return ""
    except (sd.PortAudioError, OSError, ValueError) as exc:
        raise VoiceError("Mic unavailable. Check Windows input device and microphone permissions.") from exc
    if stop.is_set() or not detector.audio:
        return ""
    if meter:
        meter(-1)
    result = transcribe_detailed(
        b"".join(detector.audio),
        stop,
        wake=wake,
        model_name=model_name,
        language=language,
        device_mode=device_mode,
        noise_suppress=noise_suppress,
        custom_vocab=custom_vocab,
        dedupe=True,
    )
    if on_result and result.text:
        on_result(result)
    return result.text


def is_sleep_command(text: str) -> bool:
    return bool(_SLEEP_RE.match(" ".join((text or "").strip().split())))


def wake_command(heard, phrase):
    """None means no wake phrase. Empty string means just the wake phrase."""
    if not phrase.strip():
        return None
    phrase = " ".join(phrase.split())
    names = [phrase]
    if phrase.casefold() == "sayona":
        names.extend(["siona", "say ona", "sayana", "saiyona", "hey sona"])
    variants = "|".join(
        r"[,\s]+".join(re.escape(word) for word in re.split(r"[,\s]+", name))
        for name in names
    )
    match = re.match(
        rf"^(?:(?:hey|hi|ok|okay)[,\s]+)?(?:{variants})(?=$|[\s,.?!:;-])",
        heard.strip(),
        re.I,
    )
    return heard.strip()[match.end():].lstrip(" .?!,:;-") if match else None
