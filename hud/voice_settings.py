"""Advanced Voice Settings, Live Microphone Test, and Long-Term Memory Inspector for the JARVIS HUD."""
import threading
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFrame, QHBoxLayout, QLabel,
    QLineEdit, QListWidget, QListWidgetItem, QProgressBar, QPushButton,
    QScrollArea, QSpinBox, QTabWidget, QVBoxLayout, QWidget,
)

import voice


class VoiceSettingsPanel(QWidget):
    """Holographic Voice Settings, Live Mic Test, and Memory Inspector panel."""

    def __init__(self, app, parent=None):
        super().__init__(parent)
        self.app = app
        self._test_stop = threading.Event()
        self._test_job = None
        self._cal_job = None
        self._live_level = 0.0
        self._meter_timer = QTimer(self)
        self._meter_timer.timeout.connect(self._tick_meter)
        self._build_ui()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(10)

        hw = voice.detect_hardware()
        gpu_txt = f"{hw.gpu_name} ({hw.vram_gb:.1f} GB VRAM)" if hw.gpu_name else "No NVIDIA GPU detected"
        hw_label = QLabel(
            f"HARDWARE: {hw.cpu_cores} CPU cores · {hw.ram_gb:.0f} GB RAM · {gpu_txt} · "
            f"Recommended: {hw.recommended_model.upper()} ({hw.recommended_device.upper()})"
        )
        hw_label.setStyleSheet("color: #55DFFF; font-size: 11px; font-weight: bold;")
        hw_label.setWordWrap(True)
        root.addWidget(hw_label)

        tabs = QTabWidget()
        tabs.setStyleSheet(
            "QTabWidget::pane { border: 1px solid #123B58; background: rgba(2,11,19,210); }"
            "QTabBar::tab { background: #03111C; color: #83D9FF; padding: 6px 14px; border: 1px solid #123B58; }"
            "QTabBar::tab:selected { background: #04253D; color: #00FFD0; border-bottom: 2px solid #00BFFF; }"
        )

        # --- Tab 1: Voice & Mic Test ---
        voice_tab = QWidget()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(voice_tab)
        vlay = QVBoxLayout(voice_tab)
        vlay.setSpacing(8)

        # Microphone device
        vlay.addWidget(QLabel("Microphone Input Device:"))
        mic_row = QHBoxLayout()
        self.mic_combo = QComboBox()
        self.refresh_mics_btn = QPushButton("Refresh")
        self.refresh_mics_btn.clicked.connect(self.refresh_devices)
        mic_row.addWidget(self.mic_combo, 1)
        mic_row.addWidget(self.refresh_mics_btn)
        vlay.addLayout(mic_row)

        # Live level meter + Mic Test + Auto-Calibrate
        vlay.addWidget(QLabel("Live Microphone Level & Test:"))
        self.level_bar = QProgressBar()
        self.level_bar.setRange(0, 100)
        self.level_bar.setTextVisible(True)
        self.level_bar.setFormat("Input Level: %p%")
        self.level_bar.setStyleSheet(
            "QProgressBar { border: 1px solid #123B58; background: #01080F; color: #E8FCFF; height: 18px; }"
            "QProgressBar::chunk { background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #008CFF, stop:1 #00FFD0); }"
        )
        vlay.addWidget(self.level_bar)

        test_row = QHBoxLayout()
        self.test_mic_btn = QPushButton("Test Microphone (Speak)")
        self.test_mic_btn.clicked.connect(self.run_mic_test)
        self.calibrate_btn = QPushButton("Auto-Calibrate Noise Floor")
        self.calibrate_btn.clicked.connect(self.run_calibration)
        test_row.addWidget(self.test_mic_btn)
        test_row.addWidget(self.calibrate_btn)
        vlay.addLayout(test_row)

        self.test_result_label = QLabel("Last recognized: —  |  Latency: —")
        self.test_result_label.setWordWrap(True)
        self.test_result_label.setStyleSheet("color: #00FFD0; font-size: 12px; padding: 4px;")
        vlay.addWidget(self.test_result_label)

        # Model & Device Mode & Language
        grid_row1 = QHBoxLayout()
        m_col = QVBoxLayout()
        m_col.addWidget(QLabel("Whisper Model:"))
        self.model_combo = QComboBox()
        for key, desc in voice.WHISPER_MODELS:
            self.model_combo.addItem(desc, key)
        m_col.addWidget(self.model_combo)
        grid_row1.addLayout(m_col, 1)

        d_col = QVBoxLayout()
        d_col.addWidget(QLabel("Compute Mode:"))
        self.device_combo = QComboBox()
        self.device_combo.addItem("Auto (GPU if available, else CPU int8)", "auto")
        self.device_combo.addItem("GPU (CUDA float16/int8)", "gpu")
        self.device_combo.addItem("CPU (int8 quantized)", "cpu")
        d_col.addWidget(self.device_combo)
        grid_row1.addLayout(d_col, 1)
        vlay.addLayout(grid_row1)

        grid_row2 = QHBoxLayout()
        l_col = QVBoxLayout()
        l_col.addWidget(QLabel("Recognition Language:"))
        self.lang_combo = QComboBox()
        for key, desc in voice.LANGUAGE_MODES:
            self.lang_combo.addItem(desc, key)
        l_col.addWidget(self.lang_combo)
        grid_row2.addLayout(l_col, 1)

        w_col = QVBoxLayout()
        w_col.addWidget(QLabel("Wake Phrase:"))
        self.wake_edit = QLineEdit()
        self.wake_edit.setPlaceholderText("Sayona")
        w_col.addWidget(self.wake_edit)
        grid_row2.addLayout(w_col, 1)
        vlay.addLayout(grid_row2)

        # Sensitivity, Silence Timeout, Conversation Timeout
        tune_row = QHBoxLayout()
        s_col = QVBoxLayout()
        s_col.addWidget(QLabel("Mic Sensitivity:"))
        self.sens_spin = QDoubleSpinBox()
        self.sens_spin.setRange(0.4, 2.2)
        self.sens_spin.setSingleStep(0.1)
        s_col.addWidget(self.sens_spin)
        tune_row.addLayout(s_col)

        sil_col = QVBoxLayout()
        sil_col.addWidget(QLabel("Silence Timeout (s):"))
        self.silence_spin = QDoubleSpinBox()
        self.silence_spin.setRange(0.8, 3.5)
        self.silence_spin.setSingleStep(0.1)
        sil_col.addWidget(self.silence_spin)
        tune_row.addLayout(sil_col)

        conv_col = QVBoxLayout()
        conv_col.addWidget(QLabel("Conversation Window (s):"))
        self.conv_spin = QSpinBox()
        self.conv_spin.setRange(10, 60)
        self.conv_spin.setSingleStep(5)
        conv_col.addWidget(self.conv_spin)
        tune_row.addLayout(conv_col)
        vlay.addLayout(tune_row)

        self.noise_box = QCheckBox("Enable adaptive noise suppression & volume normalization")
        vlay.addWidget(self.noise_box)

        vlay.addWidget(QLabel("Custom Vocabulary Hints (comma-separated):"))
        self.vocab_edit = QLineEdit()
        self.vocab_edit.setPlaceholderText(", ".join(voice.DEFAULT_VOCABULARY))
        vlay.addWidget(self.vocab_edit)

        save_row = QHBoxLayout()
        self.save_voice_btn = QPushButton("Save Voice Settings")
        self.save_voice_btn.clicked.connect(self.save_settings)
        save_row.addStretch(1)
        save_row.addWidget(self.save_voice_btn)
        vlay.addLayout(save_row)

        tabs.addTab(scroll, "Voice & Microphone Test")

        # --- Tab 2: Memory Inspector ---
        mem_tab = QWidget()
        mlay = QVBoxLayout(mem_tab)
        mlay.setSpacing(8)
        mlay.addWidget(QLabel("Saved Long-Term Preferences & Memories (SQLite):"))
        self.mem_list = QListWidget()
        mlay.addWidget(self.mem_list, 1)

        add_mem_row = QHBoxLayout()
        self.mem_key_edit = QLineEdit()
        self.mem_key_edit.setPlaceholderText("Key (e.g. favorite_teams, preferred_city)")
        self.mem_val_edit = QLineEdit()
        self.mem_val_edit.setPlaceholderText("Value (e.g. Real Madrid, Dhaka)")
        self.mem_save_btn = QPushButton("Add / Update")
        self.mem_save_btn.clicked.connect(self.add_or_update_memory)
        self.mem_del_btn = QPushButton("Delete Selected")
        self.mem_del_btn.clicked.connect(self.delete_selected_memory)
        add_mem_row.addWidget(self.mem_key_edit, 1)
        add_mem_row.addWidget(self.mem_val_edit, 1)
        add_mem_row.addWidget(self.mem_save_btn)
        add_mem_row.addWidget(self.mem_del_btn)
        mlay.addLayout(add_mem_row)

        tabs.addTab(mem_tab, "Conversational Memory")

        # --- Tab 3: Developer Diagnostics ---
        diag_tab = QWidget()
        dlay = QVBoxLayout(diag_tab)
        dlay.setSpacing(6)
        dlay.addWidget(QLabel("Developer Diagnostics (Last Command / App Control Trace):"))
        self.diag_label = QLabel("No commands traced yet.")
        self.diag_label.setWordWrap(True)
        self.diag_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.diag_label.setStyleSheet(
            "color: #83D9FF; background: #01080F; border: 1px solid #123B58; "
            "padding: 10px; font-family: Consolas, monospace; font-size: 12px;"
        )
        dlay.addWidget(self.diag_label, 1)
        tabs.addTab(diag_tab, "Diagnostics")

        root.addWidget(tabs, 1)

    def refresh_devices(self):
        current = self.app.preference("sayona_mic_device", "")
        self.mic_combo.clear()
        self.mic_combo.addItem("System Default Microphone", "")
        for _idx, name in voice.list_input_devices():
            self.mic_combo.addItem(name, name)
        idx = self.mic_combo.findData(current)
        if idx >= 0:
            self.mic_combo.setCurrentIndex(idx)

    def load_from_app(self):
        self.refresh_devices()
        m_idx = self.model_combo.findData(self.app.preference("sayona_whisper_model", "small"))
        if m_idx >= 0:
            self.model_combo.setCurrentIndex(m_idx)
        d_idx = self.device_combo.findData(self.app.preference("sayona_whisper_device", "auto"))
        if d_idx >= 0:
            self.device_combo.setCurrentIndex(d_idx)
        l_idx = self.lang_combo.findData(self.app.preference("sayona_whisper_lang", "en"))
        if l_idx >= 0:
            self.lang_combo.setCurrentIndex(l_idx)
        self.wake_edit.setText(self.app.wake_phrase())
        self.sens_spin.setValue(float(self.app.preference("sayona_mic_sensitivity", "1.0")))
        self.silence_spin.setValue(float(self.app.preference("sayona_silence_timeout", "1.6")))
        self.conv_spin.setValue(int(float(self.app.preference("sayona_conv_timeout", "30"))))
        self.noise_box.setChecked(self.app.preference("sayona_noise_suppress", "1") == "1")
        self.vocab_edit.setText(self.app.preference("sayona_custom_vocab", ", ".join(voice.DEFAULT_VOCABULARY)))
        last_heard = getattr(self.app, "_last_transcript", "") or "—"
        last_ms = getattr(self.app, "_last_asr_ms", 0)
        self.test_result_label.setText(
            f"Last recognized: {last_heard}  |  Latency: {last_ms} ms" if last_ms else f"Last recognized: {last_heard}"
        )
        self.refresh_memories()
        self.refresh_diagnostics()
        if not self._meter_timer.isActive():
            self._meter_timer.start(80)

    def refresh_diagnostics(self):
        diag = getattr(self.app, "_app_diag", None) or {}
        lines = [
            f"Recognized speech:      {diag.get('speech', '—')}",
            f"Detected intent:        {diag.get('intent', '—')}",
            f"Extracted app name:     {diag.get('extracted_app', '—')}",
            f"Matched application:    {diag.get('matched_app', '—')}",
            f"Execution result:       {diag.get('execution_result', '—')}",
            f"Verification result:    {diag.get('verification', '—')}",
            f"Actual error message:   {diag.get('error', '—')}",
        ]
        self.diag_label.setText("\n".join(lines))

    def save_settings(self):
        with self.app.db:
            self.app.set_preference("sayona_mic_device", self.mic_combo.currentData() or "")
            self.app.set_preference("sayona_whisper_model", self.model_combo.currentData() or "small")
            self.app.set_preference("sayona_whisper_device", self.device_combo.currentData() or "auto")
            self.app.set_preference("sayona_whisper_lang", self.lang_combo.currentData() or "en")
            self.app.set_preference("sayona_wake_word", self.wake_edit.text().strip() or "Sayona")
            self.app.set_preference("sayona_mic_sensitivity", f"{self.sens_spin.value():.2f}")
            self.app.set_preference("sayona_silence_timeout", f"{self.silence_spin.value():.2f}")
            self.app.set_preference("sayona_conv_timeout", str(self.conv_spin.value()))
            self.app.set_preference("sayona_noise_suppress", "1" if self.noise_box.isChecked() else "0")
            self.app.set_preference("sayona_custom_vocab", self.vocab_edit.text().strip())
        # Reset cached engine if model/device changed
        voice.engine.cache_clear()
        voice._cached_faster_engine.cache_clear()
        self.app.cancel_capture()
        self.test_result_label.setText("Voice settings saved.")

    def _tick_meter(self):
        if not self.isVisible():
            self._meter_timer.stop()
            return
        lv = max(self._live_level, max(0.0, float(getattr(self.app, "_mic_level", 0.0))))
        pct = min(100, int((lv / 1400.0) * 100))
        self.level_bar.setValue(pct)
        if self._test_job is not None and self._test_job.done():
            job = self._test_job
            self._test_job = None
            self.test_mic_btn.setEnabled(True)
            self._live_level = 0.0
            try:
                res = job.result()
                if res and res.text:
                    self.test_result_label.setText(
                        f"Recognized ({res.language}): “{res.text}”  |  Latency: {res.latency_ms} ms"
                    )
                else:
                    self.test_result_label.setText("No speech detected during mic test. Check mic or sensitivity.")
            except Exception as exc:
                self.test_result_label.setText(f"Mic test error: {exc}")
        if self._cal_job is not None and self._cal_job.done():
            job = self._cal_job
            self._cal_job = None
            self.calibrate_btn.setEnabled(True)
            self._live_level = 0.0
            try:
                info = job.result()
                self.sens_spin.setValue(info["recommended_sensitivity"])
                self.test_result_label.setText(
                    f"Calibrated: noise floor {info['noise_floor']}, sensitivity set to {info['recommended_sensitivity']}."
                )
            except Exception as exc:
                self.test_result_label.setText(f"Calibration failed: {exc}")

    def run_mic_test(self):
        if self._test_job is not None:
            return
        self.app.cancel_capture()
        self.test_mic_btn.setEnabled(False)
        self.test_result_label.setText("Listening for mic test… Speak a full sentence.")
        self._test_stop = threading.Event()
        mic = self.mic_combo.currentData() or ""
        model = self.model_combo.currentData() or "small"
        lang = self.lang_combo.currentData() or "en"
        dev_mode = self.device_combo.currentData() or "auto"
        sens = self.sens_spin.value()
        sil = self.silence_spin.value()
        ns = self.noise_box.isChecked()
        vocab = self.vocab_edit.text().strip()
        holder = {}

        def _worker():
            voice.dictate(
                wait_seconds=6,
                stop_event=self._test_stop,
                wake=self.wake_edit.text().strip() or "Sayona",
                meter=lambda lv: setattr(self, "_live_level", max(0.0, float(lv))),
                device_name=mic,
                model_name=model,
                language=lang,
                device_mode=dev_mode,
                silence_seconds=sil,
                sensitivity=sens,
                noise_suppress=ns,
                custom_vocab=vocab,
                on_result=lambda r: holder.setdefault("res", r),
            )
            return holder.get("res")

        self._test_job = self.app.voice_pool.submit(_worker)

    def run_calibration(self):
        if self._cal_job is not None:
            return
        self.app.cancel_capture()
        self.calibrate_btn.setEnabled(False)
        self.test_result_label.setText("Calibrating… Please stay quiet for 1.5 seconds.")
        mic = self.mic_combo.currentData() or ""
        self._cal_job = self.app.voice_pool.submit(
            voice.calibrate_microphone,
            mic,
            1.4,
            lambda lv: setattr(self, "_live_level", max(0.0, float(lv))),
        )

    def refresh_memories(self):
        self.mem_list.clear()
        for key, value, cat, _ts in self.app.long_term_memory.list_all():
            item = QListWidgetItem(f"{key}  =  {value}  ({cat})")
            item.setData(Qt.ItemDataRole.UserRole, key)
            self.mem_list.addItem(item)

    def add_or_update_memory(self):
        key = self.mem_key_edit.text().strip()
        val = self.mem_val_edit.text().strip()
        ok, msg = self.app.long_term_memory.set_memory(key, val)
        self.test_result_label.setText(msg)
        if ok:
            self.mem_key_edit.clear()
            self.mem_val_edit.clear()
            self.refresh_memories()

    def delete_selected_memory(self):
        item = self.mem_list.currentItem()
        if not item:
            return
        key = item.data(Qt.ItemDataRole.UserRole)
        if self.app.long_term_memory.delete_memory(key):
            self.refresh_memories()
            self.test_result_label.setText(f"Deleted memory '{key}'.")
