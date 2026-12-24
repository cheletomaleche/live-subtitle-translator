"""Live Meeting Translator UI (T-019 layout revision, v1.5.3).

Three pages in one window, following the approved cb-preview-1..4 design
(lavender theme by default, War Room four themes):

1. Setup (C): five package cards (record / transcript / translation /
   AI-minutes ticks + sent-out tag, selected card highlighted), top-bar
   Settings / Token usage / Theme entries, AI-minutes notice bar, call
   source, target language, platform status, Start. Recording packages
   1/2/3 show the privacy reminder before every start; 4/5 do not.
2. In-call mini window (B): runs only the selected package (1 = recording
   status only, 2/4 = transcript only, 3/5 = transcript + live translation
   with translation large / original small). Red dot + timer + package
   badge + always-on-top toggle + Stop. Packages 2/3/4/5 keep a live
   usage bar ("Token in X · out Y · N calls", updated every call, no
   money); package 1 shows none. Packages 4/5 say "Capturing (no audio
   file)", never "Recording". Changing package requires stopping and
   re-selecting on the setup page.
3. Results: transcript + translation on the left (translation large,
   original small, timestamps), AI meeting minutes on the right (AI vs
   non-AI fallback clearly labelled), export transcript / minutes / audio,
   Clear, Back to setup. Existing finalize/export logic is reused.

Settings: UI language, translation language pair (source auto-detect ->
target, separate from UI language), provider, model, API key (local .env
only), audio source, subtitle font size, glossary, theme (synced across
setup / mini / results). Provider/model are locked while capturing.

Token dashboard: usage counts only (this session / today / all time /
by feature / by model) from local usage_stats.json. No money, prices,
currency or budget anywhere.
"""

from __future__ import annotations

import os
import re
import shutil
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

