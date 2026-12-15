"""Exercise the local voice path without a model, microphone or network."""
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import voice


class VoiceTest(unittest.TestCase):
    def test_wake_phrase_must_start_the_utterance(self):
        parse = voice.wake_command
        self.assertEqual(parse("Hey, Sayona! Open Spotify.", "Sayona"), "Open Spotify.")
        self.assertEqual(parse("Siona, my schedule?", "Sayona"), "my schedule?")
        self.assertEqual(parse("Okay Sayona!", "Sayona"), "")
        self.assertEqual(parse("Hey, Comet, hi", "hey comet"), "hi")
        self.assertEqual(voice.wake_hint("Hey Comet"), "Hey Comet")
        self.assertIsNone(parse("My friend Sayona is here.", "Sayona"))
        self.assertIsNone(parse("Sayonara!", "Sayona"))
        self.assertIsNone(parse("Hey Sayona", "Comet"))

    def test_detector_preserves_start_and_waits_through_short_pauses(self):
        detector = voice.Detector()
        for level in [15] * 20 + [500] + [12] * 5:
            self.assertFalse(detector.feed(b"noise", level))
        self.assertFalse(detector.audio)
        for level in [110] * 6 + [0] * 12 + [150] * 3 + [0] * 16:
            self.assertFalse(detector.feed(b"voice", level))
        self.assertTrue(detector.feed(b"end", 0))
        self.assertIn(b"noise", detector.audio)
        self.assertEqual(detector.audio.count(b"voice"), 37)

    def test_steady_noise_does_not_hold_the_mic_open(self):
        detector = voice.Detector()
        for level in [280, 291, 270, 279] * 8:
            self.assertFalse(detector.feed(b"fan", level))
        self.assertFalse(detector.audio)
        for level in [1200, 800, 1400] * 5 + [280] * 16:
            self.assertFalse(detector.feed(b"phrase", level))
        self.assertTrue(detector.feed(b"end", 280))

    def test_cancel_before_start_does_not_load_the_model(self):
        stop = threading.Event()
        stop.set()
        with patch.object(voice, "engine") as engine:
            self.assertEqual(voice.dictate(stop_event=stop), "")
            engine.assert_not_called()

    @patch("voice.speech_engine.engine")
    @patch("sounddevice.RawInputStream")
    def test_mute_during_capture_closes_stream_and_discards_audio(self, stream, engine):
        stop = threading.Event()
        stream.return_value.__enter__.return_value.read.return_value = (b"\x00\x01"*voice.FRAMES, False)
        self.assertEqual(voice.dictate(stop_event=stop, meter=lambda level: stop.set()), "")
        stream.return_value.__exit__.assert_called_once()
        engine.return_value.transcribe.assert_not_called()

    @patch("voice.speech_engine.engine")
    def test_cancel_during_recognition_and_ignore_low_confidence(self, engine):
        stop = threading.Event()
        raw = b"\x00\x01" * voice.FRAMES
        segment = SimpleNamespace(text="Hey Sayona, open Chrome", probability=.1)
        engine.return_value.transcribe.return_value = [segment]
        self.assertEqual(voice.transcribe(raw, stop), "")
        segment.probability = .99
        engine.return_value.transcribe.side_effect = lambda *a, **kw: stop.set() or [segment]
        self.assertEqual(voice.transcribe(raw, stop), "")



    def test_kokoro_tts_voices_and_polish(self):
        import numpy as np
        from voice import tts
        raw = np.sin(np.linspace(0, 40, 2400, dtype=np.float32)) * 0.5
        polished = tts.polish_audio(raw, 24000, enabled=True)
        self.assertEqual(len(polished), len(raw))
        self.assertLessEqual(float(np.max(np.abs(polished))), 1.0)
        if tts.kokoro_available():
            for v in ("af_heart", "af_bella"):
                samples, sr = tts.synthesize("Systems are online.", voice=v)
                self.assertEqual(sr, 24000)
                self.assertGreater(len(samples), 1000)
