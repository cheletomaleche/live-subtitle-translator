"""Floating always-on-top translucent bilingual subtitle overlay using PySide6."""

from __future__ import annotations

import os
import sys
import time
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv, set_key
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QFont, QMouseEvent
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSizeGrip,
    QSpinBox,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from audio_capture import LoopbackDevice, list_loopback_devices
from gemini_translator import LANGUAGE_OPTIONS
from i18n import UI_LANGUAGES, tr
from process_loopback import TargetApp, list_audio_target_apps
from translators import (
    DEFAULT_MODEL_BY_PROVIDER,
    PROVIDER_ENV_MAP,
    PROVIDER_MODELS,
    PROVIDER_NAME_MAP,
    PROVIDER_OPTIONS,
    create_translator,
)


BASE_DIR = (
    Path(sys.executable).resolve().parent
    if getattr(sys, "frozen", False)
    else Path(__file__).resolve().parent
)
ENV_PATH = BASE_DIR / ".env"
TRANSCRIPTS_DIR = BASE_DIR / "transcripts"


class SettingsDialog(QDialog):
    """Settings modal for UI language, AI provider (Gemini/OpenAI/Claude), model, API keys, audio, and glossary."""

    def __init__(
        self,
        parent: QWidget,
        ui_lang: str,
        provider: str,
        model: str,
        api_keys: dict[str, str],
        glossary: str,
        selected_source: tuple[str, int | None, str],
        font_size: int,
    ) -> None:
        super().__init__(parent)
        self._ui_lang = ui_lang
        self._api_keys = dict(api_keys)
        self._current_provider = provider
        self._selected_source = selected_source

        self.setWindowFlags(self.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
        self.setMinimumWidth(520)
        self.setStyleSheet(
            """
            QDialog { background-color: #1e2028; color: #f0f2f5; }
            QLabel { color: #d8dce3; }
            QLineEdit, QPlainTextEdit, QComboBox, QSpinBox {
                background-color: #2b2e3b;
                color: #ffffff;
                border: 1px solid #3f4456;
                border-radius: 6px;
                padding: 6px;
            }
            QPushButton {
                background-color: #3a7afe;
                color: white;
                border: none;
                border-radius: 6px;
                padding: 6px 14px;
            }
            QPushButton:hover { background-color: #4f88ff; }
            """
        )

        layout = QVBoxLayout(self)
        self.form = QFormLayout()

        # UI Language
        self.ui_lang_label = QLabel()
        self.ui_lang_combo = QComboBox()
        for code, label in UI_LANGUAGES:
            self.ui_lang_combo.addItem(label, code)
        ui_idx = max(0, self.ui_lang_combo.findData(ui_lang))
        self.ui_lang_combo.setCurrentIndex(ui_idx)
        self.form.addRow(self.ui_lang_label, self.ui_lang_combo)

        # AI Provider
        self.provider_label = QLabel()
        self.provider_combo = QComboBox()
        for pid, pname, _ in PROVIDER_OPTIONS:
            self.provider_combo.addItem(pname, pid)
        prov_idx = max(0, self.provider_combo.findData(provider))
        self.provider_combo.setCurrentIndex(prov_idx)
        self.form.addRow(self.provider_label, self.provider_combo)

        # Model
        self.model_label = QLabel()
        self.model_combo = QComboBox()
        self.form.addRow(self.model_label, self.model_combo)

        # API Key (per-provider)
        self.api_key_label = QLabel()
        self.api_key_input = QLineEdit()
        self.api_key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.form.addRow(self.api_key_label, self.api_key_input)

        # Provider hint note
        self.provider_note = QLabel()
        self.provider_note.setWordWrap(True)
        self.provider_note.setStyleSheet("color: #93c5fd; font-size: 11px;")
        self.form.addRow("", self.provider_note)

        # Audio source (System Loopback + Process Loopback apps/browsers)
        self.device_label = QLabel()
        source_row = QHBoxLayout()
        source_row.setSpacing(6)
        self.device_combo = QComboBox()
        source_row.addWidget(self.device_combo, 1)
        self.refresh_btn = QPushButton("🔄")
        self.refresh_btn.setFixedWidth(34)
        self.refresh_btn.clicked.connect(self._populate_devices)
        source_row.addWidget(self.refresh_btn)
        self.form.addRow(self.device_label, source_row)

        self.loopback_note = QLabel()
        self.loopback_note.setWordWrap(True)
        self.loopback_note.setStyleSheet("color: #86efac; font-size: 11px;")
        self.form.addRow("", self.loopback_note)

        # Font size
        self.font_label = QLabel()
        self.font_spin = QSpinBox()
        self.font_spin.setRange(12, 36)
        self.font_spin.setValue(font_size)
        self.form.addRow(self.font_label, self.font_spin)

        # Glossary
        self.glossary_label = QLabel()
        self.glossary_input = QPlainTextEdit(glossary)
        self.glossary_input.setMaximumHeight(90)
        self.form.addRow(self.glossary_label, self.glossary_input)

        layout.addLayout(self.form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self._populate_models(provider, model)
        self._populate_devices()
        self._apply_labels()

        self.provider_combo.currentIndexChanged.connect(self._on_provider_changed)
        self.ui_lang_combo.currentIndexChanged.connect(self._on_ui_lang_changed)

    def _populate_models(self, provider: str, selected_model: str | None = None) -> None:
        self.model_combo.clear()
        models = PROVIDER_MODELS.get(provider, PROVIDER_MODELS["gemini"])
        default_m = selected_model or DEFAULT_MODEL_BY_PROVIDER.get(provider, "")
        selected_row = 0
        for idx, (m_id, label) in enumerate(models):
            self.model_combo.addItem(label, m_id)
            if m_id == default_m:
                selected_row = idx
        self.model_combo.setCurrentIndex(selected_row)

        self.api_key_input.setText(self._api_keys.get(provider, ""))
        placeholders = {
            "gemini": "AIza... or AQ....",
            "openai": "sk-...",
            "anthropic": "sk-ant-...",
        }
        self.api_key_input.setPlaceholderText(placeholders.get(provider, ""))

    def _populate_devices(self) -> None:
        current_val = self.device_combo.currentData() if self.device_combo.count() else self._selected_source
        cur_mode, cur_id, _ = current_val if isinstance(current_val, tuple) else ("device", None, "")

        self.device_combo.clear()
        self.device_combo.addItem(tr(self._ui_lang, "device_auto"), ("device", None, ""))

        selected_row = 0
        row_idx = 1

        # 1. Running apps & browsers (Windows Process Loopback)
        apps: list[TargetApp] = list_audio_target_apps()
        app_prefix = tr(self._ui_lang, "app_prefix")
        for app in apps:
            label = f"{app_prefix}{app.display_label}"
            self.device_combo.addItem(label, ("process", app.pid, app.exe_name))
            if cur_mode == "process" and cur_id == app.pid:
                selected_row = row_idx
            row_idx += 1

        # 2. System output devices (WASAPI Endpoint Loopback)
        devices: list[LoopbackDevice] = list_loopback_devices()
        for dev in devices:
            label = f"🔊 {dev.name}" + (tr(self._ui_lang, "device_default_tag") if dev.is_default else "")
            self.device_combo.addItem(label, ("device", dev.index, dev.name))
            if cur_mode == "device" and cur_id is not None and dev.index == cur_id:
                selected_row = row_idx
            row_idx += 1

        self.device_combo.setCurrentIndex(selected_row)

    def _apply_labels(self) -> None:
        lang = self._ui_lang
        provider = self.provider_combo.currentData() or "gemini"
        provider_name = PROVIDER_NAME_MAP.get(provider, provider)

        self.setWindowTitle(tr(lang, "settings_title"))
        self.ui_lang_label.setText(tr(lang, "label_ui_lang"))
        self.provider_label.setText(tr(lang, "label_provider"))
        self.model_label.setText(tr(lang, "label_model"))
        self.api_key_label.setText(tr(lang, "label_api_key", provider=provider_name))
        self.device_label.setText(tr(lang, "label_audio_source"))
        self.refresh_btn.setToolTip(tr(lang, "refresh_sources_tooltip"))
        self.loopback_note.setText(tr(lang, "process_loopback_note"))
        self.font_label.setText(tr(lang, "label_font_size"))
        self.glossary_label.setText(tr(lang, "label_glossary"))
        self.glossary_input.setPlaceholderText(tr(lang, "glossary_placeholder"))

        note_key = {
            "gemini": "gemini_asr_note",
            "openai": "openai_asr_note",
            "anthropic": "claude_asr_note",
        }.get(provider, "gemini_asr_note")
        self.provider_note.setText(tr(lang, note_key))

    def _on_provider_changed(self) -> None:
        # Save currently typed key before switching provider view
        self._api_keys[self._current_provider] = self.api_key_input.text().strip()
        new_provider = self.provider_combo.currentData() or "gemini"
        self._current_provider = new_provider
        self._populate_models(new_provider)
        self._apply_labels()

    def _on_ui_lang_changed(self) -> None:
        self._ui_lang = self.ui_lang_combo.currentData() or "en"
        self._populate_devices()
        self._apply_labels()

    def _on_accept(self) -> None:
        self._api_keys[self._current_provider] = self.api_key_input.text().strip()
        self.accept()

    def get_api_keys(self) -> dict[str, str]:
        return dict(self._api_keys)


class SubtitleOverlayWindow(QWidget):
    """Frameless, draggable, always-on-top live subtitle window with transcript export & i18n."""

    sig_original = Signal(str)
    sig_translated = Signal(str)
    sig_turn_complete = Signal()
    sig_status = Signal(str)
    sig_error = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        load_dotenv(ENV_PATH)

        self.ui_lang: str = os.getenv("UI_LANGUAGE", "zh-TW").strip()
        if self.ui_lang not in {"en", "zh-TW"}:
            self.ui_lang = "en"

        self.provider: str = os.getenv("AI_PROVIDER", "gemini").strip().lower()
        if self.provider not in PROVIDER_ENV_MAP:
            self.provider = "gemini"

        self.api_keys: dict[str, str] = {
            pid: os.getenv(env_var, "").strip() for pid, _, env_var in PROVIDER_OPTIONS
        }
        self.model: str = DEFAULT_MODEL_BY_PROVIDER[self.provider]
        self.glossary: str = ""
        self.device_index: int | None = None
        self.target_pid: int | None = None
        self.target_app_name: str = ""
        self.font_size: int = 18

        self._translator = None
        self._is_running = False
        self._drag_pos = None

        self._current_orig_buf = ""
        self._current_trans_buf = ""
        self._segment_start_time: float | None = None
        self._history_html: list[str] = []
        self._transcript_entries: list[dict] = []
        self._session_start_time: datetime | None = None
        self._autosave_path: Path | None = None

        self._segment_timer = QTimer(self)
        self._segment_timer.setInterval(500)
        self._segment_timer.timeout.connect(self._check_segment_timeout)
        self._segment_timer.start()

        self._init_ui()
        self._connect_signals()
        self._apply_ui_language()

    @property
    def api_key(self) -> str:
        return self.api_keys.get(self.provider, "")

    def _init_ui(self) -> None:
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Window
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.resize(820, 240)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        self.container = QWidget()
        self.container.setObjectName("container")
        self.container.setStyleSheet(
            """
            #container {
                background-color: rgba(18, 20, 26, 224);
                border: 1px solid rgba(255, 255, 255, 38);
                border-radius: 14px;
            }
            QPushButton {
                background-color: rgba(255, 255, 255, 22);
                color: #f0f2f5;
                border: 1px solid rgba(255, 255, 255, 28);
                border-radius: 6px;
                padding: 4px 10px;
                font-size: 12px;
            }
            QPushButton:hover {
                background-color: rgba(255, 255, 255, 42);
            }
            QComboBox {
                background-color: rgba(255, 255, 255, 22);
                color: #f0f2f5;
                border: 1px solid rgba(255, 255, 255, 28);
                border-radius: 6px;
                padding: 4px 8px;
                font-size: 12px;
            }
            QComboBox QAbstractItemView {
                background-color: #1e2028;
                color: #f0f2f5;
                selection-background-color: #3a7afe;
            }
            """
        )
        outer.addWidget(self.container)

        main_layout = QVBoxLayout(self.container)
        main_layout.setContentsMargins(14, 10, 14, 8)
        main_layout.setSpacing(6)

        # Top control bar
        top_bar = QHBoxLayout()
        top_bar.setSpacing(6)

        self.title_label = QLabel()
        self.title_label.setStyleSheet("color: #9aa4b8; font-size: 12px; font-weight: 600;")
        top_bar.addWidget(self.title_label)

        self.lang_combo = QComboBox()
        for label, prompt_name, lang_code in LANGUAGE_OPTIONS:
            self.lang_combo.addItem(label, (prompt_name, lang_code))
        top_bar.addWidget(self.lang_combo)

        self.toggle_btn = QPushButton()
        self.toggle_btn.setStyleSheet(
            "background-color: #1f8b4c; color: white; border: none; font-weight: 600;"
        )
        top_bar.addWidget(self.toggle_btn)

        top_bar.addStretch()

        self.export_btn = QPushButton()
        top_bar.addWidget(self.export_btn)

        self.clear_btn = QPushButton()
        top_bar.addWidget(self.clear_btn)

        self.settings_btn = QPushButton()
        top_bar.addWidget(self.settings_btn)

        self.min_btn = QPushButton("—")
        self.min_btn.setFixedWidth(28)
        top_bar.addWidget(self.min_btn)

        self.max_btn = QPushButton("□")
        self.max_btn.setFixedWidth(28)
        top_bar.addWidget(self.max_btn)

        self.close_btn = QPushButton("✕")
        self.close_btn.setFixedWidth(28)
        top_bar.addWidget(self.close_btn)

        main_layout.addLayout(top_bar)

        # Subtitle display area
        self.subtitle_view = QTextEdit()
        self.subtitle_view.setReadOnly(True)
        self.subtitle_view.setFrameShape(QTextEdit.Shape.NoFrame)
        self.subtitle_view.setStyleSheet(
            """
            QTextEdit {
                background-color: transparent;
                color: #ffffff;
                selection-background-color: #3a7afe;
            }
            """
        )
        self.subtitle_view.setFont(QFont("Microsoft JhengHei UI", self.font_size))
        main_layout.addWidget(self.subtitle_view)

        # Bottom status + resize grip
        bottom_bar = QHBoxLayout()
        self.status_label = QLabel()
        self.status_label.setStyleSheet("color: #8e96a8; font-size: 11px;")
        bottom_bar.addWidget(self.status_label)
        bottom_bar.addStretch()
        grip = QSizeGrip(self.container)
        grip.setFixedSize(14, 14)
        bottom_bar.addWidget(grip)
        main_layout.addLayout(bottom_bar)

    def _apply_ui_language(self) -> None:
        lang = self.ui_lang
        provider_name = PROVIDER_NAME_MAP.get(self.provider, self.provider)

        self.setWindowTitle(tr(lang, "window_title"))
        self.title_label.setText(tr(lang, "header_title"))
        self.toggle_btn.setText(tr(lang, "stop_btn" if self._is_running else "start_btn"))
        self.export_btn.setText(tr(lang, "export_btn"))
        self.export_btn.setToolTip(tr(lang, "export_tooltip"))
        self.clear_btn.setText(tr(lang, "clear_btn"))
        self.settings_btn.setText(tr(lang, "settings_btn"))
        self.min_btn.setToolTip(tr(lang, "min_tooltip"))
        self.max_btn.setToolTip(tr(lang, "max_tooltip"))
        self.close_btn.setToolTip(tr(lang, "close_tooltip"))

        if not self._transcript_entries and not self._current_orig_buf and not self._current_trans_buf:
            self.subtitle_view.setHtml(
                f"<div style='color:#8e96a8; font-size:14px;'>{tr(lang, 'welcome_hint')}</div>"
            )
        else:
            self._rebuild_history_html()
            self._render_subtitles()

        if not self._is_running:
            if self.api_key:
                self.status_label.setText(
                    tr(lang, "status_ready", provider=provider_name, model=self.model)
                )
            else:
                self.status_label.setText(tr(lang, "status_need_key", provider=provider_name))

    def _rebuild_history_html(self) -> None:
        self._history_html = [
            self._format_block(e["original"], e["translated"]) for e in self._transcript_entries
        ]

    def _connect_signals(self) -> None:
        self.toggle_btn.clicked.connect(self._toggle_translation)
        self.export_btn.clicked.connect(self._export_transcript)
        self.clear_btn.clicked.connect(self._clear_subtitles)
        self.settings_btn.clicked.connect(self._open_settings)
        self.min_btn.clicked.connect(self.showMinimized)
        self.max_btn.clicked.connect(self._toggle_maximize)
        self.close_btn.clicked.connect(self.close)
        self.lang_combo.currentIndexChanged.connect(self._on_language_changed)

        self.sig_original.connect(self._handle_original)
        self.sig_translated.connect(self._handle_translated)
        self.sig_turn_complete.connect(self._handle_turn_complete)
        self.sig_status.connect(self._handle_status)
        self.sig_error.connect(self._handle_error)

    def _toggle_maximize(self) -> None:
        if self.isMaximized():
            self.showNormal()
            self.max_btn.setText("□")
        else:
            self.showMaximized()
            self.max_btn.setText("❐")

    def _toggle_translation(self) -> None:
        if self._is_running:
            self._stop_translation()
        else:
            self._start_translation()

    def _init_autosave_file(self, target_lang_label: str) -> None:
        TRANSCRIPTS_DIR.mkdir(parents=True, exist_ok=True)
        now = datetime.now()
        self._session_start_time = now
        self._autosave_path = TRANSCRIPTS_DIR / f"transcript_{now.strftime('%Y%m%d_%H%M%S')}.md"
        lang = self.ui_lang
        header = (
            f"{tr(lang, 'md_title')}\n\n"
            f"- {tr(lang, 'md_start_time')}: {now.strftime('%Y-%m-%d %H:%M:%S')}\n"
            f"- {tr(lang, 'md_target_lang')}: {target_lang_label}\n"
            f"- Provider: {PROVIDER_NAME_MAP.get(self.provider, self.provider)} ({self.model})\n\n---\n\n"
        )
        self._autosave_path.write_text(header, encoding="utf-8")

    def _append_autosave(self, entry: dict) -> None:
        if not self._autosave_path:
            return
        lang = self.ui_lang
        lines = [f"### [{entry['time_str']}]\n"]
        if entry["original"]:
            lines.append(f"- **{tr(lang, 'md_orig')}**: {entry['original']}\n")
        if entry["translated"]:
            lines.append(f"- **{tr(lang, 'md_trans')}**: {entry['translated']}\n")
        lines.append("\n")
        with self._autosave_path.open("a", encoding="utf-8") as f:
            f.write("".join(lines))

    def _start_translation(self) -> None:
        if not self.api_key:
            self._open_settings()
            if not self.api_key:
                return

        if self._autosave_path is None:
            self._init_autosave_file(self.lang_combo.currentText())

        target_lang, target_lang_code = self.lang_combo.currentData()
        self._translator = create_translator(
            provider=self.provider,
            api_key=self.api_key,
            model=self.model,
            target_language=target_lang,
            target_language_code=target_lang_code,
            glossary=self.glossary,
            device_index=self.device_index,
            target_pid=self.target_pid,
            target_app_name=self.target_app_name,
            openai_api_key_fallback=self.api_keys.get("openai", ""),
            on_original=self.sig_original.emit,
            on_translated=self.sig_translated.emit,
            on_turn_complete=self.sig_turn_complete.emit,
            on_status=self.sig_status.emit,
            on_error=self.sig_error.emit,
        )
        self._translator.start()
        self._is_running = True
        self.toggle_btn.setText(tr(self.ui_lang, "stop_btn"))
        self.toggle_btn.setStyleSheet(
            "background-color: #c93b3b; color: white; border: none; font-weight: 600;"
        )

    def _stop_translation(self) -> None:
        self._flush_current_turn()
        if self._translator:
            self._translator.stop()
            self._translator = None
        self._is_running = False
        self.toggle_btn.setText(tr(self.ui_lang, "start_btn"))
        self.toggle_btn.setStyleSheet(
            "background-color: #1f8b4c; color: white; border: none; font-weight: 600;"
        )
        self.status_label.setText(tr(self.ui_lang, "status_stopped"))

    def _on_language_changed(self) -> None:
        if self._is_running:
            self._stop_translation()
            self._start_translation()

    def _clear_subtitles(self) -> None:
        self._history_html.clear()
        self._transcript_entries.clear()
        self._current_orig_buf = ""
        self._current_trans_buf = ""
        self._segment_start_time = None
        self._autosave_path = None
        self._session_start_time = None
        self.subtitle_view.clear()

    def _collect_entries_for_export(self) -> list[dict]:
        entries = list(self._transcript_entries)
        if self._current_orig_buf.strip() or self._current_trans_buf.strip():
            now = datetime.now()
            offset = (
                (now - self._session_start_time).total_seconds()
                if self._session_start_time
                else 0.0
            )
            entries.append(
                {
                    "time_str": now.strftime("%H:%M:%S"),
                    "offset_sec": max(0.0, offset),
                    "original": self._current_orig_buf.strip(),
                    "translated": self._current_trans_buf.strip(),
                }
            )
        return entries

    @staticmethod
    def _fmt_srt_time(seconds: float) -> str:
        ms = int(round(seconds * 1000))
        hrs, rem = divmod(ms, 3_600_000)
        mins, rem = divmod(rem, 60_000)
        secs, ms = divmod(rem, 1000)
        return f"{hrs:02d}:{mins:02d}:{secs:02d},{ms:03d}"

    def _format_export_content(self, entries: list[dict], ext: str) -> str:
        lang = self.ui_lang
        if ext == ".srt":
            blocks = []
            for idx, entry in enumerate(entries, start=1):
                start_sec = entry["offset_sec"]
                end_sec = (
                    entries[idx]["offset_sec"]
                    if idx < len(entries) and entries[idx]["offset_sec"] > start_sec
                    else start_sec + 3.0
                )
                lines = [
                    str(idx),
                    f"{self._fmt_srt_time(start_sec)} --> {self._fmt_srt_time(end_sec)}",
                ]
                if entry["original"]:
                    lines.append(entry["original"])
                if entry["translated"]:
                    lines.append(entry["translated"])
                blocks.append("\n".join(lines))
            return "\n\n".join(blocks) + "\n"

        if ext == ".txt":
            blocks = []
            for entry in entries:
                lines = [f"[{entry['time_str']}]"]
                if entry["original"]:
                    lines.append(f"{tr(lang, 'md_orig')}: {entry['original']}")
                if entry["translated"]:
                    lines.append(f"{tr(lang, 'md_trans')}: {entry['translated']}")
                blocks.append("\n".join(lines))
            return "\n\n".join(blocks) + "\n"

        start_str = (
            self._session_start_time.strftime("%Y-%m-%d %H:%M:%S")
            if self._session_start_time
            else datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        )
        header = (
            f"{tr(lang, 'md_title')}\n\n"
            f"- {tr(lang, 'md_time')}: {start_str}\n"
            f"- {tr(lang, 'md_target_lang')}: {self.lang_combo.currentText()}\n"
            f"- Provider: {PROVIDER_NAME_MAP.get(self.provider, self.provider)} ({self.model})\n"
            f"- {tr(lang, 'md_total_lines')}: {len(entries)}\n\n---\n\n"
        )
        blocks = []
        for entry in entries:
            lines = [f"### [{entry['time_str']}]"]
            if entry["original"]:
                lines.append(f"- **{tr(lang, 'md_orig')}**: {entry['original']}")
            if entry["translated"]:
                lines.append(f"- **{tr(lang, 'md_trans')}**: {entry['translated']}")
            blocks.append("\n".join(lines))
        return header + "\n\n".join(blocks) + "\n"

    def _export_transcript(self) -> None:
        lang = self.ui_lang
        entries = self._collect_entries_for_export()
        if not entries:
            msg = QMessageBox(self)
            msg.setWindowFlags(msg.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
            msg.setIcon(QMessageBox.Icon.Information)
            msg.setWindowTitle(tr(lang, "no_transcript_title"))
            msg.setText(tr(lang, "no_transcript_msg"))
            msg.exec()
            return

        TRANSCRIPTS_DIR.mkdir(parents=True, exist_ok=True)
        default_name = TRANSCRIPTS_DIR / f"transcript_{datetime.now().strftime('%Y%m%d_%H%M%S')}.md"
        file_path, selected_filter = QFileDialog.getSaveFileName(
            self,
            tr(lang, "export_dialog_title"),
            str(default_name),
            tr(lang, "export_filters"),
        )
        if not file_path:
            return

        path = Path(file_path)
        ext = path.suffix.lower()
        if ext not in {".md", ".txt", ".srt"}:
            if ".srt" in selected_filter:
                ext = ".srt"
            elif ".txt" in selected_filter:
                ext = ".txt"
            else:
                ext = ".md"
            path = path.with_suffix(ext)

        content = self._format_export_content(entries, ext)
        path.write_text(content, encoding="utf-8")
        self.status_label.setStyleSheet("color: #7ee787; font-size: 11px;")
        self.status_label.setText(tr(lang, "status_exported", filename=path.name))

    def _open_settings(self) -> None:
        current_source = (
            ("process", self.target_pid, self.target_app_name)
            if self.target_pid is not None
            else ("device", self.device_index, "")
        )
        dlg = SettingsDialog(
            self,
            ui_lang=self.ui_lang,
            provider=self.provider,
            model=self.model,
            api_keys=self.api_keys,
            glossary=self.glossary,
            selected_source=current_source,
            font_size=self.font_size,
        )
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.ui_lang = dlg.ui_lang_combo.currentData() or "en"
            self.provider = dlg.provider_combo.currentData() or "gemini"
            self.model = dlg.model_combo.currentData() or DEFAULT_MODEL_BY_PROVIDER[self.provider]
            self.glossary = dlg.glossary_input.toPlainText().strip()
            src_mode, src_id, src_name = dlg.device_combo.currentData() or ("device", None, "")
            if src_mode == "process":
                self.target_pid = src_id
                self.target_app_name = src_name
                self.device_index = None
            else:
                self.target_pid = None
                self.target_app_name = ""
                self.device_index = src_id
            self.font_size = dlg.font_spin.value()
            self.subtitle_view.setFont(QFont("Microsoft JhengHei UI", self.font_size))

            updated_keys = dlg.get_api_keys()
            try:
                if not ENV_PATH.exists():
                    ENV_PATH.touch()
                set_key(str(ENV_PATH), "UI_LANGUAGE", self.ui_lang)
                set_key(str(ENV_PATH), "AI_PROVIDER", self.provider)
                for pid, env_var in PROVIDER_ENV_MAP.items():
                    val = updated_keys.get(pid, "").strip()
                    if val != self.api_keys.get(pid, ""):
                        self.api_keys[pid] = val
                        if val:
                            set_key(str(ENV_PATH), env_var, val)
            except Exception as exc:
                QMessageBox.warning(
                    self,
                    tr(self.ui_lang, "save_error_title"),
                    tr(self.ui_lang, "save_error_msg", err=exc),
                )

            self._apply_ui_language()

            if self._is_running:
                self._stop_translation()
                self._start_translation()

    def _render_subtitles(self) -> None:
        blocks = list(self._history_html[-20:])
        if self._current_orig_buf or self._current_trans_buf:
            blocks.append(self._format_block(self._current_orig_buf, self._current_trans_buf))

        self.subtitle_view.setHtml("".join(blocks))
        sb = self.subtitle_view.verticalScrollBar()
        sb.setValue(sb.maximum())

    def _format_block(self, orig: str, trans: str) -> str:
        orig_sz = max(12, self.font_size - 4)
        trans_sz = self.font_size
        orig_tag = tr(self.ui_lang, "orig_tag")
        trans_tag = tr(self.ui_lang, "trans_tag")
        parts = [
            "<div style='margin-bottom:10px; padding-bottom:6px; border-bottom:1px solid rgba(255,255,255,0.08);'>"
        ]
        if orig.strip():
            parts.append(
                f"<div style='color:#7dd3fc; font-size:{orig_sz}px; line-height:1.35;'>"
                f"<span style='color:#38bdf8; font-weight:700;'>{orig_tag}</span> {self._escape(orig.strip())}</div>"
            )
        if trans.strip():
            parts.append(
                f"<div style='color:#fde047; font-size:{trans_sz}px; font-weight:700; line-height:1.4; margin-top:2px;'>"
                f"<span style='color:#facc15;'>{trans_tag}</span> {self._escape(trans.strip())}</div>"
            )
        parts.append("</div>")
        return "".join(parts)

    @staticmethod
    def _escape(text: str) -> str:
        return (
            text.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace("\n", "<br>")
        )

    SENTENCE_ENDINGS = ("。", "！", "？", ".", "!", "?", "；", ";")
    SEGMENT_SOFT_LIMIT_SEC = 12.0
    SEGMENT_HARD_LIMIT_SEC = 20.0

    def _mark_segment_active(self) -> None:
        if self._segment_start_time is None:
            self._segment_start_time = time.monotonic()

    def _check_segment_timeout(self) -> None:
        if self._segment_start_time is None:
            return
        if not self._current_orig_buf.strip() and not self._current_trans_buf.strip():
            self._segment_start_time = None
            return

        elapsed = time.monotonic() - self._segment_start_time
        if elapsed >= self.SEGMENT_HARD_LIMIT_SEC:
            self._flush_current_turn()
        elif elapsed >= self.SEGMENT_SOFT_LIMIT_SEC:
            trans_tail = self._current_trans_buf.rstrip()
            orig_tail = self._current_orig_buf.rstrip()
            if trans_tail.endswith(self.SENTENCE_ENDINGS) or orig_tail.endswith(self.SENTENCE_ENDINGS):
                self._flush_current_turn()

    def _handle_original(self, text: str) -> None:
        self._mark_segment_active()
        self._current_orig_buf += text
        self._render_subtitles()
        self._check_segment_timeout()

    def _handle_translated(self, text: str) -> None:
        self._mark_segment_active()
        self._current_trans_buf += text
        self._render_subtitles()
        self._check_segment_timeout()

    def _flush_current_turn(self) -> None:
        orig = self._current_orig_buf.strip()
        trans = self._current_trans_buf.strip()
        self._segment_start_time = None
        if orig or trans:
            now = datetime.now()
            offset = (
                (now - self._session_start_time).total_seconds()
                if self._session_start_time
                else 0.0
            )
            entry = {
                "time_str": now.strftime("%H:%M:%S"),
                "offset_sec": max(0.0, offset),
                "original": orig,
                "translated": trans,
            }
            self._transcript_entries.append(entry)
            self._append_autosave(entry)
            self._history_html.append(self._format_block(orig, trans))
            self._current_orig_buf = ""
            self._current_trans_buf = ""
            self._render_subtitles()

    def _handle_turn_complete(self) -> None:
        self._flush_current_turn()

    def _handle_status(self, msg: str) -> None:
        self.status_label.setStyleSheet("color: #8e96a8; font-size: 11px;")
        self.status_label.setText(msg)

    def _handle_error(self, msg: str) -> None:
        self.status_label.setStyleSheet("color: #ff7b7b; font-size: 11px;")
        self.status_label.setText(msg)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and not self.isMaximized():
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if (
            self._drag_pos is not None
            and not self.isMaximized()
            and event.buttons() & Qt.MouseButton.LeftButton
        ):
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._drag_pos = None
        event.accept()

    def closeEvent(self, event) -> None:
        self._stop_translation()
        super().closeEvent(event)