from crash_guard import log_crash, sanitize, valid_api_key
from dotenv import load_dotenv, set_key
from PySide6.QtCore import QEvent, QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QFont, QMouseEvent
from PySide6.QtWidgets import (
    QColorDialog,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSizeGrip,
    QSpinBox,
    QStackedWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from audio_capture import LoopbackDevice, list_loopback_devices
from gemini_translator import LANGUAGE_OPTIONS
from i18n import UI_LANGUAGES, tr
from meeting_minutes import generate_meeting_minutes
from platform_audio import (
    create_mic_capturer,
    create_system_capturer,
    current_os,
    list_system_sources,
)
from process_loopback import TargetApp, list_audio_target_apps
from session_packages import (
    PACKAGES,
    DualTrackRecorder,
    build_summary,
    copy_selected_outputs,
    finalize_session,
    get_package,
)
from themes import (
    DEFAULT_THEME,
    FONT_STACK_CSS,
    THEME_ORDER,
    Theme,
    build_dialog_stylesheet,
    build_stylesheet,
    get_theme,
    theme_label,
)
from translators import (
    DEFAULT_MODEL_BY_PROVIDER,
    PROVIDER_ENV_MAP,
    PROVIDER_MODELS,
    PROVIDER_NAME_MAP,
    PROVIDER_OPTIONS,
    create_translator,
)
from usage_stats import UsageStats, estimate_tokens, format_usage_line

APP_VERSION = "1.5.7"

BASE_DIR = (
    Path(sys.executable).resolve().parent
    if getattr(sys, "frozen", False)
    else Path(__file__).resolve().parent
)
ENV_PATH = BASE_DIR / ".env"
TRANSCRIPTS_DIR = BASE_DIR / "transcripts"
SESSIONS_DIR = BASE_DIR / "sessions"
USAGE_STATS_PATH = BASE_DIR / "usage_stats.json"


def _escape(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace("\n", "<br>")
    )


class PackageCard(QFrame):
    """One selectable session-package card on the setup page (preview C)."""

    clicked = Signal(int)

    def __init__(self, package_id: int) -> None:
        super().__init__()
        self.package_id = package_id
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumWidth(168)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(6)

        top = QHBoxLayout()
        self.number_label = QLabel(str(package_id))
        self.number_label.setFixedSize(44, 44)
        self.number_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        top.addWidget(self.number_label)
        top.addStretch()
        self.selected_label = QLabel()
        top.addWidget(self.selected_label)
        layout.addLayout(top)

        self.title_label = QLabel()
        self.title_label.setWordWrap(True)
        self.title_label.setStyleSheet("font-size: 17px; font-weight: 700;")
        layout.addWidget(self.title_label)
        layout.addSpacing(8)

        self.feat_labels: dict[str, QLabel] = {}
        for key in ("record", "transcript", "translation", "minutes"):
            label = QLabel()
            label.setStyleSheet("font-size: 13px;")
            self.feat_labels[key] = label
            layout.addWidget(label)
        layout.addSpacing(8)

        self.tag_label = QLabel()
        layout.addWidget(self.tag_label, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addStretch()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.package_id)
        super().mousePressEvent(event)

    def refresh(self, lang: str, theme: Theme, selected: bool) -> None:
        pkg = PACKAGES[self.package_id]
        border_w = 3 if selected else 1
        bg = theme.surface_alt if selected else theme.surface
        border = theme.accent if selected else theme.border
        self.setStyleSheet(
            f"PackageCard {{ background-color: {bg};"
            f" border: {border_w}px solid {border}; border-radius: 14px; }}"
        )
        circle_bg = theme.accent if selected else theme.border
        self.number_label.setStyleSheet(
            f"background-color: {circle_bg}; color: {theme.on_accent if selected else theme.muted};"
            " border-radius: 22px; font-size: 18px; font-weight: 700;"
        )
        self.selected_label.setText(tr(lang, "selected_badge") if selected else "")
        self.selected_label.setStyleSheet(
            f"background-color: {theme.accent}; color: {theme.on_accent};"
            " border-radius: 10px; padding: 2px 10px; font-weight: 700;"
            if selected else "background: transparent;"
        )
        self.title_label.setText(tr(lang, f"pkg_name_{self.package_id}"))
        self.title_label.setStyleSheet(
            f"color: {theme.text}; font-size: 17px; font-weight: 700;"
        )
        states = {
            "record": pkg.record,
            "transcript": pkg.transcript,
            "translation": pkg.translation,
            "minutes": pkg.transcript,  # AI minutes for 2/3/4/5, never 1
        }
        for key, on in states.items():
            name = tr(lang, f"feat_{key}")
            if key == "record" and on:
                text, color = f"{name} ●", theme.danger
            elif on:
                text, color = f"{name} ✓", theme.accent
            else:
                text, color = f"{name} —", theme.muted
            self.feat_labels[key].setText(text)
            self.feat_labels[key].setStyleSheet(f"color: {color}; font-size: 13px;")
        self.tag_label.setText(
            tr(lang, "tag_transcript_sent" if pkg.transcript else "tag_no_send")
        )
        self.tag_label.setStyleSheet(
            f"background-color: {theme.warn_bg}; color: {theme.warn_text};"
            f" border: 1px solid {theme.warn_border};"
            " border-radius: 10px; padding: 2px 10px; font-size: 11px; font-weight: 700;"
        )


class SettingsDialog(QDialog):
    """Settings: UI language, translation pair, provider/model/key (local
    .env only), audio source, separate original/translated font sizes &
    colors, theme, glossary. Can be adjusted live even during a call."""

    def __init__(
        self,
        parent: QWidget,
        *,
        ui_lang: str,
        provider: str,
        model: str,
        api_keys: dict[str, str],
        glossary: str,
        selected_source: tuple[str, int | None, str],
        trans_font_size: int,
        orig_font_size: int,
        trans_color: str,
        orig_color: str,
        target_lang_code: str,
        theme_id: str,
        capturing: bool,
    ) -> None:
        super().__init__(parent)
        self._ui_lang = ui_lang
        self._api_keys = dict(api_keys)
        self._current_provider = provider
        self._selected_source = selected_source
        self._capturing = capturing
        self._trans_color_override = (trans_color or "").strip()
        self._orig_color_override = (orig_color or "").strip()

        flags = (
            self.windowFlags()
            | Qt.WindowType.WindowMinimizeButtonHint
            | Qt.WindowType.WindowMaximizeButtonHint
            | Qt.WindowType.WindowCloseButtonHint
        )
        if getattr(parent, "_pinned", False):
            flags |= Qt.WindowType.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.setMinimumWidth(600)
        self.setStyleSheet(build_dialog_stylesheet(get_theme(theme_id)))

        layout = QVBoxLayout(self)
        self.form = QFormLayout()

        self.ui_lang_label = QLabel()
        self.ui_lang_combo = QComboBox()
        for code, label in UI_LANGUAGES:
            self.ui_lang_combo.addItem(label, code)
        self.ui_lang_combo.setCurrentIndex(
            max(0, self.ui_lang_combo.findData(ui_lang)))
        self.form.addRow(self.ui_lang_label, self.ui_lang_combo)

        # Translation language pair: source auto-detect -> target,
        # independent of the UI language.
        self.target_lang_label = QLabel()
        target_row = QHBoxLayout()
        self.source_auto_label = QLabel()
        target_row.addWidget(self.source_auto_label)
        self.target_lang_combo = QComboBox()
        for label, _prompt, code in LANGUAGE_OPTIONS:
            self.target_lang_combo.addItem(label, code)
        self.target_lang_combo.setCurrentIndex(
            max(0, self.target_lang_combo.findData(target_lang_code)))
        target_row.addWidget(self.target_lang_combo, 1)
        self.form.addRow(self.target_lang_label, target_row)

        self.provider_label = QLabel()
        self.provider_combo = QComboBox()
        for pid, pname, _ in PROVIDER_OPTIONS:
            self.provider_combo.addItem(pname, pid)
        self.provider_combo.setCurrentIndex(
            max(0, self.provider_combo.findData(provider)))
        self.form.addRow(self.provider_label, self.provider_combo)

        self.model_label = QLabel()
        self.model_combo = QComboBox()
        self.form.addRow(self.model_label, self.model_combo)

        self.api_key_label = QLabel()
        key_row = QHBoxLayout()
        self.api_key_input = QLineEdit()
        self.api_key_input.setEchoMode(QLineEdit.EchoMode.Password)
        key_row.addWidget(self.api_key_input, 1)
        self.api_key_note = QLabel()
        self.api_key_note.setObjectName("muted")
        key_row.addWidget(self.api_key_note)
        self.form.addRow(self.api_key_label, key_row)

        self.provider_note = QLabel()
        self.provider_note.setWordWrap(True)
        self.provider_note.setObjectName("muted")
        self.form.addRow("", self.provider_note)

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
        self.loopback_note.setObjectName("muted")
        self.form.addRow("", self.loopback_note)

        self.trans_style_label = QLabel()
        trans_row = QHBoxLayout()
        trans_row.setSpacing(6)
        self.trans_font_spin = QSpinBox()
        self.trans_font_spin.setRange(8, 36)
        self.trans_font_spin.setSuffix(" pt")
        self.trans_font_spin.setValue(trans_font_size)
        trans_row.addWidget(self.trans_font_spin)
        self.trans_color_btn = QPushButton()
        self.trans_color_btn.clicked.connect(self._pick_trans_color)
        trans_row.addWidget(self.trans_color_btn)
        self.trans_color_reset_btn = QPushButton()
        self.trans_color_reset_btn.clicked.connect(self._reset_trans_color)
        trans_row.addWidget(self.trans_color_reset_btn)
        trans_row.addStretch()
        self.form.addRow(self.trans_style_label, trans_row)

        self.orig_style_label = QLabel()
        orig_row = QHBoxLayout()
        orig_row.setSpacing(6)
        self.orig_font_spin = QSpinBox()
        self.orig_font_spin.setRange(8, 36)
        self.orig_font_spin.setSuffix(" pt")
        self.orig_font_spin.setValue(orig_font_size)
        orig_row.addWidget(self.orig_font_spin)
        self.orig_color_btn = QPushButton()
        self.orig_color_btn.clicked.connect(self._pick_orig_color)
        orig_row.addWidget(self.orig_color_btn)
        self.orig_color_reset_btn = QPushButton()
        self.orig_color_reset_btn.clicked.connect(self._reset_orig_color)
        orig_row.addWidget(self.orig_color_reset_btn)
        orig_row.addStretch()
        self.form.addRow(self.orig_style_label, orig_row)

        self.theme_label = QLabel()
        self.theme_combo = QComboBox()
        for tid in THEME_ORDER:
            self.theme_combo.addItem(theme_label(get_theme(tid), ui_lang), tid)
        self.theme_combo.setCurrentIndex(
            max(0, self.theme_combo.findData(theme_id)))
        self.form.addRow(self.theme_label, self.theme_combo)

        self.locked_note = QLabel()
        self.locked_note.setWordWrap(True)
        self.locked_note.setObjectName("muted")
        self.form.addRow("", self.locked_note)

        self.glossary_label = QLabel()
        self.glossary_input = QPlainTextEdit(glossary)
        self.glossary_input.setMaximumHeight(90)
        self.form.addRow(self.glossary_label, self.glossary_input)

        layout.addLayout(self.form)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self._populate_models(provider, model)
        self._populate_devices()
        self._apply_labels()
        self._refresh_color_buttons()

        self.provider_combo.currentIndexChanged.connect(self._on_provider_changed)
        self.ui_lang_combo.currentIndexChanged.connect(self._on_ui_lang_changed)
        self.theme_combo.currentIndexChanged.connect(self._on_theme_changed)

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
        current_val = (
            self.device_combo.currentData()
            if self.device_combo.count() else self._selected_source
        )
        cur_mode, cur_id, cur_name = (
            current_val if isinstance(current_val, tuple) else ("device", None, "")
        )
        self.device_combo.clear()
        self.device_combo.addItem(tr(self._ui_lang, "device_auto"), ("device", None, ""))
        selected_row = 0
        row_idx = 1
        apps: list[TargetApp] = list_audio_target_apps()
        app_prefix = tr(self._ui_lang, "app_prefix")
        for app in apps:
            self.device_combo.addItem(
                f"{app_prefix}{app.display_label}", ("process", app.pid, app.exe_name))
            if cur_mode == "process" and cur_id == app.pid:
                selected_row = row_idx
            row_idx += 1
        for mode, dev_id, dev_name in list_system_sources():
            self.device_combo.addItem(f"🔊 {dev_name}", (mode, dev_id, dev_name))
            if cur_mode == "device" and cur_name == dev_name:
                selected_row = row_idx
            row_idx += 1
        devices: list[LoopbackDevice] = list_loopback_devices()
        for dev in devices:
            label = f"🔊 {dev.name}" + (
                tr(self._ui_lang, "device_default_tag") if dev.is_default else ""
            ) + tr(self._ui_lang, "system_volume_tag")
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
        self.target_lang_label.setText(tr(lang, "label_target_lang"))
        self.source_auto_label.setText(tr(lang, "source_auto_label"))
        self.provider_label.setText(tr(lang, "label_provider"))
        self.model_label.setText(tr(lang, "label_model"))
        self.api_key_label.setText(tr(lang, "label_api_key", provider=provider_name))
        self.api_key_note.setText(tr(lang, "api_key_local_note"))
        self.device_label.setText(tr(lang, "label_audio_source"))
        self.refresh_btn.setToolTip(tr(lang, "refresh_sources_tooltip"))
        note_key = {
            "linux": "platform_note_linux",
            "macos": "platform_note_macos",
        }.get(current_os(), "process_loopback_note")
        self.loopback_note.setText(tr(lang, note_key))
        self.trans_style_label.setText(tr(lang, "label_trans_style"))
        self.orig_style_label.setText(tr(lang, "label_orig_style"))
        self.trans_color_reset_btn.setText(tr(lang, "color_reset_btn"))
        self.orig_color_reset_btn.setText(tr(lang, "color_reset_btn"))
        self.theme_label.setText(tr(lang, "label_theme"))
        for i in range(self.theme_combo.count()):
            tid = self.theme_combo.itemData(i)
            self.theme_combo.setItemText(i, theme_label(get_theme(tid), lang))
        self.locked_note.setText(tr(lang, "theme_live_note"))
        self.glossary_label.setText(tr(lang, "label_glossary"))
        self.glossary_input.setPlaceholderText(tr(lang, "glossary_placeholder"))
        note_key = {
            "gemini": "gemini_asr_note",
            "openai": "openai_asr_note",
            "anthropic": "claude_asr_note",
        }.get(provider, "gemini_asr_note")
        self.provider_note.setText(tr(lang, note_key))
        self._refresh_color_buttons()

    def _active_theme(self) -> Theme:
        return get_theme(self.theme_combo.currentData() or DEFAULT_THEME)

    def _effective_trans_color(self) -> str:
        return self._trans_color_override or self._active_theme().trans_color

    def _effective_orig_color(self) -> str:
        return self._orig_color_override or self._active_theme().orig_color

    @staticmethod
    def _style_color_btn(btn: QPushButton, color_hex: str, label: str) -> None:
        c = QColor(color_hex)
        lum = (0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()) if c.isValid() else 128
        fg = "#111111" if lum > 150 else "#ffffff"
        btn.setText(f"{label} {color_hex}")
        btn.setStyleSheet(
            f"background-color: {color_hex}; color: {fg};"
            " border: 1.5px solid #444; border-radius: 6px; padding: 5px 10px; font-weight: 700;"
        )

    def _refresh_color_buttons(self) -> None:
        lbl = tr(self._ui_lang, "color_pick_btn")
        self._style_color_btn(self.trans_color_btn, self._effective_trans_color(), lbl)
        self._style_color_btn(self.orig_color_btn, self._effective_orig_color(), lbl)

    def _pick_trans_color(self) -> None:
        chosen = QColorDialog.getColor(
            QColor(self._effective_trans_color()), self,
            tr(self._ui_lang, "color_dialog_trans"),
        )
        if chosen.isValid():
            self._trans_color_override = chosen.name()
            self._refresh_color_buttons()

    def _reset_trans_color(self) -> None:
        self._trans_color_override = ""
        self._refresh_color_buttons()

    def _pick_orig_color(self) -> None:
        chosen = QColorDialog.getColor(
            QColor(self._effective_orig_color()), self,
            tr(self._ui_lang, "color_dialog_orig"),
        )
        if chosen.isValid():
            self._orig_color_override = chosen.name()
            self._refresh_color_buttons()

    def _reset_orig_color(self) -> None:
        self._orig_color_override = ""
        self._refresh_color_buttons()

    def get_trans_color_override(self) -> str:
        return self._trans_color_override

    def get_orig_color_override(self) -> str:
        return self._orig_color_override

    def _on_provider_changed(self) -> None:
        self._api_keys[self._current_provider] = self.api_key_input.text().strip()
        new_provider = self.provider_combo.currentData() or "gemini"
        self._current_provider = new_provider
        self._populate_models(new_provider)
        self._apply_labels()

    def _on_ui_lang_changed(self) -> None:
        self._ui_lang = self.ui_lang_combo.currentData() or "en"
        self._populate_devices()
        self._apply_labels()

    def _on_theme_changed(self) -> None:
        theme_id = self.theme_combo.currentData() or DEFAULT_THEME
        self.setStyleSheet(build_dialog_stylesheet(get_theme(theme_id)))
        self._refresh_color_buttons()

    def _on_accept(self) -> None:
        raw_key = self.api_key_input.text().strip()
        if raw_key and not valid_api_key(raw_key):
            provider_name = PROVIDER_NAME_MAP.get(
                self._current_provider, self._current_provider)
            QMessageBox.warning(
                self,
                tr(self._ui_lang, "warn_invalid_api_title"),
                tr(self._ui_lang, "warn_invalid_api_msg", provider=provider_name),
            )
            return
        self._api_keys[self._current_provider] = raw_key
        self.accept()

    def get_api_keys(self) -> dict[str, str]:
        return dict(self._api_keys)


class TokenDashboardDialog(QDialog):
    """Token usage dashboard (preview 4): counts only, never money."""

    def __init__(self, parent: QWidget, *, lang: str, theme: Theme,
                 aggregate: dict, on_reset=None) -> None:
        super().__init__(parent)
        self._lang = lang
        self._theme = theme
        self._on_reset = on_reset
        flags = (
            self.windowFlags()
            | Qt.WindowType.WindowMinimizeButtonHint
            | Qt.WindowType.WindowMaximizeButtonHint
            | Qt.WindowType.WindowCloseButtonHint
        )
        if getattr(parent, "_pinned", False):
            flags |= Qt.WindowType.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.setMinimumWidth(620)
        self.setStyleSheet(build_dialog_stylesheet(theme))
        self.setWindowTitle(tr(lang, "token_title"))

        layout = QVBoxLayout(self)
        title = QLabel(tr(lang, "token_title"))
        title.setStyleSheet("font-size: 20px; font-weight: 700;")
        layout.addWidget(title)
        subtitle = QLabel(
            f"{tr(lang, 'token_subtitle')} · {tr(lang, 'token_file_note')}")
        subtitle.setObjectName("muted")
        layout.addWidget(subtitle)

        self._body_container = QWidget()
        self._body_layout = QVBoxLayout(self._body_container)
        self._body_layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._body_container)

        no_money = QLabel(tr(lang, "token_no_money"))
        no_money.setWordWrap(True)
        no_money.setObjectName("muted")
        layout.addWidget(no_money)

        footer = QHBoxLayout()
        self.reset_btn = QPushButton(tr(lang, "token_reset_btn"))
        self.reset_btn.setObjectName("danger_outline")
        self.reset_btn.clicked.connect(self._handle_reset)
        if on_reset is None:
            self.reset_btn.setVisible(False)
        footer.addWidget(self.reset_btn)
        footer.addStretch()
        close_btn = QPushButton(tr(lang, "close_plain"))
        close_btn.setObjectName("primary")
        close_btn.clicked.connect(self.accept)
        footer.addWidget(close_btn)
        layout.addLayout(footer)

        self._render_body(aggregate)

    def _clear_layout(self, lay) -> None:
        while lay.count():
            item = lay.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
            elif item.layout() is not None:
                self._clear_layout(item.layout())

    def _render_body(self, aggregate: dict) -> None:
        lang, theme = self._lang, self._theme
        self._clear_layout(self._body_layout)

        cards = QHBoxLayout()
        for key in ("session", "today", "total"):
            bucket = aggregate.get(key, {})
            card = QFrame()
            card.setObjectName("card")
            card_layout = QVBoxLayout(card)
            label = QLabel(tr(lang, f"token_{key}"))
            label.setObjectName("muted")
            card_layout.addWidget(label)
            value = QLabel(
                f"in {int(bucket.get('input_tokens') or 0):,} · "
                f"out {int(bucket.get('output_tokens') or 0):,}")
            value.setStyleSheet("font-size: 17px; font-weight: 700;")
            card_layout.addWidget(value)
            calls = QLabel(tr(lang, "token_calls",
                              n=f"{int(bucket.get('calls') or 0):,}"))
            card_layout.addWidget(calls)
            cards.addWidget(card, 1)
        self._body_layout.addLayout(cards)

        total_calls = int(aggregate.get("total", {}).get("calls") or 0)
        total_in = int(aggregate.get("total", {}).get("input_tokens") or 0)
        total_out = int(aggregate.get("total", {}).get("output_tokens") or 0)
        has_any = bool(total_calls or total_in or total_out)
        self.reset_btn.setEnabled(has_any)

        if not has_any:
            empty = QLabel(tr(lang, "token_empty"))
            empty.setObjectName("muted")
            self._body_layout.addWidget(empty)

        feature_names = {
            "transcript": tr(lang, "feat_transcript"),
            "translation": tr(lang, "feat_translation"),
            "minutes": tr(lang, "minutes_title"),
        }
        self._add_section(self._body_layout, lang, theme, "token_by_feature",
                          aggregate.get("by_feature", {}), feature_names)
        self._add_section(self._body_layout, lang, theme, "token_by_model",
                          aggregate.get("by_model", {}), {})

        if aggregate.get("has_estimated"):
            note = QLabel(tr(lang, "token_estimated_note"))
            note.setWordWrap(True)
            note.setObjectName("muted")
            self._body_layout.addWidget(note)

    def _handle_reset(self) -> None:
        if self._on_reset is None:
            return
        box = QMessageBox(self)
        box.setStyleSheet(build_dialog_stylesheet(self._theme))
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(tr(self._lang, "token_reset_confirm_title"))
        box.setText(tr(self._lang, "token_reset_confirm_msg"))
        box.setStandardButtons(
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel
        )
        if box.exec() != QMessageBox.StandardButton.Yes:
            return
        fresh_agg = self._on_reset()
        self._render_body(fresh_agg)
        self.adjustSize()

    @staticmethod
    def _add_section(layout, lang, theme, title_key, buckets, names) -> None:
        if not buckets:
            return
        heading = QLabel(tr(lang, title_key))
        heading.setObjectName("accent")
        layout.addWidget(heading)
        max_calls = max(
            (int(b.get("calls") or 0) for b in buckets.values()), default=0) or 1
        for name, bucket in sorted(
                buckets.items(), key=lambda kv: -int(kv[1].get("calls") or 0)):
            row = QHBoxLayout()
            row.addWidget(QLabel(names.get(name, name)))
            row.addStretch()
            row.addWidget(QLabel(
                f"in {int(bucket.get('input_tokens') or 0):,} / "
                f"out {int(bucket.get('output_tokens') or 0):,} · "
                + tr(lang, "token_calls",
                     n=f"{int(bucket.get('calls') or 0):,}")))
            layout.addLayout(row)
            bar = QProgressBar()
            bar.setRange(0, max_calls)
            bar.setValue(int(bucket.get("calls") or 0))
            bar.setTextVisible(False)
            layout.addWidget(bar)


