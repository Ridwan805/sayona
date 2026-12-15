"""Agent Management, Permissions, Connected Accounts, and Resource Settings UI."""
from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox, QHBoxLayout, QLabel, QLineEdit, QListWidget,
    QPushButton, QScrollArea, QFrame, QVBoxLayout, QWidget,
)


class AgentManagementPanel(QWidget):
    """Settings tab inside HUD overlay for managing Sayona's specialized agents."""

    def __init__(self, app, parent=None):
        super().__init__(parent)
        self.app = app
        self._agent_boxes: dict[str, QCheckBox] = {}
        self._build_ui()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(8)

        self.resource_label = QLabel("GPU / Models: Checking…")
        self.resource_label.setStyleSheet("color: #55DFFF; font-size: 11px; font-weight: bold;")
        self.resource_label.setWordWrap(True)
        root.addWidget(self.resource_label)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        inner = QWidget()
        lay = QVBoxLayout(inner)
        lay.setSpacing(8)
        scroll.setWidget(inner)

        lay.addWidget(QLabel("Specialized Agents (Enable / Disable):"))
        for agent in self.app.agent_registry.all_agents():
            cb = QCheckBox(f"{agent.display_name} — {agent.description}")
            cb.setChecked(self.app.agent_registry.is_enabled(agent.name))
            cb.toggled.connect(lambda checked, n=agent.name: self._toggle_agent(n, checked))
            self._agent_boxes[agent.name] = cb
            lay.addWidget(cb)

        lay.addWidget(QLabel("Approved Project & Document Folders (semicolon-separated):"))
        folder_row = QHBoxLayout()
        self.folders_edit = QLineEdit()
        self.folders_edit.setPlaceholderText(r"C:\Users\pc\Downloads; C:\Users\pc\Documents; C:\workspace\Sayona")
        save_folders = QPushButton("Save Folders")
        save_folders.clicked.connect(self.save_folders)
        folder_row.addWidget(self.folders_edit, 1)
        folder_row.addWidget(save_folders)
        lay.addLayout(folder_row)

        lay.addWidget(QLabel("Connected Email & Calendar Account (Google OAuth Access Token, optional):"))
        oauth_row = QHBoxLayout()
        self.oauth_edit = QLineEdit()
        self.oauth_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.oauth_edit.setPlaceholderText("Paste OAuth 2.0 Bearer token (kept local, never pushed)")
        save_oauth = QPushButton("Connect")
        save_oauth.clicked.connect(self.save_oauth)
        clear_oauth = QPushButton("Disconnect")
        clear_oauth.clicked.connect(self.disconnect_oauth)
        oauth_row.addWidget(self.oauth_edit, 1)
        oauth_row.addWidget(save_oauth)
        oauth_row.addWidget(clear_oauth)
        lay.addLayout(oauth_row)

        lay.addWidget(QLabel("Active Background Tasks & Price Alerts:"))
        self.tasks_list = QListWidget()
        self.tasks_list.setMaximumHeight(110)
        lay.addWidget(self.tasks_list)

        btn_row = QHBoxLayout()
        self.cancel_tasks_btn = QPushButton("Cancel Ongoing Tasks")
        self.cancel_tasks_btn.clicked.connect(self.cancel_tasks)
        self.refresh_btn = QPushButton("Refresh Status")
        self.refresh_btn.clicked.connect(self.refresh)
        btn_row.addWidget(self.cancel_tasks_btn)
        btn_row.addWidget(self.refresh_btn)
        btn_row.addStretch(1)
        lay.addLayout(btn_row)

        root.addWidget(scroll, 1)

    def _toggle_agent(self, name: str, enabled: bool):
        self.app.agent_registry.set_enabled(name, enabled)
        self.app.set_preference_raw(f"sayona_agent_{name}", "1" if enabled else "0")

    def save_folders(self):
        raw = self.folders_edit.text().strip()
        self.app.set_preference_raw("sayona_approved_folders", raw)
        folders = [f.strip() for f in raw.split(";") if f.strip()]
        if folders:
            self.app.permission_manager.set_approved_folders(folders)

    def save_oauth(self):
        tok = self.oauth_edit.text().strip()
        self.app.set_preference_raw("sayona_google_oauth_token", tok)
        self.refresh()

    def disconnect_oauth(self):
        self.oauth_edit.clear()
        self.app.set_preference_raw("sayona_google_oauth_token", "")
        self.refresh()

    def cancel_tasks(self):
        n = self.app.task_manager.cancel_all()
        self.refresh()
        self.resource_label.setText(f"Cancelled {n} active task(s).")

    def refresh(self):
        free_gb, tot_gb = self.app.model_manager.vram_status()
        models = self.app.model_manager.installed_models()
        vram_txt = f"RTX VRAM: {free_gb:.1f}/{tot_gb:.1f} GB free" if tot_gb else "GPU VRAM: N/A"
        self.resource_label.setText(
            f"{vram_txt} · Installed Ollama models: {', '.join(models) or 'None detected'}"
        )
        self.folders_edit.setText(
            self.app.preference("sayona_approved_folders", "; ".join(self.app.permission_manager.default_folders()))
        )
        self.oauth_edit.setText(self.app.preference("sayona_google_oauth_token", ""))
        self.tasks_list.clear()
        for t in self.app.task_manager.active_tasks():
            self.tasks_list.addItem(f"[Running] {t.agent}: {t.label}")
        try:
            alerts = self.app.db.execute(
                "SELECT product_query, target_bdt FROM price_alerts WHERE active=1 ORDER BY created_at DESC LIMIT 10"
            ).fetchall()
            for pq, tb in alerts:
                self.tasks_list.addItem(f"[Price Alert] {pq} < ৳{tb:,}")
        except Exception:
            pass
        if self.tasks_list.count() == 0:
            self.tasks_list.addItem("No active background tasks or price alerts.")
