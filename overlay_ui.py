"""Floating always-on-top translucent bilingual subtitle overlay using PySide6."""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv, set_key
from PySide6.QtCore import Qt, Signal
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
from gemini_translator import DEFAULT_MODEL, LANGUAGE_OPTIONS, MODEL_OPTIONS, GeminiLiveTranslator


BASE_DIR = Path(__file__).resolve().parent
ENV_PATH = BASE_DIR / ".env"
TRANSCRIPTS_DIR = BASE_DIR / "transcripts"


class SettingsDialog(QDialog):
    """Settings modal for API key, audio loopback source, glossary, and font size."""

    def __init__(
        self,
        parent: QWidget,
        api_key: str,
        model: str,
        glossary: str,
        selected_device_index: int | None,
        font_size: int,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("設定 — 即時會議翻譯字幕")
        self.setWindowFlags(self.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
        self.setMinimumWidth(460)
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
        form = QFormLayout()

        self.api_key_input = QLineEdit(api_key)
        self.api_key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_key_input.setPlaceholderText("AIza...")
        form.addRow("Gemini API Key:", self.api_key_input)

        self.model_combo = QComboBox()
        selected_model_row = 0
        for idx, (model_id, label, _, _) in enumerate(MODEL_OPTIONS):
            self.model_combo.addItem(label, model_id)
            if model_id == model:
                selected_model_row = idx
        self.model_combo.setCurrentIndex(selected_model_row)
        form.addRow("Gemini 模型:", self.model_combo)

        self.device_combo = QComboBox()
        self.device_combo.addItem("自動偵測系統預設輸出 (Recommended)", None)
        devices: list[LoopbackDevice] = list_loopback_devices()
        selected_row = 0
        for idx, dev in enumerate(devices, start=1):
            label = f"{dev.name}" + (" [預設]" if dev.is_default else "")
            self.device_combo.addItem(label, dev.index)
            if selected_device_index is not None and dev.index == selected_device_index:
                selected_row = idx
        self.device_combo.setCurrentIndex(selected_row)
        form.addRow("擷取音訊來源:", self.device_combo)

        self.font_spin = QSpinBox()
        self.font_spin.setRange(12, 36)
        self.font_spin.setValue(font_size)
        form.addRow("字幕字體大小:", self.font_spin)

        self.glossary_input = QPlainTextEdit(glossary)
        self.glossary_input.setPlaceholderText(
            "選填：輸入專有名詞、公司縮寫或人名對照，可大幅提升翻譯準確率\n"
            "例如：\nLatency = 延遲\nOKR = 目標與關鍵結果"
        )
        self.glossary_input.setMaximumHeight(95)
        form.addRow("領域詞彙表 (Glossary):", self.glossary_input)

        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)


class SubtitleOverlayWindow(QWidget):
    """Frameless, draggable, always-on-top live subtitle window with transcript export."""

    sig_original = Signal(str)
    sig_translated = Signal(str)
    sig_turn_complete = Signal()
    sig_status = Signal(str)
    sig_error = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        load_dotenv(ENV_PATH)

        self.api_key: str = os.getenv("GEMINI_API_KEY", "").strip()
        self.model: str = DEFAULT_MODEL
        self.glossary: str = ""
        self.device_index: int | None = None
        self.font_size: int = 18

        self._translator: GeminiLiveTranslator | None = None
        self._is_running = False
        self._drag_pos = None

        self._current_orig_buf = ""
        self._current_trans_buf = ""
        self._history_html: list[str] = []
        self._transcript_entries: list[dict] = []
        self._session_start_time: datetime | None = None
        self._autosave_path: Path | None = None

        self._init_ui()
        self._connect_signals()

    def _init_ui(self) -> None:
        self.setWindowTitle("即時翻譯字幕 (Live Meeting Translator)")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Window
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.resize(800, 240)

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

        title = QLabel("🎙️ 即時翻譯字幕")
        title.setStyleSheet("color: #9aa4b8; font-size: 12px; font-weight: 600;")
        top_bar.addWidget(title)

        self.lang_combo = QComboBox()
        for label, prompt_name, lang_code in LANGUAGE_OPTIONS:
            self.lang_combo.addItem(label, (prompt_name, lang_code))
        top_bar.addWidget(self.lang_combo)

        self.toggle_btn = QPushButton("▶ 開始翻譯")
        self.toggle_btn.setStyleSheet(
            "background-color: #1f8b4c; color: white; border: none; font-weight: 600;"
        )
        top_bar.addWidget(self.toggle_btn)

        top_bar.addStretch()

        self.export_btn = QPushButton("💾 匯出紀錄")
        self.export_btn.setToolTip("將逐字稿與翻譯紀錄存檔為 Markdown / TXT / SRT")
        top_bar.addWidget(self.export_btn)

        self.clear_btn = QPushButton("清除")
        top_bar.addWidget(self.clear_btn)

        self.settings_btn = QPushButton("⚙ 設定")
        top_bar.addWidget(self.settings_btn)

        self.min_btn = QPushButton("—")
        self.min_btn.setFixedWidth(28)
        self.min_btn.setToolTip("縮小至工作列")
        top_bar.addWidget(self.min_btn)

        self.max_btn = QPushButton("□")
        self.max_btn.setFixedWidth(28)
        self.max_btn.setToolTip("放大 / 還原視窗")
        top_bar.addWidget(self.max_btn)

        self.close_btn = QPushButton("✕")
        self.close_btn.setFixedWidth(28)
        self.close_btn.setToolTip("關閉程式")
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
        self.subtitle_view.setHtml(
            "<div style='color:#8e96a8; font-size:14px;'>"
            "點擊「▶ 開始翻譯」即可擷取 Zoom / Teams / 瀏覽器等任何系統音訊並即時顯示翻譯字幕。"
            "</div>"
        )
        main_layout.addWidget(self.subtitle_view)

        # Bottom status + resize grip
        bottom_bar = QHBoxLayout()
        self.status_label = QLabel(
            "就緒" + ("" if self.api_key else "（請先至 ⚙ 設定 輸入 GEMINI_API_KEY）")
        )
        self.status_label.setStyleSheet("color: #8e96a8; font-size: 11px;")
        bottom_bar.addWidget(self.status_label)
        bottom_bar.addStretch()
        grip = QSizeGrip(self.container)
        grip.setFixedSize(14, 14)
        bottom_bar.addWidget(grip)
        main_layout.addLayout(bottom_bar)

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
        header = (
            f"# 會議即時翻譯逐字稿\n\n"
            f"- 開始時間：{now.strftime('%Y-%m-%d %H:%M:%S')}\n"
            f"- 目標語言：{target_lang_label}\n\n---\n\n"
        )
        self._autosave_path.write_text(header, encoding="utf-8")

    def _append_autosave(self, entry: dict) -> None:
        if not self._autosave_path:
            return
        lines = [f"### [{entry['time_str']}]\n"]
        if entry["original"]:
            lines.append(f"- **原文**：{entry['original']}\n")
        if entry["translated"]:
            lines.append(f"- **翻譯**：{entry['translated']}\n")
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
        self._translator = GeminiLiveTranslator(
            api_key=self.api_key,
            target_language=target_lang,
            target_language_code=target_lang_code,
            glossary=self.glossary,
            device_index=self.device_index,
            model=self.model,
            on_original=self.sig_original.emit,
            on_translated=self.sig_translated.emit,
            on_turn_complete=self.sig_turn_complete.emit,
            on_status=self.sig_status.emit,
            on_error=self.sig_error.emit,
        )
        self._translator.start()
        self._is_running = True
        self.toggle_btn.setText("⏹ 停止")
        self.toggle_btn.setStyleSheet(
            "background-color: #c93b3b; color: white; border: none; font-weight: 600;"
        )

    def _stop_translation(self) -> None:
        self._flush_current_turn()
        if self._translator:
            self._translator.stop()
            self._translator = None
        self._is_running = False
        self.toggle_btn.setText("▶ 開始翻譯")
        self.toggle_btn.setStyleSheet(
            "background-color: #1f8b4c; color: white; border: none; font-weight: 600;"
        )
        self.status_label.setText("已停止")

    def _on_language_changed(self) -> None:
        if self._is_running:
            self._stop_translation()
            self._start_translation()

    def _clear_subtitles(self) -> None:
        self._history_html.clear()
        self._transcript_entries.clear()
        self._current_orig_buf = ""
        self._current_trans_buf = ""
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
                    lines.append(f"原文: {entry['original']}")
                if entry["translated"]:
                    lines.append(f"翻譯: {entry['translated']}")
                blocks.append("\n".join(lines))
            return "\n\n".join(blocks) + "\n"

        # Default: Markdown (.md)
        start_str = (
            self._session_start_time.strftime("%Y-%m-%d %H:%M:%S")
            if self._session_start_time
            else datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        )
        header = (
            f"# 會議即時翻譯逐字稿\n\n"
            f"- 紀錄時間：{start_str}\n"
            f"- 目標語言：{self.lang_combo.currentText()}\n"
            f"- 總句數：{len(entries)}\n\n---\n\n"
        )
        blocks = []
        for entry in entries:
            lines = [f"### [{entry['time_str']}]"]
            if entry["original"]:
                lines.append(f"- **原文**：{entry['original']}")
            if entry["translated"]:
                lines.append(f"- **翻譯**：{entry['translated']}")
            blocks.append("\n".join(lines))
        return header + "\n\n".join(blocks) + "\n"

    def _export_transcript(self) -> None:
        entries = self._collect_entries_for_export()
        if not entries:
            msg = QMessageBox(self)
            msg.setWindowFlags(msg.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
            msg.setIcon(QMessageBox.Icon.Information)
            msg.setWindowTitle("尚無逐字稿內容")
            msg.setText("目前沒有可匯出的逐字稿紀錄，請先開始翻譯並擷取語音。")
            msg.exec()
            return

        TRANSCRIPTS_DIR.mkdir(parents=True, exist_ok=True)
        default_name = TRANSCRIPTS_DIR / f"transcript_{datetime.now().strftime('%Y%m%d_%H%M%S')}.md"
        file_path, selected_filter = QFileDialog.getSaveFileName(
            self,
            "匯出逐字稿與翻譯紀錄",
            str(default_name),
            "Markdown 逐字稿 (*.md);;純文字 (*.txt);;SRT 字幕檔 (*.srt)",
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
        self.status_label.setText(f"已匯出逐字稿至：{path.name}")

    def _open_settings(self) -> None:
        dlg = SettingsDialog(
            self,
            api_key=self.api_key,
            model=self.model,
            glossary=self.glossary,
            selected_device_index=self.device_index,
            font_size=self.font_size,
        )
        if dlg.exec() == QDialog.DialogCode.Accepted:
            new_key = dlg.api_key_input.text().strip()
            self.model = dlg.model_combo.currentData()
            self.glossary = dlg.glossary_input.toPlainText().strip()
            self.device_index = dlg.device_combo.currentData()
            self.font_size = dlg.font_spin.value()
            self.subtitle_view.setFont(QFont("Microsoft JhengHei UI", self.font_size))

            if new_key and new_key != self.api_key:
                self.api_key = new_key
                try:
                    if not ENV_PATH.exists():
                        ENV_PATH.touch()
                    set_key(str(ENV_PATH), "GEMINI_API_KEY", new_key)
                except Exception as exc:
                    QMessageBox.warning(self, "儲存失敗", f"無法寫入 .env：{exc}")

            if self._is_running:
                self._stop_translation()
                self._start_translation()
            elif self.api_key:
                self.status_label.setText(f"就緒 | 模型：{self.model}")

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
        parts = ["<div style='margin-bottom:10px; padding-bottom:6px; border-bottom:1px solid rgba(255,255,255,0.08);'>"]
        if orig.strip():
            parts.append(
                f"<div style='color:#7dd3fc; font-size:{orig_sz}px; line-height:1.35;'>"
                f"<span style='color:#38bdf8; font-weight:700;'>[原文]</span> {self._escape(orig.strip())}</div>"
            )
        if trans.strip():
            parts.append(
                f"<div style='color:#fde047; font-size:{trans_sz}px; font-weight:700; line-height:1.4; margin-top:2px;'>"
                f"<span style='color:#facc15;'>[譯文]</span> {self._escape(trans.strip())}</div>"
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

    def _handle_original(self, text: str) -> None:
        self._current_orig_buf += text
        self._render_subtitles()

    def _handle_translated(self, text: str) -> None:
        self._current_trans_buf += text
        self._render_subtitles()

    def _flush_current_turn(self) -> None:
        orig = self._current_orig_buf.strip()
        trans = self._current_trans_buf.strip()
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