class SubtitleOverlayWindow(QWidget):
    """Setup cards -> in-call mini window -> results, one themed window."""

    sig_original = Signal(str)
    sig_translated = Signal(str)
    sig_turn_complete = Signal()
    sig_status = Signal(str)
    sig_error = Signal(str)
    sig_silence_warning = Signal()
    sig_level = Signal(float, int, str)
    sig_usage = Signal(int, int, int)
    sig_session_finalized = Signal(object)

    PAGE_SETUP, PAGE_MINI, PAGE_RESULTS = 0, 1, 2
    _RESIZE_MARGIN = 6
    _SENTENCE_ENDINGS = ("。", "！", "？", ".", "!", "?", "…")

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
            pid: os.getenv(env_var, "").strip()
            for pid, _, env_var in PROVIDER_OPTIONS
        }
        saved_model = os.getenv("AI_MODEL", "").strip()
        valid_models = {m_id for m_id, _ in PROVIDER_MODELS.get(self.provider, [])}
        self.model: str = (
            saved_model if saved_model in valid_models
            else DEFAULT_MODEL_BY_PROVIDER[self.provider]
        )
        self.theme_id: str = get_theme(os.getenv("UI_THEME", DEFAULT_THEME)).id
        self.target_lang_code: str = os.getenv(
            "TARGET_LANGUAGE_CODE", "zh-TW").strip() or "zh-TW"
        self.glossary: str = ""
        self.device_index: int | None = None
        self.device_name: str = ""
        self.target_pid: int | None = None
        self.target_app_name: str = ""

        def _env_int(name: str, default: int) -> int:
            try:
                return max(8, min(36, int(os.getenv(name, str(default)).strip())))
            except Exception:
                return default

        self.trans_font_size: int = _env_int("TRANS_FONT_SIZE", 12)
        self.orig_font_size: int = _env_int("ORIG_FONT_SIZE", 12)
        self.font_size: int = self.trans_font_size
        self.trans_color_override: str = os.getenv("TRANS_COLOR", "").strip()
        self.orig_color_override: str = os.getenv("ORIG_COLOR", "").strip()

        self.selected_package_id: int = 5  # previous default behaviour
        # Unlocked by default so Alt+Tab switches windows cleanly across all 3 pages.
        self._pinned = False

        self.usage = UsageStats(USAGE_STATS_PATH)
        self._session_id = ""
        self._last_session_id = ""
        self._turn_had_real_usage = False

        self._translator = None
        self._record_capturer = None
        self._recorder: DualTrackRecorder | None = None
        self._mic = None
        self._session_dir: Path | None = None
        self._active_package = None
        self._last_package = None
        self._last_outputs = None
        self._is_running = False
        self._paused = False
        self._warning_open = False
        self._last_warning_key: tuple[str, float] = ("", 0.0)
        self._started_monotonic: float | None = None
        self._elapsed_accum: float = 0.0
        self._drag_pos: QPoint | None = None
        self._resize_edges: str = ""
        self._resize_origin_pos: QPoint | None = None
        self._resize_origin_geom: QRect | None = None

        self._current_orig_buf = ""
        self._current_trans_buf = ""
        self._turn_started_at: float | None = None
        self._last_text_at: float | None = None
        self._transcript_entries: list[dict] = []
        self._session_start_time: datetime | None = None
        self._autosave_path: Path | None = None

        self._timer = QTimer(self)
        self._timer.setInterval(500)
        self._timer.timeout.connect(self._tick_timer)

        self._init_ui()
        self._connect_signals()
        self._apply_theme()
        self._apply_ui_language()
        self._show_page(self.PAGE_SETUP)

    @property
    def api_key(self) -> str:
        return self.api_keys.get(self.provider, "")

    @property
    def theme(self) -> Theme:
        return get_theme(self.theme_id)

    @property
    def effective_trans_color(self) -> str:
        return self.trans_color_override or self.theme.trans_color

    @property
    def effective_orig_color(self) -> str:
        return self.orig_color_override or self.theme.orig_color

    # ------------------------------------------------------------------ UI
    def _init_ui(self) -> None:
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Window
            | Qt.WindowType.WindowMinimizeButtonHint
            | Qt.WindowType.WindowMaximizeButtonHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMouseTracking(True)
        self.setMinimumSize(520, 260)
        self.resize(1180, 640)
        self._window_ctrl_btns: list[tuple[QPushButton, str]] = []
        self._max_btns: list[QPushButton] = []

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.container = QWidget()
        self.container.setObjectName("container")
        self.container.setMouseTracking(True)
        outer.addWidget(self.container)
        container_layout = QVBoxLayout(self.container)
        container_layout.setContentsMargins(0, 0, 0, 0)

        self.pages = QStackedWidget()
        self.pages.setMouseTracking(True)
        container_layout.addWidget(self.pages)
        self.pages.addWidget(self._build_setup_page())
        self.pages.addWidget(self._build_mini_page())
        self.pages.addWidget(self._build_results_page())

        # Ensure buttons/controls always show a crisp arrow cursor rather than
        # inheriting a frameless edge-resize cursor when near the window border.
        for widget in (*self.findChildren(QPushButton), *self.findChildren(QComboBox)):
            widget.setCursor(Qt.CursorShape.ArrowCursor)
        self.container.installEventFilter(self)

    def _window_buttons(self, layout: QHBoxLayout, *, close_to_setup: bool = False) -> None:
        close_slot = self._close_subpage_to_setup if close_to_setup else self.close
        close_tip = "close_to_setup_tooltip" if close_to_setup else "close_tooltip"
        for text, slot, tip_key, is_max, obj_name in (
            ("—", self.showMinimized, "min_tooltip", False, "winctrl"),
            ("□", self._toggle_maximize, "max_tooltip", True, "winctrl"),
            ("✕", close_slot, close_tip, False, "winctrl_close"),
        ):
            btn = QPushButton(text)
            btn.setObjectName(obj_name)
            btn.setFixedSize(32, 28)
            btn.setToolTip(tr(self.ui_lang, tip_key))
            btn.clicked.connect(slot)
            self._window_ctrl_btns.append((btn, tip_key))
            if is_max:
                self._max_btns.append(btn)
            layout.addWidget(btn)

    def _close_subpage_to_setup(self) -> None:
        """Close the translation or results panel and return to the main setup page."""
        if self.pages.currentIndex() == self.PAGE_MINI and self._is_running:
            self._stop_translation(finalize=False)
        self._show_page(self.PAGE_SETUP)

    def _build_setup_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(22, 18, 22, 16)
        layout.setSpacing(14)

        header = QHBoxLayout()
        titles = QVBoxLayout()
        self.setup_title = QLabel()
        self.setup_title.setStyleSheet("font-size: 28px; font-weight: 800;")
        titles.addWidget(self.setup_title)
        self.setup_subtitle = QLabel()
        self.setup_subtitle.setObjectName("muted")
        self.setup_subtitle.setWordWrap(True)
        titles.addWidget(self.setup_subtitle)
        header.addLayout(titles, 1)
        self.settings_btn = QPushButton()
        header.addWidget(self.settings_btn)
        self.token_btn = QPushButton()
        header.addWidget(self.token_btn)
        self.theme_combo = QComboBox()
        for tid in THEME_ORDER:
            self.theme_combo.addItem(tid, tid)
        self.theme_combo.setCurrentIndex(
            max(0, self.theme_combo.findData(self.theme_id)))
        header.addWidget(self.theme_combo)
        self._window_buttons(header)
        layout.addLayout(header)

        cards = QHBoxLayout()
        cards.setSpacing(12)
        self.package_cards: dict[int, PackageCard] = {}
        for pid in (1, 2, 3, 4, 5):
            card = PackageCard(pid)
            card.clicked.connect(self._select_package)
            self.package_cards[pid] = card
            cards.addWidget(card, 1)
        layout.addLayout(cards, 1)

        warn = QFrame()
        warn.setObjectName("warnbar")
        warn_layout = QVBoxLayout(warn)
        self.minutes_notice = QLabel()
        self.minutes_notice.setObjectName("warn")
        self.minutes_notice.setWordWrap(True)
        warn_layout.addWidget(self.minutes_notice)
        layout.addWidget(warn)

        bottom = QFrame()
        bottom.setObjectName("card")
        bottom_layout = QHBoxLayout(bottom)
        bottom_layout.setContentsMargins(18, 14, 18, 14)
        source_box = QVBoxLayout()
        self.source_label = QLabel()
        self.source_label.setObjectName("muted")
        source_box.addWidget(self.source_label)
        self.source_value = QLabel()
        self.source_value.setStyleSheet("font-size: 15px; font-weight: 700;")
        self.source_value.setWordWrap(True)
        source_box.addWidget(self.source_value)
        self.privacy_note = QLabel()
        self.privacy_note.setObjectName("muted")
        self.privacy_note.setWordWrap(True)
        source_box.addWidget(self.privacy_note)
        bottom_layout.addLayout(source_box, 2)

        target_box = QVBoxLayout()
        self.target_lang_label = QLabel()
        self.target_lang_label.setObjectName("muted")
        target_box.addWidget(self.target_lang_label)
        self.lang_combo = QComboBox()
        for label, prompt_name, lang_code in LANGUAGE_OPTIONS:
            self.lang_combo.addItem(label, (prompt_name, lang_code))
        idx = next(
            (i for i, (_, _, c) in enumerate(LANGUAGE_OPTIONS)
             if c == self.target_lang_code), 0)
        self.lang_combo.setCurrentIndex(idx)
        target_box.addWidget(self.lang_combo)
        target_box.addStretch()
        bottom_layout.addLayout(target_box, 1)

        platform_box = QVBoxLayout()
        self.platform_label = QLabel()
        self.platform_label.setObjectName("muted")
        platform_box.addWidget(self.platform_label)
        self.platform_value = QLabel()
        self.platform_value.setWordWrap(True)
        platform_box.addWidget(self.platform_value)
        platform_box.addStretch()
        bottom_layout.addLayout(platform_box, 1)

        self.start_btn = QPushButton()
        self.start_btn.setObjectName("primary")
        self.start_btn.setMinimumSize(150, 52)
        bottom_layout.addWidget(self.start_btn)
        layout.addWidget(bottom)

        setup_footer = QHBoxLayout()
        self.setup_status = QLabel()
        self.setup_status.setObjectName("muted")
        setup_footer.addWidget(self.setup_status, 1)
        setup_grip = QSizeGrip(self.container)
        setup_grip.setFixedSize(16, 16)
        setup_footer.addWidget(setup_grip)
        layout.addLayout(setup_footer)
        return page

    def _build_mini_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(18, 14, 18, 12)
        layout.setSpacing(10)

        top = QHBoxLayout()
        top.setSpacing(6)
        self.mini_dot = QLabel("●")
        top.addWidget(self.mini_dot)
        self.mini_state = QLabel()
        top.addWidget(self.mini_state)
        self.mini_elapsed = QLabel("00:00")
        top.addWidget(self.mini_elapsed)
        self.mini_badge = QLabel()
        top.addWidget(self.mini_badge)
        top.addStretch()
        self.mini_settings_btn = QPushButton()
        top.addWidget(self.mini_settings_btn)
        self.mini_token_btn = QPushButton()
        top.addWidget(self.mini_token_btn)
        self.pin_btn = QPushButton()
        top.addWidget(self.pin_btn)
        self.pause_btn = QPushButton()
        self.pause_btn.setObjectName("pause")
        top.addWidget(self.pause_btn)
        self.stop_btn = QPushButton()
        self.stop_btn.setObjectName("stop")
        top.addWidget(self.stop_btn)
        self._window_buttons(top, close_to_setup=True)
        layout.addLayout(top)

        self.usage_bar = QFrame()
        self.usage_bar.setObjectName("card")
        usage_layout = QHBoxLayout(self.usage_bar)
        usage_layout.setContentsMargins(14, 6, 14, 6)
        self.usage_label = QLabel()
        self.usage_label.setObjectName("accent")
        usage_layout.addWidget(self.usage_label)
        self.usage_line = QLabel()
        self.usage_line.setStyleSheet("font-weight: 700;")
        usage_layout.addWidget(self.usage_line)
        usage_layout.addStretch()
        self.usage_hint = QLabel()
        self.usage_hint.setObjectName("muted")
        usage_layout.addWidget(self.usage_hint)
        layout.addWidget(self.usage_bar)

        self.subtitle_view = QTextEdit()
        self.subtitle_view.setReadOnly(True)
        self.subtitle_view.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
        self.subtitle_view.setFrameShape(QTextEdit.Shape.NoFrame)
        layout.addWidget(self.subtitle_view, 1)

        self.record_only_box = QWidget()
        record_layout = QVBoxLayout(self.record_only_box)
        self.record_only_body = QLabel()
        self.record_only_body.setWordWrap(True)
        self.record_only_body.setStyleSheet("font-size: 20px; font-weight: 700;")
        record_layout.addWidget(self.record_only_body)
        self.record_only_hint = QLabel()
        self.record_only_hint.setObjectName("muted")
        record_layout.addWidget(self.record_only_hint)
        record_layout.addStretch()
        layout.addWidget(self.record_only_box, 1)

        bottom = QHBoxLayout()
        self.status_label = QLabel()
        self.status_label.setObjectName("muted")
        bottom.addWidget(self.status_label)
        # Capture diagnostics: actual PID + live RMS meter (v1.5.4).
        self.level_label = QLabel()
        self.level_label.setObjectName("muted")
        bottom.addWidget(self.level_label)
        bottom.addStretch()
        self.change_pkg_hint = QLabel()
        self.change_pkg_hint.setObjectName("muted")
        bottom.addWidget(self.change_pkg_hint)
        grip = QSizeGrip(self.container)
        grip.setFixedSize(14, 14)
        bottom.addWidget(grip)
        layout.addLayout(bottom)
        return page

    def _build_results_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(22, 18, 22, 16)
        layout.setSpacing(14)

        header = QHBoxLayout()
        header.setSpacing(8)
        self.results_home_btn = QPushButton("←")
        self.results_home_btn.setFixedSize(34, 30)
        header.addWidget(self.results_home_btn)
        self.results_title = QLabel()
        self.results_title.setStyleSheet("font-size: 24px; font-weight: 800;")
        header.addWidget(self.results_title, 1)
        self.results_settings_btn = QPushButton()
        header.addWidget(self.results_settings_btn)
        self.results_token_btn = QPushButton()
        header.addWidget(self.results_token_btn)
        self._window_buttons(header, close_to_setup=True)
        layout.addLayout(header)

        columns = QHBoxLayout()
        columns.setSpacing(14)

        left = QFrame()
        left.setObjectName("card")
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(18, 14, 18, 14)
        self.results_transcript_title = QLabel()
        self.results_transcript_title.setStyleSheet(
            "font-size: 18px; font-weight: 700;")
        left_layout.addWidget(self.results_transcript_title)
        self.results_hint = QLabel()
        self.results_hint.setObjectName("muted")
        left_layout.addWidget(self.results_hint)
        self.results_view = QTextEdit()
        self.results_view.setReadOnly(True)
        self.results_view.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
        self.results_view.setFrameShape(QTextEdit.Shape.NoFrame)
        left_layout.addWidget(self.results_view, 1)
        columns.addWidget(left, 1)

        right = QFrame()
        right.setObjectName("card")
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(18, 14, 18, 14)
        minutes_header = QHBoxLayout()
        self.minutes_title_label = QLabel()
        self.minutes_title_label.setStyleSheet(
            "font-size: 18px; font-weight: 700;")
        minutes_header.addWidget(self.minutes_title_label)
        minutes_header.addStretch()
        self.minutes_badge = QLabel()
        minutes_header.addWidget(self.minutes_badge)
        right_layout.addLayout(minutes_header)
        self.minutes_view = QTextEdit()
        self.minutes_view.setReadOnly(True)
        self.minutes_view.setFrameShape(QTextEdit.Shape.NoFrame)
        right_layout.addWidget(self.minutes_view, 1)
        columns.addWidget(right, 1)
        layout.addLayout(columns, 1)

        self.results_status = QLabel()
        self.results_status.setObjectName("muted")
        layout.addWidget(self.results_status)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.discard_btn = QPushButton()
        self.discard_btn.setObjectName("danger_outline")
        actions.addWidget(self.discard_btn)
        actions.addStretch()
        self.export_transcript_btn = QPushButton()
        actions.addWidget(self.export_transcript_btn)
        self.export_minutes_btn = QPushButton()
        self.export_minutes_btn.setObjectName("primary")
        actions.addWidget(self.export_minutes_btn)
        self.export_audio_btn = QPushButton()
        actions.addWidget(self.export_audio_btn)
        results_grip = QSizeGrip(self.container)
        results_grip.setFixedSize(16, 16)
        actions.addWidget(results_grip)
        layout.addLayout(actions)
        return page

    def _connect_signals(self) -> None:
        self.start_btn.clicked.connect(self._start_translation)
        self.pause_btn.clicked.connect(self._toggle_pause)
        self.stop_btn.clicked.connect(lambda: self._stop_translation(finalize=True))
        self.pin_btn.clicked.connect(self._toggle_pin)
        self.settings_btn.clicked.connect(self._open_settings)
        self.mini_settings_btn.clicked.connect(self._open_settings)
        self.results_settings_btn.clicked.connect(self._open_settings)
        self.token_btn.clicked.connect(self._open_token_dashboard)
        self.mini_token_btn.clicked.connect(self._open_token_dashboard)
        self.results_token_btn.clicked.connect(self._open_token_dashboard)
        self.theme_combo.currentIndexChanged.connect(self._on_theme_combo_changed)
        self.lang_combo.currentIndexChanged.connect(self._on_target_lang_changed)
        self.discard_btn.clicked.connect(self._discard_and_back)
        self.results_home_btn.clicked.connect(lambda: self._show_page(self.PAGE_SETUP))
        self.export_transcript_btn.clicked.connect(self._export_transcript)
        self.export_minutes_btn.clicked.connect(self._export_minutes)
        self.export_audio_btn.clicked.connect(self._export_audio)

        self.sig_original.connect(self._handle_original)
        self.sig_translated.connect(self._handle_translated)
        self.sig_turn_complete.connect(self._handle_turn_complete)
        self.sig_status.connect(self._handle_status)
        self.sig_error.connect(self._handle_error)
        self.sig_silence_warning.connect(self._handle_silence_warning)
        self.sig_level.connect(self._handle_level)
        self.sig_usage.connect(self._handle_usage)
        self.sig_session_finalized.connect(self._on_session_finalized)

    def _show_page(self, page: int) -> None:
        self.pages.setCurrentIndex(page)
        if not self.isMaximized():
            sizes = {
                self.PAGE_SETUP: (1180, 640),
                self.PAGE_MINI: (920, 420),
                self.PAGE_RESULTS: (1180, 680),
            }
            self.resize(*sizes[page])
        if page == self.PAGE_SETUP:
            self._refresh_setup_status()

    def _toggle_maximize(self) -> None:
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()
        self._sync_maximize_buttons()

    def _sync_maximize_buttons(self) -> None:
        glyph = "❐" if self.isMaximized() else "□"
        for btn in self._max_btns:
            btn.setText(glyph)

    def _toggle_pin(self) -> None:
        was_max = self.isMaximized()
        self._pinned = not self._pinned
        flags = self.windowFlags()
        if self._pinned:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        else:
            flags &= ~Qt.WindowType.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        if was_max:
            self.showMaximized()
        else:
            self.show()
        self._sync_maximize_buttons()
        self.pin_btn.setText(tr(self.ui_lang, "pin_on" if self._pinned else "pin_off"))

    # ------------------------------------------------------- theme / i18n
    def _apply_theme(self) -> None:
        theme = self.theme
        self.container.setStyleSheet(build_stylesheet(theme))
        for pid, card in self.package_cards.items():
            card.refresh(self.ui_lang, theme, pid == self.selected_package_id)
        self.platform_value.setStyleSheet(
            f"color: {theme.warn_text}; font-weight: 700;")
        self._refresh_mini_header()
        self._render_subtitles()
        self._render_results_transcript()

    def _set_theme(self, theme_id: str, persist: bool = True) -> None:
        self.theme_id = get_theme(theme_id).id
        idx = self.theme_combo.findData(self.theme_id)
        if idx >= 0 and self.theme_combo.currentIndex() != idx:
            self.theme_combo.blockSignals(True)
            self.theme_combo.setCurrentIndex(idx)
            self.theme_combo.blockSignals(False)
        self._apply_theme()
        if persist:
            self._save_env({"UI_THEME": self.theme_id})

    def _on_theme_combo_changed(self) -> None:
        self._set_theme(self.theme_combo.currentData() or DEFAULT_THEME)

    def _save_env(self, values: dict[str, str]) -> None:
        try:
            if not ENV_PATH.exists():
                ENV_PATH.touch()
            for key, value in values.items():
                set_key(str(ENV_PATH), key, value)
        except Exception as exc:
            QMessageBox.warning(
                self, tr(self.ui_lang, "save_error_title"),
                tr(self.ui_lang, "save_error_msg", err=exc))

    def _apply_ui_language(self) -> None:
        lang = self.ui_lang
        self.setWindowTitle(tr(lang, "window_title"))
        self.setup_title.setText(tr(lang, "header_title"))
        self.setup_subtitle.setText(tr(lang, "setup_subtitle"))
        self.settings_btn.setText(tr(lang, "settings_btn"))
        self.mini_settings_btn.setText(tr(lang, "settings_btn"))
        self.results_settings_btn.setText(tr(lang, "settings_btn"))
        self.token_btn.setText(tr(lang, "token_btn"))
        self.mini_token_btn.setText(tr(lang, "token_btn"))
        self.results_token_btn.setText(tr(lang, "token_btn"))
        for i in range(self.theme_combo.count()):
            tid = self.theme_combo.itemData(i)
            self.theme_combo.setItemText(
                i, tr(lang, "theme_top_label", theme=tid))
        self.minutes_notice.setText(tr(lang, "minutes_notice"))
        self.source_label.setText(tr(lang, "source_label"))
        self.target_lang_label.setText(tr(lang, "target_lang_label"))
        self.platform_label.setText(tr(lang, "platform_label"))
        self.platform_value.setText(tr(lang, "platform_status"))
        self.privacy_note.setText(tr(lang, "privacy_note_setup"))
        self.start_btn.setText(tr(lang, "start_btn"))
        self.pause_btn.setText(tr(lang, "resume_btn" if self._paused else "pause_btn"))
        self.stop_btn.setText(tr(lang, "stop_plain"))
        self.pin_btn.setText(tr(lang, "pin_on" if self._pinned else "pin_off"))
        self.usage_label.setText(tr(lang, "usage_label"))
        self.usage_hint.setText(tr(lang, "usage_per_call"))
        self.record_only_body.setText(tr(lang, "mini_record_only_body"))
        self.record_only_hint.setText(tr(lang, "mini_record_only_hint"))
        self.change_pkg_hint.setText(tr(lang, "change_pkg_hint"))
        self.results_title.setText(tr(lang, "results_title"))
        self.results_hint.setText(tr(lang, "results_hint"))
        self.results_home_btn.setToolTip(tr(lang, "back_setup_btn"))
        self.discard_btn.setText(tr(lang, "discard_btn"))
        self.export_transcript_btn.setText(tr(lang, "export_transcript_btn"))
        self.export_minutes_btn.setText(tr(lang, "export_minutes_btn"))
        self.export_audio_btn.setText(tr(lang, "export_audio_btn"))
        for btn, tip_key in self._window_ctrl_btns:
            btn.setToolTip(tr(lang, tip_key))
        self._refresh_source_value()
        self._apply_theme()
        self._refresh_setup_status()
        self._refresh_results_header()

    def _refresh_source_value(self) -> None:
        if self.target_app_name:
            text = tr(self.ui_lang, "source_app", app=self.target_app_name)
        elif self.device_name:
            text = self.device_name
        else:
            text = tr(self.ui_lang, "source_system")
        self.source_value.setText(text)

    def _refresh_setup_status(self) -> None:
        if self._is_running:
            return
        provider_name = PROVIDER_NAME_MAP.get(self.provider, self.provider)
        pkg = get_package(self.selected_package_id)
        if pkg.transcript and not self.api_key:
            self.setup_status.setText(
                tr(self.ui_lang, "status_need_key", provider=provider_name))
        else:
            self.setup_status.setText(tr(
                self.ui_lang, "status_ready",
                provider=provider_name, model=self.model))

    def _select_package(self, package_id: int) -> None:
        if self._is_running:
            return  # changing package requires stopping first
        self.selected_package_id = package_id
        self._apply_theme()
        self._refresh_setup_status()

    def _on_target_lang_changed(self) -> None:
        data = self.lang_combo.currentData()
        if data:
            self.target_lang_code = data[1]
            self._save_env({"TARGET_LANGUAGE_CODE": self.target_lang_code})

    # ------------------------------------------------------------ settings
    def _open_settings(self) -> None:
        current_source = (
            ("process", self.target_pid, self.target_app_name)
            if self.target_pid is not None
            else ("device", self.device_index, self.device_name)
        )
        old_stream_sig = (
            self.provider, self.model, self.api_key, self.target_lang_code,
            self.target_pid, self.device_index, self.device_name, self.glossary,
        )
        dlg = SettingsDialog(
            self,
            ui_lang=self.ui_lang,
            provider=self.provider,
            model=self.model,
            api_keys=self.api_keys,
            glossary=self.glossary,
            selected_source=current_source,
            trans_font_size=self.trans_font_size,
            orig_font_size=self.orig_font_size,
            trans_color=self.trans_color_override,
            orig_color=self.orig_color_override,
            target_lang_code=self.target_lang_code,
            theme_id=self.theme_id,
            capturing=self._is_running,
        )
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        self.ui_lang = dlg.ui_lang_combo.currentData() or "en"
        self.provider = dlg.provider_combo.currentData() or "gemini"
        self.model = (dlg.model_combo.currentData()
                      or DEFAULT_MODEL_BY_PROVIDER[self.provider])
        updated_keys = dlg.get_api_keys()
        env_values: dict[str, str] = {}
        for pid, env_var in PROVIDER_ENV_MAP.items():
            val = updated_keys.get(pid, "").strip()
            if val != self.api_keys.get(pid, ""):
                self.api_keys[pid] = val
                if val:
                    env_values[env_var] = val
        self.glossary = dlg.glossary_input.toPlainText().strip()
        src_mode, src_id, src_name = (
            dlg.device_combo.currentData() or ("device", None, ""))
        if src_mode == "process":
            self.target_pid, self.target_app_name = src_id, src_name
            self.device_index, self.device_name = None, ""
        else:
            self.target_pid, self.target_app_name = None, ""
            self.device_index, self.device_name = src_id, src_name or ""

        self.trans_font_size = dlg.trans_font_spin.value()
        self.orig_font_size = dlg.orig_font_spin.value()
        self.font_size = self.trans_font_size
        self.trans_color_override = dlg.get_trans_color_override()
        self.orig_color_override = dlg.get_orig_color_override()

        self.target_lang_code = (
            dlg.target_lang_combo.currentData() or self.target_lang_code)
        idx = next(
            (i for i, (_, _, c) in enumerate(LANGUAGE_OPTIONS)
             if c == self.target_lang_code), 0)
        self.lang_combo.blockSignals(True)
        self.lang_combo.setCurrentIndex(idx)
        self.lang_combo.blockSignals(False)

        env_values.update({
            "UI_LANGUAGE": self.ui_lang,
            "AI_PROVIDER": self.provider,
            "AI_MODEL": self.model,
            "TARGET_LANGUAGE_CODE": self.target_lang_code,
            "TRANS_FONT_SIZE": str(self.trans_font_size),
            "ORIG_FONT_SIZE": str(self.orig_font_size),
            "TRANS_COLOR": self.trans_color_override,
            "ORIG_COLOR": self.orig_color_override,
        })
        self._save_env(env_values)
        self._set_theme(dlg.theme_combo.currentData() or DEFAULT_THEME)
        self._apply_ui_language()

        # Re-render results/minutes too if on Results page so font/color apply immediately.
        if self.pages.currentIndex() == self.PAGE_RESULTS and self._last_outputs is not None:
            self._show_results(outputs=self._last_outputs, generating=False)

        # If currently running and stream settings changed, hot-restart the stream
        # seamlessly while preserving transcript entries & ongoing recording!
        new_stream_sig = (
            self.provider, self.model, self.api_key, self.target_lang_code,
            self.target_pid, self.device_index, self.device_name, self.glossary,
        )
        if self._is_running and new_stream_sig != old_stream_sig:
            self._hot_restart_stream()

    def _open_token_dashboard(self) -> None:
        session_id = self._session_id or self._last_session_id
        aggregate = self.usage.aggregate(session_id=session_id)

        def _do_reset() -> dict:
            self.usage.reset()
            self._refresh_usage_bar()
            return self.usage.aggregate(session_id=session_id)

        dlg = TokenDashboardDialog(
            self, lang=self.ui_lang, theme=self.theme,
            aggregate=aggregate, on_reset=_do_reset)
        dlg.exec()

    # ------------------------------------------------------------ warnings
    def _show_warning(
        self,
        title: str,
        message: str,
        *,
        offer_settings: bool = False,
        dedup_key: str = "",
        cooldown_sec: float = 8.0,
    ) -> bool:
        """Pop up a sanitized warning dialog for any error or anomaly.

        Returns True if the user clicked 'Open Settings' (when offered).
        Prevents stacking nested modals or spamming identical alerts during
        reconnect loops.
        """
        safe_msg = sanitize(message, tuple(self.api_keys.values())).strip()
        if not safe_msg:
            return False
        now = time.monotonic()
        key = dedup_key or f"{title}:{safe_msg}"
        if cooldown_sec > 0 and self._last_warning_key[0] == key:
            if (now - self._last_warning_key[1]) < cooldown_sec:
                return False
        if self._warning_open:
            return False
        self._last_warning_key = (key, now)
        self._warning_open = True
        open_settings_clicked = False
        try:
            box = QMessageBox(self)
            if self._pinned:
                box.setWindowFlags(
                    box.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
            box.setStyleSheet(build_dialog_stylesheet(self.theme))
            box.setIcon(QMessageBox.Icon.Warning)
            box.setWindowTitle(title)
            box.setText(safe_msg)
            settings_btn = None
            if offer_settings:
                settings_btn = box.addButton(
                    tr(self.ui_lang, "warn_open_settings_btn"),
                    QMessageBox.ButtonRole.AcceptRole,
                )
                box.addButton(QMessageBox.StandardButton.Cancel)
            else:
                box.setStandardButtons(QMessageBox.StandardButton.Ok)
            box.exec()
            open_settings_clicked = (
                settings_btn is not None and box.clickedButton() is settings_btn
            )
        finally:
            self._warning_open = False
        if open_settings_clicked:
            self._open_settings()
        return open_settings_clicked

    # ------------------------------------------------------------- session
    def _confirm_recording_privacy(self) -> bool:
        """Privacy reminder before EVERY recording start (packages 1/2/3).
        Confirm starts, cancel does not; no 'don't show again'."""
        box = QMessageBox(self)
        if self._pinned:
            box.setWindowFlags(box.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(tr(self.ui_lang, "privacy_title"))
        box.setText(tr(self.ui_lang, "privacy_text"))
        box.setStandardButtons(
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel)
        return box.exec() == QMessageBox.StandardButton.Yes

    def _init_autosave_file(self, target_lang_label: str) -> None:
        try:
            TRANSCRIPTS_DIR.mkdir(parents=True, exist_ok=True)
            now = self._session_start_time or datetime.now()
            self._autosave_path = (
                TRANSCRIPTS_DIR / f"transcript_{now.strftime('%Y%m%d_%H%M%S')}.md")
            lang = self.ui_lang
            header = (
                f"{tr(lang, 'md_title')}\n\n"
                f"- {tr(lang, 'md_start_time')}: {now.strftime('%Y-%m-%d %H:%M:%S')}\n"
                f"- {tr(lang, 'md_target_lang')}: {target_lang_label}\n"
                f"- Provider: {PROVIDER_NAME_MAP.get(self.provider, self.provider)}"
                f" ({self.model})\n\n---\n\n"
            )
            self._autosave_path.write_text(header, encoding="utf-8")
        except Exception as exc:
            self._autosave_path = None
            log_crash("autosave init error", exc, tuple(self.api_keys.values()))
            self._show_warning(
                tr(self.ui_lang, "warn_export_error_title"),
                tr(self.ui_lang, "warn_export_error_msg", err=exc),
                dedup_key="autosave_init",
                cooldown_sec=30.0,
            )

    def _append_autosave(self, entry: dict) -> None:
        if not self._autosave_path:
            return
        try:
            lang = self.ui_lang
            lines = [f"### [{entry['time_str']}]\n"]
            if entry["original"]:
                lines.append(f"- **{tr(lang, 'md_orig')}**: {entry['original']}\n")
            if entry["translated"]:
                lines.append(f"- **{tr(lang, 'md_trans')}**: {entry['translated']}\n")
            lines.append("\n")
            with self._autosave_path.open("a", encoding="utf-8") as f:
                f.write("".join(lines))
        except Exception as exc:
            log_crash("autosave write error", exc, tuple(self.api_keys.values()))
            self._show_warning(
                tr(self.ui_lang, "warn_export_error_title"),
                tr(self.ui_lang, "warn_export_error_msg", err=exc),
                dedup_key="autosave_write",
                cooldown_sec=30.0,
            )

    def _start_translation(self) -> None:
        if self._is_running:
            return
        pkg = get_package(self.selected_package_id)
        if pkg.transcript:
            provider_name = PROVIDER_NAME_MAP.get(self.provider, self.provider)
            if not self.api_key:
                self._show_warning(
                    tr(self.ui_lang, "warn_missing_api_title"),
                    tr(self.ui_lang, "warn_missing_api_msg", provider=provider_name),
                    offer_settings=True,
                    cooldown_sec=0.0,
                )
                if not self.api_key or not valid_api_key(self.api_key):
                    return
            elif not valid_api_key(self.api_key):
                self._show_warning(
                    tr(self.ui_lang, "warn_invalid_api_title"),
                    tr(self.ui_lang, "warn_invalid_api_msg", provider=provider_name),
                    offer_settings=True,
                    cooldown_sec=0.0,
                )
                if not valid_api_key(self.api_key):
                    return
        if pkg.needs_privacy_reminder and not self._confirm_recording_privacy():
            return

        # Fresh session: previous results were already saved/exportable.
        self._transcript_entries = []
        self._current_orig_buf = ""
        self._current_trans_buf = ""
        self._turn_started_at = None
        self._last_text_at = None
        self._turn_had_real_usage = False
        self._last_outputs = None
        self._paused = False
        self._elapsed_accum = 0.0
        now = datetime.now()
        self._session_start_time = now
        self._session_id = f"{now.strftime('%Y%m%d_%H%M%S')}_pkg{pkg.id}"
        self._session_dir = SESSIONS_DIR / self._session_id
        self._active_package = pkg
        self._last_package = pkg
        self._autosave_path = None
        try:
            if pkg.transcript:
                self._init_autosave_file(self.lang_combo.currentText())

            if pkg.record:
                self._recorder = DualTrackRecorder()
                self._recorder.start()
                recorder = self._recorder
                self._mic = create_mic_capturer(
                    on_chunk=lambda pcm: (
                        recorder.feed("mic", pcm)
                        if (self._recorder is recorder and not self._paused) else None
                    ),
                    on_error=self.sig_error.emit,
                )
                self._mic.start()

            self._is_running = True
            self._started_monotonic = time.monotonic()
            self._start_stream_workers(pkg)
        except Exception as exc:
            log_crash("start_translation error", exc, tuple(self.api_keys.values()))
            self._stop_translation(finalize=False)
            self._show_warning(
                tr(self.ui_lang, "warn_start_error_title"),
                tr(self.ui_lang, "warn_start_error_msg", err=exc),
                offer_settings=True,
                cooldown_sec=0.0,
            )
            return

        self._timer.start()
        self.pause_btn.setText(tr(self.ui_lang, "pause_btn"))
        self._refresh_mini_header()
        self._refresh_usage_bar()
        self._render_subtitles()
        self._show_page(self.PAGE_MINI)

    def _start_stream_workers(self, pkg) -> None:
        if pkg.transcript:
            target_lang, target_lang_code = self.lang_combo.currentData()
            self._translator = create_translator(
                provider=self.provider,
                api_key=self.api_key,
                model=self.model,
                target_language=target_lang,
                target_language_code=target_lang_code,
                glossary=self.glossary,
                device_index=self.device_index,
                device_name=self.device_name,
                target_pid=self.target_pid,
                target_app_name=self.target_app_name,
                openai_api_key_fallback=self.api_keys.get("openai", ""),
                on_original=self.sig_original.emit,
                on_translated=self.sig_translated.emit,
                on_turn_complete=self.sig_turn_complete.emit,
                on_status=self.sig_status.emit,
                on_error=self.sig_error.emit,
                on_silence_warning=self.sig_silence_warning.emit,
                on_level=self.sig_level.emit,
                on_usage=self.sig_usage.emit,
                translate=pkg.translation,
                on_audio_chunk=(
                    (lambda pcm: self._recorder.feed("remote", pcm)
                     if (self._recorder and not self._paused) else None)
                    if pkg.record else None
                ),
            )
            if self._paused and hasattr(self._translator, "set_paused"):
                self._translator.set_paused(True)
            self._translator.start()
            self.status_label.setText(tr(
                self.ui_lang, "status_connecting",
                provider=PROVIDER_NAME_MAP.get(self.provider, self.provider),
                model=self.model))
        else:
            # Package 1: record only, no API key / translator needed.
            self._record_capturer = create_system_capturer(
                device_index=self.device_index,
                device_name=self.device_name,
                target_pid=self.target_pid,
                target_app_name=self.target_app_name,
                on_error=self.sig_error.emit,
                raw_tap=lambda pcm: (
                    self._recorder.feed("remote", pcm)
                    if (self._recorder and not self._paused) else None
                ),
                on_silence_warning=self.sig_silence_warning.emit,
                on_notice=self.sig_status.emit,
                on_level=self.sig_level.emit,
            )
            self._record_capturer.start()

            def _drain(capturer=self._record_capturer):
                while self._is_running and self._record_capturer is capturer:
                    try:
                        capturer.audio_queue.get(timeout=0.25)
                    except Exception:
                        pass

            threading.Thread(target=_drain, daemon=True).start()
            self.status_label.setText(
                tr(self.ui_lang, "status_recording", pkg=pkg.id))

    def _hot_restart_stream(self) -> None:
        """Restart only the translator / remote capturer when Settings change live."""
        pkg = self._active_package
        if not self._is_running or pkg is None:
            return
        if pkg.transcript and (not self.api_key or not valid_api_key(self.api_key)):
            provider_name = PROVIDER_NAME_MAP.get(self.provider, self.provider)
            key = "warn_missing_api_msg" if not self.api_key else "warn_invalid_api_msg"
            title_key = "warn_missing_api_title" if not self.api_key else "warn_invalid_api_title"
            self._show_warning(
                tr(self.ui_lang, title_key),
                tr(self.ui_lang, key, provider=provider_name),
                offer_settings=True,
                cooldown_sec=0.0,
            )
            return
        self._flush_current_turn()
        if self._translator:
            self._translator.stop()
            self._translator = None
        if self._record_capturer:
            self._record_capturer.stop()
            self._record_capturer = None
        try:
            self._start_stream_workers(pkg)
        except Exception as exc:
            log_crash("hot_restart_stream error", exc, tuple(self.api_keys.values()))
            self._show_warning(
                tr(self.ui_lang, "warn_start_error_title"),
                tr(self.ui_lang, "warn_start_error_msg", err=exc),
                offer_settings=True,
                cooldown_sec=0.0,
            )

    def _toggle_pause(self) -> None:
        if not self._is_running:
            return
        if not self._paused:
            self._flush_current_turn()
            if self._started_monotonic is not None:
                self._elapsed_accum += max(0.0, time.monotonic() - self._started_monotonic)
                self._started_monotonic = None
            self._paused = True
            if self._translator and hasattr(self._translator, "set_paused"):
                self._translator.set_paused(True)
            self.pause_btn.setText(tr(self.ui_lang, "resume_btn"))
            self.status_label.setText(tr(self.ui_lang, "status_paused"))
        else:
            self._paused = False
            self._started_monotonic = time.monotonic()
            if self._translator and hasattr(self._translator, "set_paused"):
                self._translator.set_paused(False)
            self.pause_btn.setText(tr(self.ui_lang, "pause_btn"))
            self.status_label.setText(tr(
                self.ui_lang, "status_translating",
                device=self.target_app_name or self.device_name or "Auto",
                provider=PROVIDER_NAME_MAP.get(self.provider, self.provider),
                model=self.model,
            ))
        self._refresh_mini_header()

    def _stop_translation(self, finalize: bool = True) -> None:
        was_running = self._is_running
        pkg = self._active_package
        self._flush_current_turn()  # records final partial turn's usage
        if self._translator:
            self._translator.stop()
            self._translator = None
        self._is_running = False
        self._paused = False
        self._elapsed_accum = 0.0
        self._started_monotonic = None
        self._timer.stop()
        if self._record_capturer:
            self._record_capturer.stop()
            self._record_capturer = None
        if self._mic:
            self._mic.stop()
            self._mic = None
        if not was_running or pkg is None or self._session_dir is None:
            return
        if self._recorder:
            self._recorder.stop()
        entries = list(self._transcript_entries)
        session_dir = self._session_dir
        recorder = self._recorder
        session_id = self._session_id
        self._last_session_id = session_id
        started_dt = self._session_start_time or datetime.now()
        started = started_dt.strftime("%Y-%m-%d %H:%M:%S")
        file_stamp = started_dt.strftime("%Y%m%d_%H%M%S")
        provider, model, api_key = self.provider, self.model, self.api_key
        self._recorder = None
        self._active_package = None
        self._session_id = ""

        if not finalize:
            return

        # Results page immediately; minutes fill in when finalized.
        self._show_results(outputs=None, generating=pkg.transcript)
        self._show_page(self.PAGE_RESULTS)

        def _record_minutes_usage(event: dict) -> None:
            self.usage.record(
                feature="minutes",
                provider=event.get("provider", provider),
                model=event.get("model", ""),
                input_tokens=event.get("input_tokens"),
                output_tokens=event.get("output_tokens"),
                input_text=event.get("input_text", ""),
                output_text=event.get("output_text", ""),
                session_id=session_id,
            )

        def _finalize_in_thread() -> None:
            try:
                outputs = finalize_session(
                    pkg, session_dir, entries, recorder,
                    stem=f"session_{file_stamp}",
                    header_lines=[
                        "# Session / 工作階段",
                        f"- Package: {pkg.id}",
                        f"- Started: {started}",
                    ],
                    minutes_generator=lambda ents: generate_meeting_minutes(
                        ents,
                        provider=provider,
                        api_key=api_key,
                        selected_model=model,
                        local_fallback=lambda: build_summary(ents),
                        on_usage=_record_minutes_usage,
                    ),
                )
                self.sig_session_finalized.emit(outputs)
            except Exception as exc:
                log_crash("finalize_session error", exc, (api_key,))
                self.sig_session_finalized.emit(None)
                self.sig_error.emit(str(exc))

        threading.Thread(target=_finalize_in_thread, daemon=True).start()

    def _on_session_finalized(self, outputs) -> None:
        self._last_outputs = outputs
        if self.pages.currentIndex() == self.PAGE_RESULTS:
            self._show_results(outputs=outputs, generating=False)
            if (
                outputs is not None
                and outputs.minutes_source == "local"
                and outputs.minutes_error
            ):
                clean_err = sanitize(
                    outputs.minutes_error, tuple(self.api_keys.values())
                ).strip()
                if len(clean_err) > 260:
                    clean_err = clean_err[:257] + "..."
                self._show_warning(
                    tr(self.ui_lang, "warn_minutes_fallback_title"),
                    tr(self.ui_lang, "warn_minutes_fallback_msg", err=clean_err),
                    offer_settings=True,
                    dedup_key=f"minutes_err:{clean_err[:80]}",
                    cooldown_sec=10.0,
                )

    # ---------------------------------------------------------------- mini
    def _tick_timer(self) -> None:
        now = time.monotonic()
        total_sec = self._elapsed_accum
        if self._started_monotonic is not None and not self._paused:
            total_sec += max(0.0, now - self._started_monotonic)
        elapsed = int(total_sec)
        hrs, rem = divmod(elapsed, 3600)
        mins, secs = divmod(rem, 60)
        self.mini_elapsed.setText(
            f"{hrs:02d}:{mins:02d}:{secs:02d}" if hrs
            else f"{mins:02d}:{secs:02d}")

        # Automatic paragraph segmentation so pauses, video switches, and long
        # continuous speech cleanly break into readable paragraphs WITHOUT
        # splitting an original sentence before its delayed translation arrives.
        if self._is_running and not self._paused and (
            self._current_orig_buf.strip() or self._current_trans_buf.strip()
        ):
            gap = (now - self._last_text_at) if self._last_text_at is not None else 0.0
            dur = (now - self._turn_started_at) if self._turn_started_at is not None else 0.0
            pkg = self._active_package
            want_trans = pkg is None or pkg.translation
            has_trans = bool(self._current_trans_buf.strip())
            waiting_for_trans = want_trans and not has_trans
            tail_text = (self._current_trans_buf or self._current_orig_buf).rstrip()
            ends_punct = bool(tail_text) and tail_text.endswith(self._SENTENCE_ENDINGS)

            if waiting_for_trans:
                # Give Live Translate up to 4.5s for output_transcription to
                # catch up with input_transcription before sealing the block.
                if gap >= 4.5 or dur >= 25.0:
                    self._flush_current_turn()
            else:
                if gap >= 2.5 or (dur >= 12.0 and ends_punct) or dur >= 20.0:
                    self._flush_current_turn()

    def _refresh_mini_header(self) -> None:
        lang, theme = self.ui_lang, self.theme
        pkg = self._active_package or get_package(self.selected_package_id)
        recording = pkg.record
        if self._paused:
            dot_color = theme.pause_bg
            state_text = tr(lang, "paused_label")
        else:
            dot_color = theme.danger if recording else theme.accent
            state_text = tr(lang, "rec_label" if recording else "capturing_label")
        self.mini_dot.setStyleSheet(f"color: {dot_color}; font-size: 16px;")
        self.mini_state.setText(state_text)
        self.mini_state.setStyleSheet(f"color: {dot_color}; font-weight: 700;")
        badge_key = (
            "badge_translation" if pkg.translation
            else "badge_transcript" if pkg.transcript
            else "badge_record"
        )
        self.mini_badge.setText(tr(lang, badge_key))
        self.mini_badge.setStyleSheet(
            f"background-color: {theme.accent}; color: {theme.on_accent};"
            " border-radius: 10px; padding: 3px 12px; font-weight: 700;")
        self.usage_bar.setVisible(pkg.transcript)
        self.subtitle_view.setVisible(pkg.transcript)
        self.record_only_box.setVisible(not pkg.transcript)
        self._tick_timer()

    def _refresh_usage_bar(self) -> None:
        bucket = dict(self.usage.session_bucket(self._session_id))
        # While streaming before turn flush / metadata arrives, reflect live
        # in-flight text volume so the counter visibly updates in real time.
        if (
            self._is_running
            and not self._turn_had_real_usage
            and (self._current_orig_buf.strip() or self._current_trans_buf.strip())
        ):
            live_in = estimate_tokens(self._current_orig_buf.strip())
            live_out = estimate_tokens(
                self._current_trans_buf.strip() or self._current_orig_buf.strip()
            )
            bucket["input_tokens"] = int(bucket.get("input_tokens") or 0) + live_in
            bucket["output_tokens"] = int(bucket.get("output_tokens") or 0) + live_out
            if int(bucket.get("calls") or 0) == 0:
                bucket["calls"] = 1
            bucket["has_estimated"] = True
        self.usage_line.setText(format_usage_line(bucket, self.ui_lang))
        hint = tr(self.ui_lang, "usage_per_call")
        if bucket.get("has_estimated"):
            hint += " " + tr(self.ui_lang, "usage_estimated_suffix")
        self.usage_hint.setText(hint)

    def _render_subtitles(self) -> None:
        pkg = self._active_package or self._last_package
        if pkg is not None and not pkg.transcript:
            return
        theme = self.theme
        trans_sz = self.trans_font_size
        orig_sz = self.orig_font_size
        trans_col = self.effective_trans_color
        orig_col = self.effective_orig_color
        want_trans = pkg is None or pkg.translation

        # Preserve scroll position if user scrolled up to read earlier paragraphs.
        sb = self.subtitle_view.verticalScrollBar()
        at_bottom = sb.value() >= max(0, sb.maximum() - 24)

        blocks: list[str] = []
        # Show recent sealed paragraphs + live active paragraph clearly separated.
        recent_entries = self._transcript_entries[-40:]
        for entry in recent_entries:
            stamp = _escape(entry.get("time_str", ""))
            orig = entry.get("original", "").strip()
            trans = entry.get("translated", "").strip()
            parts: list[str] = [
                f"<div style='color:{theme.muted}; font-size:9pt; margin-bottom:2px;"
                f" font-family:{FONT_STACK_CSS};'>[{stamp}]</div>"
            ]
            if want_trans and trans:
                parts.append(
                    f"<div style='color:{trans_col}; font-size:{trans_sz}pt;"
                    f" font-weight:700; line-height:1.45; font-family:{FONT_STACK_CSS};'>"
                    f"{_escape(trans)}</div>"
                )
            if orig:
                parts.append(
                    f"<div style='color:{orig_col}; font-size:{orig_sz}pt;"
                    f" line-height:1.45; margin-top:3px; font-family:{FONT_STACK_CSS};'>"
                    f"{_escape(orig)}</div>"
                )
            blocks.append(
                f"<div style='margin:0 0 6px 0;'>"
                + "".join(parts)
                + "</div>"
                + f"<hr style='background-color:{theme.border}; border:0; height:1px;'/>"
            )

        cur_orig = self._current_orig_buf.strip()
        cur_trans = self._current_trans_buf.strip()
        if cur_orig or cur_trans:
            live_parts: list[str] = []
            if want_trans and cur_trans:
                live_parts.append(
                    f"<div style='color:{trans_col}; font-size:{trans_sz}pt;"
                    f" font-weight:700; line-height:1.45; font-family:{FONT_STACK_CSS};'>"
                    f"{_escape(cur_trans)}</div>"
                )
            if cur_orig:
                live_parts.append(
                    f"<div style='color:{orig_col}; font-size:{orig_sz}pt;"
                    f" line-height:1.45; margin-top:3px; font-family:{FONT_STACK_CSS};'>"
                    f"{_escape(cur_orig)}</div>"
                )
            blocks.append(
                f"<div style='border-left:3px solid {theme.danger};"
                f" padding:6px 0 6px 10px; margin-bottom:4px;'>"
                + "".join(live_parts) + "</div>"
            )

        if not blocks:
            blocks.append(
                f"<div style='color:{theme.muted}; font-size:{trans_sz}pt;"
                f" font-family:{FONT_STACK_CSS};'>"
                f"{_escape(tr(self.ui_lang, 'mini_waiting'))}</div>"
            )
        self.subtitle_view.setHtml("".join(blocks))
        if at_bottom:
            sb.setValue(sb.maximum())

    def _handle_original(self, text: str) -> None:
        if self._paused:
            return
        now = time.monotonic()
        if self._turn_started_at is None:
            self._turn_started_at = now
        self._last_text_at = now
        self._current_orig_buf += text
        self._render_subtitles()
        self._refresh_usage_bar()

    def _handle_translated(self, text: str) -> None:
        if self._paused:
            return
        now = time.monotonic()
        if self._turn_started_at is None:
            self._turn_started_at = now
        self._last_text_at = now
        self._current_trans_buf += text
        self._render_subtitles()
        self._refresh_usage_bar()

    def _handle_usage(self, in_tokens: int, out_tokens: int, calls: int) -> None:
        if not self._is_running:
            return
        pkg = self._active_package
        if pkg is None or not pkg.transcript:
            return
        feature = "translation" if pkg.translation else "transcript"
        if in_tokens > 0 or out_tokens > 0:
            self._turn_had_real_usage = True
        self.usage.record(
            feature=feature,
            provider=self.provider,
            model=self.model,
            input_tokens=in_tokens,
            output_tokens=out_tokens,
            calls=calls,
            session_id=self._session_id,
        )
        self._refresh_usage_bar()

    def _flush_current_turn(self) -> None:
        orig = self._current_orig_buf.strip()
        trans = self._current_trans_buf.strip()
        self._turn_started_at = None
        self._last_text_at = None
        if not (orig or trans):
            return
        now = datetime.now()
        offset = (
            (now - self._session_start_time).total_seconds()
            if self._session_start_time else 0.0
        )
        entry = {
            "time_str": now.strftime("%H:%M:%S"),
            "offset_sec": max(0.0, offset),
            "original": orig,
            "translated": trans,
        }
        self._transcript_entries.append(entry)
        self._append_autosave(entry)
        self._current_orig_buf = ""
        self._current_trans_buf = ""
        # Record estimated token usage only when real provider usage_metadata
        # did not arrive for this turn (prevents double-counting).
        pkg = self._active_package
        if (
            self._is_running
            and pkg is not None
            and pkg.transcript
            and not self._turn_had_real_usage
        ):
            if pkg.translation:
                feature, in_text, out_text = "translation", orig, trans
            else:
                feature, in_text, out_text = "transcript", orig, orig
            self.usage.record(
                feature=feature, provider=self.provider, model=self.model,
                input_text=in_text, output_text=out_text,
                session_id=self._session_id,
            )
        self._turn_had_real_usage = False
        self._refresh_usage_bar()
        self._render_subtitles()

    def _handle_turn_complete(self) -> None:
        pkg = self._active_package
        want_trans = pkg is None or pkg.translation
        # If only input_transcription arrived and output_transcription hasn't
        # landed yet, hold the paragraph briefly instead of orphaning the
        # translation into the next block.
        if (
            want_trans
            and self._current_orig_buf.strip()
            and not self._current_trans_buf.strip()
        ):
            return
        self._flush_current_turn()

    def _handle_status(self, msg: str) -> None:
        self.status_label.setStyleSheet(f"color: {self.theme.muted};")
        self.status_label.setText(msg)

    def _handle_level(self, rms: float, pid: int, fmt: str) -> None:
        from audio_levels import level_bar
        if not self._is_running:
            return
        self.level_label.setText(
            f"PID {pid} {level_bar(rms)} {fmt}".strip())

    def _handle_silence_warning(self) -> None:
        # Long total silence: likely muted system output (post-volume
        # loopback hears nothing) or wrong device/app. Alert clearly, don't die.
        if not self._is_running:
            return
        warn_msg = tr(self.ui_lang, "silence_warning")
        self.status_label.setStyleSheet(f"color: {self.theme.warn_text};")
        self.status_label.setText(warn_msg)
        self._show_warning(
            tr(self.ui_lang, "warn_audio_silence_title"),
            warn_msg,
            offer_settings=True,
            dedup_key="silence_warning",
            cooldown_sec=60.0,
        )

    def _handle_error(self, msg: str) -> None:
        # Defence in depth: never display a key, even if a backend
        # error message echoes it back.
        msg = sanitize(msg, tuple(self.api_keys.values()))
        self.status_label.setStyleSheet(f"color: {self.theme.danger};")
        self.status_label.setText(msg)
        if self.pages.currentIndex() == self.PAGE_SETUP:
            self.setup_status.setText(msg)
        low = msg.lower()
        offer_settings = any(
            tok in low for tok in (
                "api key", "api_key", "apikey", "x-goog-api-key",
                "401", "403", "unauthenticated", "permission_denied",
                "invalid_api_key", "authentication", "unauthorized",
                "device", "loopback", "microphone", "audio",
            )
        )
        self._show_warning(
            tr(self.ui_lang, "warn_error_title"),
            msg,
            offer_settings=offer_settings,
            dedup_key=f"err:{msg[:100]}",
            cooldown_sec=10.0,
        )

    # ------------------------------------------------------------- results
    def _refresh_results_header(self) -> None:
        pkg = self._last_package
        lang = self.ui_lang
        if pkg is not None and pkg.translation:
            self.results_transcript_title.setText(
                tr(lang, "results_transcript_title"))
        else:
            self.results_transcript_title.setText(
                tr(lang, "results_transcript_only_title"))

    def _render_results_transcript(self) -> None:
        if not hasattr(self, "results_view"):
            return
        theme = self.theme
        pkg = self._last_package
        if pkg is not None and not pkg.transcript:
            self.results_view.setHtml(
                f"<div style='color:{theme.muted};'>"
                f"{_escape(tr(self.ui_lang, 'mini_record_only_hint'))}</div>")
            return
        if not self._transcript_entries:
            self.results_view.setHtml(
                f"<div style='color:{theme.muted};'>"
                f"{_escape(tr(self.ui_lang, 'results_empty'))}</div>")
            return
        trans_sz = self.trans_font_size
        orig_sz = self.orig_font_size
        trans_col = self.effective_trans_color
        orig_col = self.effective_orig_color
        blocks = []
        for entry in self._transcript_entries:
            stamp = _escape(entry.get("time_str", ""))
            orig = entry.get("original", "").strip()
            trans = entry.get("translated", "").strip()
            parts = [
                f"<div style='color:{theme.accent}; font-size:9pt; font-weight:700;"
                f" margin-bottom:2px; font-family:{FONT_STACK_CSS};'>[{stamp}]</div>"
            ]
            if trans:
                parts.append(
                    f"<div style='color:{trans_col}; font-size:{trans_sz}pt;"
                    f" font-weight:700; line-height:1.45; font-family:{FONT_STACK_CSS};'>"
                    f"{_escape(trans)}</div>"
                )
            if orig:
                parts.append(
                    f"<div style='color:{orig_col}; font-size:{orig_sz}pt;"
                    f" line-height:1.45; margin-top:3px; font-family:{FONT_STACK_CSS};'>"
                    f"{_escape(orig)}</div>"
                )
            blocks.append(
                f"<div style='margin:4px 0 8px 0;'>"
                + "".join(parts)
                + "</div>"
                + f"<hr style='background-color:{theme.border}; border:0; height:1px;'/>"
            )
        self.results_view.setHtml("".join(blocks))

    def _minutes_html(self, text: str) -> str:
        theme = self.theme
        body_sz = self.trans_font_size
        head_sz = body_sz + 1
        # Strip complete HTML comment blocks (including multi-line error notes).
        cleaned = re.sub(r"<!--.*?-->", "", text, flags=re.S)
        blocks = []
        for line in cleaned.splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("<!--") or stripped.endswith("-->"):
                continue
            if stripped.startswith("#"):
                heading = stripped.lstrip("#").strip()
                blocks.append(
                    f"<div style='color:{theme.accent}; font-size:{head_sz}pt;"
                    f" font-weight:700; margin:12px 0 4px;"
                    f" font-family:{FONT_STACK_CSS};'>"
                    f"{_escape(heading)}</div>")
            elif stripped.startswith(("- ", "* ")):
                blocks.append(
                    f"<div style='color:{self.effective_trans_color};"
                    f" font-size:{body_sz}pt; line-height:1.5; margin:2px 0 2px 14px;"
                    f" font-family:{FONT_STACK_CSS};'>"
                    f"• {_escape(stripped[2:])}</div>")
            else:
                blocks.append(
                    f"<div style='color:{theme.text}; font-size:{body_sz}pt;"
                    f" line-height:1.5; font-family:{FONT_STACK_CSS};'>"
                    f"{_escape(stripped)}</div>")
        return "".join(blocks)

    def _show_results(self, outputs, generating: bool) -> None:
        lang, theme = self.ui_lang, self.theme
        pkg = self._last_package
        self._refresh_results_header()
        self._render_results_transcript()

        if pkg is not None and not pkg.transcript:
            self.minutes_title_label.setText(tr(lang, "minutes_none_title"))
            self.minutes_badge.setText("")
            self.minutes_view.setHtml(
                f"<div style='color:{theme.muted};'>"
                f"{_escape(tr(lang, 'minutes_none_pkg1'))}</div>")
        elif generating:
            self.minutes_title_label.setText(tr(lang, "minutes_title"))
            self.minutes_badge.setText(tr(lang, "minutes_generating"))
            self.minutes_badge.setStyleSheet(
                f"background-color: {theme.surface_alt}; color: {theme.accent};"
                " border-radius: 10px; padding: 2px 10px; font-weight: 700;")
            self.minutes_view.setHtml(
                f"<div style='color:{theme.muted};'>"
                f"{_escape(tr(lang, 'status_generating_minutes', provider=PROVIDER_NAME_MAP.get(self.provider, self.provider)))}</div>")
        elif outputs is not None and outputs.summary_path is not None:
            is_ai = outputs.minutes_source == "ai"
            self.minutes_title_label.setText(
                tr(lang, "minutes_title" if is_ai else "minutes_local_title"))
            self.minutes_badge.setText(
                tr(lang, "minutes_ai_badge" if is_ai else "minutes_local_badge"))
            badge_bg = theme.surface_alt if is_ai else theme.warn_bg
            badge_fg = theme.accent if is_ai else theme.warn_text
            self.minutes_badge.setStyleSheet(
                f"background-color: {badge_bg}; color: {badge_fg};"
                " border-radius: 10px; padding: 2px 10px; font-weight: 700;")
            try:
                text = outputs.summary_path.read_text(encoding="utf-8")
            except Exception:
                text = ""
            # Drop the file's own title line; the pane header carries it.
            lines = [ln for ln in text.splitlines()
                     if not ln.startswith("# AI Meeting Minutes")
                     and not ln.startswith("# Local Key-Points")]
            self.minutes_view.setHtml(self._minutes_html("\n".join(lines)))
        else:
            self.minutes_title_label.setText(tr(lang, "minutes_title"))
            self.minutes_badge.setText("")
            self.minutes_view.clear()

        has_transcript = bool(self._transcript_entries)
        has_minutes = bool(outputs is not None and outputs.summary_path)
        has_audio = bool(outputs is not None and outputs.audio_paths)
        self.export_transcript_btn.setEnabled(has_transcript)
        self.export_minutes_btn.setEnabled(has_minutes)
        self.export_audio_btn.setEnabled(has_audio)
        if generating:
            self.results_status.setText(tr(lang, "minutes_generating"))
        elif outputs is not None:
            self.results_status.setText(
                tr(lang, "status_saved", folder=str(outputs.directory)))
        else:
            self.results_status.setText("")

    def _discard_and_back(self) -> None:
        lang = self.ui_lang
        box = QMessageBox(self)
        if self._pinned:
            box.setWindowFlags(box.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(tr(lang, "discard_confirm_title"))
        box.setText(tr(lang, "discard_confirm_msg"))
        box.setStandardButtons(
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel
        )
        if box.exec() != QMessageBox.StandardButton.Yes:
            return
        # Delete saved session directory and autosave transcript file from disk.
        if self._last_outputs is not None and self._last_outputs.directory:
            try:
                shutil.rmtree(self._last_outputs.directory, ignore_errors=True)
            except Exception:
                pass
        elif self._session_dir is not None and self._session_dir.exists():
            try:
                shutil.rmtree(self._session_dir, ignore_errors=True)
            except Exception:
                pass
        if self._autosave_path is not None and self._autosave_path.exists():
            try:
                self._autosave_path.unlink(missing_ok=True)
            except Exception:
                pass
        self._clear_and_back()
        self.setup_status.setText(tr(lang, "status_discarded"))

    def _clear_and_back(self) -> None:
        self._transcript_entries = []
        self._current_orig_buf = ""
        self._current_trans_buf = ""
        self._autosave_path = None
        self._session_start_time = None
        self._last_outputs = None
        self._last_package = None
        self.results_view.clear()
        self.minutes_view.clear()
        self._show_page(self.PAGE_SETUP)

    # -------------------------------------------------------------- export
    def _collect_entries_for_export(self) -> list[dict]:
        entries = list(self._transcript_entries)
        if self._current_orig_buf.strip() or self._current_trans_buf.strip():
            now = datetime.now()
            offset = (
                (now - self._session_start_time).total_seconds()
                if self._session_start_time else 0.0
            )
            entries.append({
                "time_str": now.strftime("%H:%M:%S"),
                "offset_sec": max(0.0, offset),
                "original": self._current_orig_buf.strip(),
                "translated": self._current_trans_buf.strip(),
            })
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
                    if idx < len(entries)
                    and entries[idx]["offset_sec"] > start_sec
                    else start_sec + 3.0
                )
                lines = [str(idx),
                         f"{self._fmt_srt_time(start_sec)} --> "
                         f"{self._fmt_srt_time(end_sec)}"]
                if entry["original"]:
                    lines.append(entry["original"])
                if entry["translated"]:
                    lines.append(entry["translated"])
                blocks.append("\n".join(lines))
            return "\n\n".join(blocks) + "\n"
        start_str = (
            self._session_start_time.strftime("%Y-%m-%d %H:%M:%S")
            if self._session_start_time
            else datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        )
        if ext == ".txt":
            blocks = [f"{tr(lang, 'md_time')}: {start_str}"]
            for entry in entries:
                lines = [f"[{entry['time_str']}]"]
                if entry["original"]:
                    lines.append(f"{tr(lang, 'md_orig')}: {entry['original']}")
                if entry["translated"]:
                    lines.append(f"{tr(lang, 'md_trans')}: {entry['translated']}")
                blocks.append("\n".join(lines))
            return "\n\n".join(blocks) + "\n"
        header = (
            f"{tr(lang, 'md_title')}\n\n"
            f"- {tr(lang, 'md_time')}: {start_str}\n"
            f"- {tr(lang, 'md_target_lang')}: {self.lang_combo.currentText()}\n"
            f"- Provider: {PROVIDER_NAME_MAP.get(self.provider, self.provider)}"
            f" ({self.model})\n"
            f"- {tr(lang, 'md_total_lines')}: {len(entries)}\n\n---\n\n"
        )
        blocks = []
        for entry in entries:
            lines = [f"### [{entry['time_str']}]"]
            if entry["original"]:
                lines.append(f"- **{tr(lang, 'md_orig')}**: {entry['original']}")
            if entry["translated"]:
                lines.append(
                    f"- **{tr(lang, 'md_trans')}**: {entry['translated']}")
            blocks.append("\n".join(lines))
        return header + "\n\n".join(blocks) + "\n"

    def _export_stamp(self) -> str:
        dt = self._session_start_time or datetime.now()
        return dt.strftime("%Y%m%d_%H%M%S")

    @staticmethod
    def _ensure_timestamp_path(path: Path, stamp: str) -> Path:
        """Ensure every exported filename includes a YYYYMMDD_HHMMSS date+time stamp."""
        if re.search(r"\d{8}[_-]\d{4,6}", path.stem):
            return path
        return path.with_name(f"{path.stem}_{stamp}{path.suffix}")

    def _export_transcript(self) -> None:
        lang = self.ui_lang
        entries = self._collect_entries_for_export()
        if not entries:
            QMessageBox.information(
                self, tr(lang, "no_transcript_title"),
                tr(lang, "no_transcript_msg"))
            return
        TRANSCRIPTS_DIR.mkdir(parents=True, exist_ok=True)
        stamp = self._export_stamp()
        default_name = TRANSCRIPTS_DIR / f"transcript_{stamp}.md"
        file_path, selected_filter = QFileDialog.getSaveFileName(
            self, tr(lang, "export_dialog_title"), str(default_name),
            tr(lang, "export_filters"))
        if not file_path:
            return
        path = Path(file_path)
        ext = path.suffix.lower()
        if ext not in {".md", ".txt", ".srt"}:
            ext = (".srt" if ".srt" in selected_filter
                   else ".txt" if ".txt" in selected_filter else ".md")
            path = path.with_suffix(ext)
        path = self._ensure_timestamp_path(path, stamp)
        try:
            path.write_text(self._format_export_content(entries, ext),
                            encoding="utf-8")
        except Exception as exc:
            log_crash("export_transcript error", exc, tuple(self.api_keys.values()))
            self._show_warning(
                tr(lang, "warn_export_error_title"),
                tr(lang, "warn_export_error_msg", err=exc),
                cooldown_sec=0.0,
            )
            return
        self.results_status.setText(
            tr(lang, "status_exported", filename=path.name))

    def _export_minutes(self) -> None:
        lang = self.ui_lang
        outputs = self._last_outputs
        if outputs is None or outputs.summary_path is None:
            QMessageBox.information(
                self, tr(lang, "export_minutes_title"),
                tr(lang, "no_minutes_msg"))
            return
        stamp = self._export_stamp()
        default_path = outputs.summary_path.parent / f"minutes_{stamp}.md"
        file_path, selected_filter = QFileDialog.getSaveFileName(
            self, tr(lang, "export_minutes_title"),
            str(default_path),
            "Markdown (*.md);;Plain Text (*.txt)")
        if not file_path:
            return
        dest = Path(file_path)
        if dest.suffix.lower() not in {".md", ".txt"}:
            dest = dest.with_suffix(".txt" if ".txt" in selected_filter else ".md")
        dest = self._ensure_timestamp_path(dest, stamp)
        try:
            content = outputs.summary_path.read_text(encoding="utf-8")
            dt_str = (self._session_start_time or datetime.now()).strftime("%Y-%m-%d %H:%M:%S")
            if dt_str not in content:
                stamp_line = f"- {tr(lang, 'md_time')}: {dt_str}"
                lines = content.splitlines()
                if lines and lines[0].startswith("#"):
                    lines.insert(1, "")
                    lines.insert(2, stamp_line)
                    content = "\n".join(lines) + "\n"
                else:
                    content = f"{stamp_line}\n\n{content}"
            dest.write_text(content, encoding="utf-8")
        except Exception as exc:
            log_crash("export_minutes error", exc, tuple(self.api_keys.values()))
            self._show_warning(
                tr(lang, "warn_export_error_title"),
                tr(lang, "warn_export_error_msg", err=exc),
                cooldown_sec=0.0,
            )
            return
        self.results_status.setText(
            tr(lang, "status_exported", filename=dest.name))

    def _export_audio(self) -> None:
        lang = self.ui_lang
        outputs = self._last_outputs
        if outputs is None or not outputs.audio_paths:
            QMessageBox.information(
                self, tr(lang, "export_audio_title"),
                tr(lang, "no_audio_msg"))
            return
        dest = QFileDialog.getExistingDirectory(
            self, tr(lang, "export_audio_title"), str(outputs.directory))
        if not dest:
            return
        stamp = self._export_stamp()
        dest_dir = Path(dest)
        copied: list[Path] = []
        try:
            dest_dir.mkdir(parents=True, exist_ok=True)
            for track, src in outputs.audio_paths.items():
                src_path = Path(src)
                if not src_path.exists():
                    continue
                suffix = "" if track == "mixed" else f"_{track}"
                dst_path = dest_dir / f"audio_{stamp}{suffix}{src_path.suffix}"
                if src_path.resolve() != dst_path.resolve():
                    shutil.copy2(src_path, dst_path)
                copied.append(dst_path)
        except Exception as exc:
            log_crash("export_audio error", exc, tuple(self.api_keys.values()))
            self._show_warning(
                tr(lang, "warn_export_error_title"),
                tr(lang, "warn_export_error_msg", err=exc),
                cooldown_sec=0.0,
            )
            return
        self.results_status.setText(tr(
            lang, "status_saved",
            folder=dest if copied else str(outputs.directory)))

    # -------------------------------------------------------------- window
    def _edges_at(self, pos: QPoint) -> str:
        if self.isMaximized():
            return ""
        m = self._RESIZE_MARGIN
        edges = ""
        if pos.y() <= m:
            edges += "T"
        elif pos.y() >= self.height() - m:
            edges += "B"
        if pos.x() <= m:
            edges += "L"
        elif pos.x() >= self.width() - m:
            edges += "R"
        return edges

    def eventFilter(self, obj, event) -> bool:
        if obj is self.container and event.type() == QEvent.Type.MouseMove:
            if not self._resize_edges and not self._drag_pos:
                pos = self.mapFromGlobal(QCursor.pos())
                self._update_cursor_for_edges(self._edges_at(pos))
        elif obj is self.container and event.type() == QEvent.Type.Leave:
            if not self._resize_edges:
                self.setCursor(Qt.CursorShape.ArrowCursor)
        return super().eventFilter(obj, event)

    def _update_cursor_for_edges(self, edges: str) -> None:
        if edges in ("TL", "BR"):
            self.setCursor(Qt.CursorShape.SizeFDiagCursor)
        elif edges in ("TR", "BL"):
            self.setCursor(Qt.CursorShape.SizeBDiagCursor)
        elif edges in ("L", "R"):
            self.setCursor(Qt.CursorShape.SizeHorCursor)
        elif edges in ("T", "B"):
            self.setCursor(Qt.CursorShape.SizeVerCursor)
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and not self.isMaximized():
            pos = event.position().toPoint()
            edges = self._edges_at(pos)
            if edges:
                self._resize_edges = edges
                self._resize_origin_pos = event.globalPosition().toPoint()
                self._resize_origin_geom = QRect(self.geometry())
                self._drag_pos = None
                event.accept()
                return
            self._resize_edges = ""
            self._drag_pos = (
                event.globalPosition().toPoint()
                - self.frameGeometry().topLeft())
            event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._resize_edges and self._resize_origin_pos and self._resize_origin_geom:
            delta = event.globalPosition().toPoint() - self._resize_origin_pos
            g = QRect(self._resize_origin_geom)
            min_w, min_h = self.minimumWidth(), self.minimumHeight()
            if "L" in self._resize_edges:
                new_left = min(g.right() - min_w + 1, g.left() + delta.x())
                g.setLeft(new_left)
            if "R" in self._resize_edges:
                g.setWidth(max(min_w, g.width() + delta.x()))
            if "T" in self._resize_edges:
                new_top = min(g.bottom() - min_h + 1, g.top() + delta.y())
                g.setTop(new_top)
            if "B" in self._resize_edges:
                g.setHeight(max(min_h, g.height() + delta.y()))
            self.setGeometry(g)
            event.accept()
            return
        if (
            self._drag_pos is not None
            and not self.isMaximized()
            and event.buttons() & Qt.MouseButton.LeftButton
        ):
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()
            return
        if not event.buttons():
            self._update_cursor_for_edges(self._edges_at(event.position().toPoint()))

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._drag_pos = None
        self._resize_edges = ""
        self._resize_origin_pos = None
        self._resize_origin_geom = None
        event.accept()

    def closeEvent(self, event) -> None:
        if (
            event.spontaneous()
            and self.pages.currentIndex() in (self.PAGE_MINI, self.PAGE_RESULTS)
        ):
            event.ignore()
            self._close_subpage_to_setup()
            return
        self._stop_translation(finalize=False)
        super().closeEvent(event)
