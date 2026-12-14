"""Floating always-on-top translucent bilingual subtitle overlay using PySide6."""

from __future__ import annotations

import os
import sys
import time
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv, set_key
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSizeGrip,
    QSpinBox,
    QStyle,
    QStyleOption,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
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
from usage_tracker import (
    SUPPORTED_CURRENCIES,
    VALID_CURRENCIES,
    UsageTracker,
    format_currency,
    format_token_count,
)


BASE_DIR = (
    Path(sys.executable).resolve().parent
    if getattr(sys, "frozen", False)
    else Path(__file__).resolve().parent
)
ENV_PATH = BASE_DIR / ".env"
TRANSCRIPTS_DIR = BASE_DIR / "transcripts"
USAGE_STATS_PATH = BASE_DIR / "usage_stats.json"
DEFAULT_THEME = "neon-noir"
VALID_THEMES = {"dark", "light", "neon-noir"}
DEFAULT_CURRENCY = "TWD"


def _paint_neon_noir_chassis(
    p: QPainter,
    width: int,
    height: int,
    radius: float = 10.0,
    bracket_len: float = 16.0,
    margin: float = 3.0,
    fill_void: bool = False,
    glass_alpha: int = 238,
) -> None:
    """Paint Concept A (Neon Noir) obsidian glass HUD frame with dual-color brackets."""
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    w, h = float(width), float(height)
    if fill_void:
        p.fillRect(0, 0, width, height, QColor("#04060c"))

    rect = QRectF(margin, margin, max(1.0, w - 2 * margin), max(1.0, h - 2 * margin))
    path = QPainterPath()
    path.addRoundedRect(rect, radius, radius)

    # 1. Outer soft neon aura halo
    for spread, alpha in ((2.2, 28), (1.1, 54)):
        glow_rect = rect.adjusted(-spread, -spread, spread, spread)
        glow_path = QPainterPath()
        glow_path.addRoundedRect(glow_rect, radius + spread, radius + spread)
        grad_glow = QLinearGradient(0, 0, w, h)
        grad_glow.setColorAt(0.0, QColor(0, 240, 255, alpha))
        grad_glow.setColorAt(0.55, QColor(124, 58, 237, int(alpha * 0.6)))
        grad_glow.setColorAt(1.0, QColor(255, 42, 133, alpha))
        p.setPen(QPen(QBrush(grad_glow), 1.4))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(glow_path)

    # 2. Deep midnight obsidian glass gradient + ambient cyan/magenta bloom + micro-scanlines
    p.save()
    p.setClipPath(path)

    base_grad = QLinearGradient(0, 0, w, h)
    base_grad.setColorAt(0.0, QColor(8, 11, 20, glass_alpha))
    base_grad.setColorAt(0.5, QColor(7, 9, 15, glass_alpha))
    base_grad.setColorAt(1.0, QColor(12, 9, 22, glass_alpha))
    p.fillPath(path, base_grad)

    cyan_bloom = QRadialGradient(QPointF(w * 0.14, h * 0.08), max(1.0, w * 0.45))
    cyan_bloom.setColorAt(0.0, QColor(0, 240, 255, 25))
    cyan_bloom.setColorAt(0.55, QColor(0, 240, 255, 7))
    cyan_bloom.setColorAt(1.0, QColor(0, 240, 255, 0))
    p.fillRect(rect, cyan_bloom)

    mag_bloom = QRadialGradient(QPointF(w * 0.88, h * 0.92), max(1.0, w * 0.42))
    mag_bloom.setColorAt(0.0, QColor(255, 42, 133, 22))
    mag_bloom.setColorAt(0.55, QColor(255, 42, 133, 6))
    mag_bloom.setColorAt(1.0, QColor(255, 42, 133, 0))
    p.fillRect(rect, mag_bloom)

    p.setPen(QPen(QColor(0, 240, 255, 7), 1.0))
    y = int(margin) + 2
    y_end = int(h - margin)
    x_left, x_right = int(margin), int(w - margin)
    while y < y_end:
        p.drawLine(x_left, y, x_right, y)
        y += 3

    # Top glowing cyan -> yellow -> magenta energy strip
    strip_w = min(220.0, w * 0.28)
    strip_x = (w - strip_w) / 2.0
    strip_grad = QLinearGradient(strip_x, margin, strip_x + strip_w, margin)
    strip_grad.setColorAt(0.0, QColor(0, 240, 255, 0))
    strip_grad.setColorAt(0.25, QColor(0, 240, 255, 235))
    strip_grad.setColorAt(0.5, QColor(252, 238, 10, 215))
    strip_grad.setColorAt(0.75, QColor(255, 42, 133, 235))
    strip_grad.setColorAt(1.0, QColor(255, 42, 133, 0))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QBrush(strip_grad))
    p.drawRect(QRectF(strip_x, margin, strip_w, 2.0))

    p.restore()

    # 3. Crisp neon hairline border
    border_grad = QLinearGradient(0, 0, w, h)
    border_grad.setColorAt(0.0, QColor(0, 240, 255, 215))
    border_grad.setColorAt(0.45, QColor(0, 240, 255, 75))
    border_grad.setColorAt(0.7, QColor(168, 85, 247, 90))
    border_grad.setColorAt(1.0, QColor(255, 42, 133, 200))
    p.setPen(QPen(QBrush(border_grad), 1.25))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(path)

    # 4. Dual-color L-shaped HUD corner brackets
    o = margin + 0.5
    x0, y0 = o, o
    x1, y1 = w - o, h - o

    cyan_pen = QPen(QColor("#00f0ff"), 2.2)
    cyan_pen.setCapStyle(Qt.PenCapStyle.SquareCap)
    p.setPen(cyan_pen)
    p.drawLine(QPointF(x0 + 2, y0), QPointF(x0 + bracket_len, y0))
    p.drawLine(QPointF(x0, y0 + 2), QPointF(x0, y0 + bracket_len))
    p.drawLine(QPointF(x1 - bracket_len, y1), QPointF(x1 - 2, y1))
    p.drawLine(QPointF(x1, y1 - bracket_len), QPointF(x1, y1 - 2))

    mag_pen = QPen(QColor("#ff2a85"), 2.2)
    mag_pen.setCapStyle(Qt.PenCapStyle.SquareCap)
    p.setPen(mag_pen)
    p.drawLine(QPointF(x1 - bracket_len, y0), QPointF(x1 - 2, y0))
    p.drawLine(QPointF(x1, y0 + 2), QPointF(x1, y0 + bracket_len))
    p.drawLine(QPointF(x0 + 2, y1), QPointF(x0 + bracket_len, y1))
    p.drawLine(QPointF(x0, y1 - bracket_len), QPointF(x0, y1 - 2))


class ThemedContainerWidget(QWidget):
    """Overlay container that renders native QSS in dark/light and QPainter HUD in neon-noir."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._neon_noir = False

    def set_neon_noir(self, enabled: bool) -> None:
        if self._neon_noir != enabled:
            self._neon_noir = enabled
            self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        if not self._neon_noir:
            opt = QStyleOption()
            opt.initFrom(self)
            p = QPainter(self)
            self.style().drawPrimitive(QStyle.PrimitiveElement.PE_Widget, opt, p, self)
            p.end()
            return
        p = QPainter(self)
        _paint_neon_noir_chassis(
            p,
            self.width(),
            self.height(),
            radius=10.0,
            bracket_len=16.0,
            margin=3.0,
            fill_void=False,
            glass_alpha=238,
        )
        p.end()


class NeonDividerWidget(QWidget):
    """1px neon gradient hairline divider (shown only in neon-noir theme)."""

    def __init__(self, reverse: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._reverse = reverse
        self.setFixedHeight(2)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        w = float(self.width())
        grad = QLinearGradient(0, 0, w, 0)
        if not self._reverse:
            grad.setColorAt(0.0, QColor(0, 240, 255, 225))
            grad.setColorAt(0.35, QColor(0, 240, 255, 85))
            grad.setColorAt(0.75, QColor(255, 42, 133, 95))
            grad.setColorAt(1.0, QColor(255, 42, 133, 210))
        else:
            grad.setColorAt(0.0, QColor(0, 240, 255, 120))
            grad.setColorAt(0.5, QColor(0, 240, 255, 45))
            grad.setColorAt(1.0, QColor(255, 42, 133, 125))
        p.fillRect(0, 0, self.width(), 1, grad)
        p.end()


class ThemedComboBox(QComboBox):
    """QComboBox with native painting in dark/light and crisp cyan vector chevron in neon-noir."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._neon_noir = False

    def set_neon_noir(self, enabled: bool) -> None:
        if self._neon_noir != enabled:
            self._neon_noir = enabled
            self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        super().paintEvent(event)
        if not self._neon_noir:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        cx = self.width() - 11.0
        cy = self.height() / 2.0 + 1.0
        tri = QPolygonF(
            [
                QPointF(cx - 4.0, cy - 2.5),
                QPointF(cx + 4.0, cy - 2.5),
                QPointF(cx, cy + 2.8),
            ]
        )
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#00f0ff"))
        p.drawPolygon(tri)
        p.end()


class ThemedSpinBox(QSpinBox):
    """QSpinBox with native painting in dark/light and crisp cyan vector up/down arrows in neon-noir."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._neon_noir = False

    def set_neon_noir(self, enabled: bool) -> None:
        if self._neon_noir != enabled:
            self._neon_noir = enabled
            self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        super().paintEvent(event)
        if not self._neon_noir:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        btn_w = 18.0
        cx = self.width() - btn_w / 2.0 - 1.0
        mid_y = self.height() / 2.0

        # Subtle horizontal split between up and down spin buttons
        p.setPen(QPen(QColor(0, 240, 255, 70), 1.0))
        p.drawLine(QPointF(self.width() - btn_w - 1.0, mid_y), QPointF(self.width() - 2.0, mid_y))

        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#00f0ff"))
        up_cy = mid_y / 2.0 + 0.5
        up_tri = QPolygonF(
            [
                QPointF(cx - 3.5, up_cy + 2.0),
                QPointF(cx + 3.5, up_cy + 2.0),
                QPointF(cx, up_cy - 2.2),
            ]
        )
        p.drawPolygon(up_tri)

        dn_cy = mid_y + (self.height() - mid_y) / 2.0 - 0.5
        dn_tri = QPolygonF(
            [
                QPointF(cx - 3.5, dn_cy - 2.0),
                QPointF(cx + 3.5, dn_cy - 2.0),
                QPointF(cx, dn_cy + 2.2),
            ]
        )
        p.drawPolygon(dn_tri)
        p.end()


class ThemedSizeGrip(QSizeGrip):
    """QSizeGrip with native painting in dark/light and cyan/yellow diagonal grip in neon-noir."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._neon_noir = False
        self.setFixedSize(14, 14)

    def set_neon_noir(self, enabled: bool) -> None:
        if self._neon_noir != enabled:
            self._neon_noir = enabled
            self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        if not self._neon_noir:
            super().paintEvent(event)
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setPen(QPen(QColor(0, 240, 255, 195), 1.4))
        p.drawLine(12, 4, 4, 12)
        p.drawLine(12, 8, 8, 12)
        p.setPen(QPen(QColor("#fcee0a"), 1.6))
        p.drawLine(12, 11, 11, 12)
        p.end()


def _dialog_stylesheet(theme: str) -> str:
    if theme == "neon-noir":
        return """
            QDialog {
                background-color: #04060c;
                color: #e6f7ff;
                font-family: 'Microsoft JhengHei UI', 'Segoe UI';
            }
            QLabel { color: #cde6f8; background: transparent; }
            QTabWidget::pane {
                border: 1px solid rgba(0, 240, 255, 85);
                border-radius: 7px;
                background-color: rgba(8, 12, 24, 228);
                padding: 4px;
                top: -1px;
            }
            QTabBar::tab {
                background-color: rgba(13, 20, 38, 210);
                color: #7b93b2;
                border: 1px solid rgba(0, 240, 255, 45);
                border-bottom: none;
                border-top-left-radius: 6px;
                border-top-right-radius: 6px;
                padding: 7px 16px;
                margin-right: 5px;
                font-size: 12px;
                font-weight: 600;
            }
            QTabBar::tab:selected {
                background-color: rgba(11, 20, 40, 245);
                color: #00f0ff;
                border: 1px solid rgba(0, 240, 255, 180);
                border-top: 2px solid #00f0ff;
                border-bottom: 1px solid #080c18;
                font-weight: 700;
            }
            QLineEdit, QPlainTextEdit, QComboBox, QSpinBox {
                background-color: #0b1121;
                color: #e6f7ff;
                border: 1px solid rgba(0, 240, 255, 95);
                border-radius: 5px;
                padding: 5px 8px;
            }
            QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QSpinBox:focus {
                border: 1px solid #00f0ff;
            }
            QComboBox::drop-down {
                subcontrol-origin: padding;
                subcontrol-position: top right;
                width: 22px;
                border-left: 1px solid rgba(0, 240, 255, 55);
                background: transparent;
            }
            QComboBox::down-arrow {
                image: none;
                width: 0px;
                height: 0px;
            }
            QComboBox QAbstractItemView {
                background-color: #0b1121;
                color: #e6f7ff;
                border: 1px solid #00f0ff;
                selection-background-color: rgba(0, 240, 255, 65);
                selection-color: #ffffff;
            }
            QTableWidget {
                background-color: #070b16;
                alternate-background-color: #0b1122;
                color: #e6f7ff;
                gridline-color: rgba(0, 240, 255, 28);
                border: 1px solid rgba(0, 240, 255, 78);
                border-radius: 6px;
                selection-background-color: rgba(0, 240, 255, 36);
                selection-color: #ffffff;
                outline: 0;
            }
            QTableWidget::item { padding: 2px 4px; }
            QHeaderView::section {
                background-color: #0d162c;
                color: #00f0ff;
                padding: 6px 3px;
                border: none;
                border-right: 1px solid rgba(0, 240, 255, 24);
                border-bottom: 1.5px solid rgba(0, 240, 255, 135);
                font-size: 10.5px;
                font-weight: 700;
            }
            QFrame#statCard {
                background-color: rgba(10, 15, 28, 238);
                border: 1px solid rgba(0, 240, 255, 55);
                border-radius: 6px;
            }
            QPushButton {
                background-color: rgba(14, 22, 42, 230);
                color: #e0faff;
                border: 1px solid rgba(0, 240, 255, 95);
                border-radius: 5px;
                padding: 5px 13px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: rgba(0, 240, 255, 38);
                border: 1px solid #00f0ff;
                color: #ffffff;
            }
            QPushButton#cyanBtn {
                background-color: rgba(0, 240, 255, 24);
                color: #67e8f9;
                border: 1px solid #00f0ff;
            }
            QPushButton#cyanBtn:hover {
                background-color: rgba(0, 240, 255, 52);
                color: #ffffff;
            }
            QPushButton#dangerBtn {
                background-color: rgba(255, 42, 133, 30);
                color: #ff7eb6;
                border: 1px solid #ff2a85;
            }
            QPushButton#dangerBtn:hover {
                background-color: #ff2a85;
                color: #ffffff;
            }
            QPushButton#cancelBtn {
                background-color: rgba(18, 25, 44, 220);
                color: #9bb4cf;
                border: 1px solid rgba(148, 163, 184, 80);
            }
            QPushButton#cancelBtn:hover {
                border: 1px solid #00f0ff;
                color: #e6f7ff;
            }
            QPushButton#primaryCtaBtn {
                background-color: #fcee0a;
                color: #07090f;
                border: 1px solid #fff670;
                border-radius: 5px;
                font-weight: 800;
            }
            QPushButton#primaryCtaBtn:hover {
                background-color: #fff34d;
                color: #04060c;
            }
            QPushButton#iconBtn {
                padding: 3px 0px;
            }
            QSpinBox::up-button, QSpinBox::down-button {
                background-color: rgba(0, 240, 255, 22);
                border-left: 1px solid rgba(0, 240, 255, 70);
                width: 18px;
            }
            QSpinBox::up-button:hover, QSpinBox::down-button:hover {
                background-color: rgba(0, 240, 255, 55);
            }
            QSpinBox::up-arrow, QSpinBox::down-arrow {
                image: none;
                width: 0px;
                height: 0px;
            }
            QScrollBar:vertical {
                background: rgba(10, 16, 30, 150);
                width: 6px;
                border-radius: 3px;
            }
            QScrollBar::handle:vertical {
                background: rgba(0, 240, 255, 130);
                border-radius: 3px;
                min-height: 20px;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height: 0px;
            }
        """
    if theme == "light":
        return """
            QDialog { background-color: #f8fafc; color: #0f172a; }
            QLabel { color: #1e293b; }
            QTabWidget::pane {
                border: 1px solid #cbd5e1;
                border-radius: 8px;
                background-color: #ffffff;
                padding: 6px;
            }
            QTabBar::tab {
                background-color: #e2e8f0;
                color: #334155;
                padding: 6px 14px;
                border-top-left-radius: 6px;
                border-top-right-radius: 6px;
                margin-right: 4px;
            }
            QTabBar::tab:selected {
                background-color: #ffffff;
                color: #0f172a;
                font-weight: 600;
            }
            QLineEdit, QPlainTextEdit, QComboBox, QSpinBox {
                background-color: #ffffff;
                color: #0f172a;
                border: 1px solid #cbd5e1;
                border-radius: 6px;
                padding: 6px;
            }
            QComboBox QAbstractItemView {
                background-color: #ffffff;
                color: #0f172a;
                selection-background-color: #2563eb;
                selection-color: #ffffff;
            }
            QTableWidget {
                background-color: #ffffff;
                color: #0f172a;
                gridline-color: #e2e8f0;
                border: 1px solid #cbd5e1;
                border-radius: 6px;
            }
            QHeaderView::section {
                background-color: #f1f5f9;
                color: #334155;
                padding: 5px;
                border: none;
                border-bottom: 1px solid #cbd5e1;
                font-weight: 600;
            }
            QFrame#statCard {
                background-color: #f1f5f9;
                border: 1px solid #cbd5e1;
                border-radius: 8px;
            }
            QPushButton {
                background-color: #2563eb;
                color: white;
                border: none;
                border-radius: 6px;
                padding: 6px 14px;
            }
            QPushButton:hover { background-color: #1d4ed8; }
            QPushButton#dangerBtn { background-color: #dc2626; }
            QPushButton#dangerBtn:hover { background-color: #b91c1c; }
        """
    return """
        QDialog { background-color: #1e2028; color: #f0f2f5; }
        QLabel { color: #d8dce3; }
        QTabWidget::pane {
            border: 1px solid #353948;
            border-radius: 8px;
            background-color: #232630;
            padding: 6px;
        }
        QTabBar::tab {
            background-color: #2b2e3b;
            color: #9aa4b8;
            padding: 6px 14px;
            border-top-left-radius: 6px;
            border-top-right-radius: 6px;
            margin-right: 4px;
        }
        QTabBar::tab:selected {
            background-color: #353948;
            color: #ffffff;
            font-weight: 600;
        }
        QLineEdit, QPlainTextEdit, QComboBox, QSpinBox {
            background-color: #2b2e3b;
            color: #ffffff;
            border: 1px solid #3f4456;
            border-radius: 6px;
            padding: 6px;
        }
        QComboBox QAbstractItemView {
            background-color: #2b2e3b;
            color: #ffffff;
            selection-background-color: #3a7afe;
        }
        QTableWidget {
            background-color: #1e2028;
            color: #f0f2f5;
            gridline-color: #353948;
            border: 1px solid #3f4456;
            border-radius: 6px;
        }
        QHeaderView::section {
            background-color: #2b2e3b;
            color: #cbd5e1;
            padding: 5px;
            border: none;
            border-bottom: 1px solid #3f4456;
            font-weight: 600;
        }
        QFrame#statCard {
            background-color: #2b2e3b;
            border: 1px solid #3f4456;
            border-radius: 8px;
        }
        QPushButton {
            background-color: #3a7afe;
            color: white;
            border: none;
            border-radius: 6px;
            padding: 6px 14px;
        }
        QPushButton:hover { background-color: #4f88ff; }
        QPushButton#dangerBtn { background-color: #c93b3b; }
        QPushButton#dangerBtn:hover { background-color: #dc2626; }
    """


def _overlay_stylesheet(theme: str) -> str:
    if theme == "neon-noir":
        return """
            #container {
                background-color: transparent;
                border: none;
            }
            QPushButton {
                background-color: rgba(14, 22, 40, 225);
                color: #dff8ff;
                border: 1px solid rgba(0, 240, 255, 88);
                border-radius: 5px;
                padding: 3px 8px;
                font-family: 'Microsoft JhengHei UI', 'Segoe UI';
                font-size: 11.5px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: rgba(0, 240, 255, 38);
                border: 1px solid #00f0ff;
                color: #ffffff;
            }
            QPushButton#settingsBtn {
                border: 1px solid rgba(0, 240, 255, 145);
                color: #67e8f9;
            }
            QPushButton#winBtn {
                background-color: rgba(14, 22, 40, 195);
                color: #8fb6d9;
                border: 1px solid rgba(0, 240, 255, 58);
                border-radius: 4px;
                padding: 0px;
                font-size: 11px;
            }
            QPushButton#winBtn:hover {
                border: 1px solid #00f0ff;
                color: #ffffff;
            }
            QPushButton#closeBtn {
                background-color: rgba(255, 42, 133, 30);
                color: #ff6ea9;
                border: 1px solid rgba(255, 42, 133, 130);
                border-radius: 4px;
                padding: 0px;
                font-size: 11px;
            }
            QPushButton#closeBtn:hover {
                background-color: #ff2a85;
                color: #ffffff;
            }
            QComboBox {
                background-color: rgba(12, 19, 36, 238);
                color: #e0faff;
                border: 1px solid rgba(0, 240, 255, 130);
                border-radius: 5px;
                padding: 3px 22px 3px 8px;
                font-family: 'Microsoft JhengHei UI', 'Segoe UI';
                font-size: 11.5px;
                font-weight: 600;
            }
            QComboBox::drop-down {
                subcontrol-origin: padding;
                subcontrol-position: top right;
                width: 22px;
                border-left: 1px solid rgba(0, 240, 255, 55);
                background: transparent;
            }
            QComboBox::down-arrow {
                image: none;
                width: 0px;
                height: 0px;
            }
            QComboBox QAbstractItemView {
                background-color: #0b1121;
                color: #e6f7ff;
                border: 1px solid #00f0ff;
                selection-background-color: rgba(0, 240, 255, 65);
                selection-color: #ffffff;
            }
            QScrollBar:vertical {
                background: rgba(10, 16, 30, 140);
                width: 5px;
                border-radius: 2px;
            }
            QScrollBar::handle:vertical {
                background: rgba(0, 240, 255, 130);
                border-radius: 2px;
                min-height: 24px;
            }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
                height: 0px;
            }
        """
    if theme == "light":
        return """
            #container {
                background-color: rgba(248, 250, 252, 238);
                border: 1px solid rgba(15, 23, 42, 42);
                border-radius: 14px;
            }
            QPushButton {
                background-color: rgba(15, 23, 42, 16);
                color: #0f172a;
                border: 1px solid rgba(15, 23, 42, 28);
                border-radius: 6px;
                padding: 4px 10px;
                font-size: 12px;
            }
            QPushButton:hover {
                background-color: rgba(15, 23, 42, 32);
            }
            QComboBox {
                background-color: rgba(255, 255, 255, 210);
                color: #0f172a;
                border: 1px solid rgba(15, 23, 42, 32);
                border-radius: 6px;
                padding: 4px 8px;
                font-size: 12px;
            }
            QComboBox QAbstractItemView {
                background-color: #ffffff;
                color: #0f172a;
                selection-background-color: #2563eb;
                selection-color: #ffffff;
            }
        """
    return """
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


class SettingsDialog(QDialog):
    """Settings modal with General tab (language, theme, provider, model, audio, glossary) and Usage Dashboard tab."""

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
        theme: str = DEFAULT_THEME,
        usage_tracker: UsageTracker | None = None,
        cost_currency: str = DEFAULT_CURRENCY,
    ) -> None:
        super().__init__(parent)
        self._ui_lang = ui_lang
        self._theme = theme if theme in VALID_THEMES else DEFAULT_THEME
        self._cost_currency = (
            cost_currency if cost_currency in VALID_CURRENCIES else DEFAULT_CURRENCY
        )
        self._api_keys = dict(api_keys)
        self._current_provider = provider
        self._selected_source = selected_source
        self._usage_tracker = usage_tracker

        self.setWindowFlags(self.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)
        self.setMinimumWidth(660)
        self.setMinimumHeight(560)
        self.resize(680, 595)

        layout = QVBoxLayout(self)
        self._root_layout = layout

        # Optional Neon Noir HUD header strip (hidden in native dark/light themes)
        self._neon_header = QWidget()
        neon_hdr_layout = QHBoxLayout(self._neon_header)
        neon_hdr_layout.setContentsMargins(2, 2, 2, 2)
        neon_hdr_layout.setSpacing(8)
        self._neon_badge = QLabel("SYS // CONFIG")
        self._neon_badge.setStyleSheet(
            "background-color: rgba(0, 240, 255, 22); color: #00f0ff; "
            "border: 1px solid rgba(0, 240, 255, 125); border-radius: 3px; "
            "padding: 2px 7px; font-family: 'Cascadia Mono', 'Consolas'; "
            "font-size: 10px; font-weight: 700;"
        )
        neon_hdr_layout.addWidget(self._neon_badge)
        self._neon_header_title = QLabel()
        self._neon_header_title.setStyleSheet(
            "color: #ecfeff; font-family: 'Microsoft JhengHei UI', 'Segoe UI'; "
            "font-size: 14px; font-weight: 700; background: transparent; border: none;"
        )
        neon_hdr_layout.addWidget(self._neon_header_title)
        neon_hdr_layout.addStretch(1)
        self._neon_theme_chip = QLabel("THEME: NEON NOIR")
        self._neon_theme_chip.setStyleSheet(
            "color: #ff7eb6; font-family: 'Cascadia Mono', 'Consolas'; "
            "font-size: 10px; font-weight: 700; letter-spacing: 0.6px; "
            "background: rgba(255, 42, 133, 18); border: 1px solid rgba(255, 42, 133, 100); "
            "border-radius: 3px; padding: 2px 7px;"
        )
        neon_hdr_layout.addWidget(self._neon_theme_chip)
        layout.addWidget(self._neon_header)

        self._neon_divider = NeonDividerWidget(reverse=False)
        layout.addWidget(self._neon_divider)

        self.tabs = QTabWidget()
        layout.addWidget(self.tabs, 1)

        # --- Tab 1: General Settings ---
        general_tab = QWidget()
        general_layout = QVBoxLayout(general_tab)
        self.form = QFormLayout()

        # UI Language
        self.ui_lang_label = QLabel()
        self.ui_lang_combo = ThemedComboBox()
        for code, label in UI_LANGUAGES:
            self.ui_lang_combo.addItem(label, code)
        ui_idx = max(0, self.ui_lang_combo.findData(ui_lang))
        self.ui_lang_combo.setCurrentIndex(ui_idx)
        self.form.addRow(self.ui_lang_label, self.ui_lang_combo)

        # Theme (Dark / Light / Neon Noir)
        self.theme_label = QLabel()
        self.theme_combo = ThemedComboBox()
        self.theme_combo.addItem("", "dark")
        self.theme_combo.addItem("", "light")
        self.theme_combo.addItem("", "neon-noir")
        theme_idx = max(0, self.theme_combo.findData(self._theme))
        self.theme_combo.setCurrentIndex(theme_idx)
        self.form.addRow(self.theme_label, self.theme_combo)

        # AI Provider
        self.provider_label = QLabel()
        self.provider_combo = ThemedComboBox()
        for pid, pname, _ in PROVIDER_OPTIONS:
            self.provider_combo.addItem(pname, pid)
        prov_idx = max(0, self.provider_combo.findData(provider))
        self.provider_combo.setCurrentIndex(prov_idx)
        self.form.addRow(self.provider_label, self.provider_combo)

        # Model
        self.model_label = QLabel()
        self.model_combo = ThemedComboBox()
        self.form.addRow(self.model_label, self.model_combo)

        # API Key (per-provider)
        self.api_key_label = QLabel()
        self.api_key_input = QLineEdit()
        self.api_key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.form.addRow(self.api_key_label, self.api_key_input)

        # Provider hint note
        self.provider_note = QLabel()
        self.provider_note.setWordWrap(True)
        self.form.addRow("", self.provider_note)

        # Audio source (System Loopback + Process Loopback apps/browsers)
        self.device_label = QLabel()
        source_row = QHBoxLayout()
        source_row.setSpacing(6)
        self.device_combo = ThemedComboBox()
        source_row.addWidget(self.device_combo, 1)
        self.refresh_btn = QPushButton("🔄")
        self.refresh_btn.setObjectName("iconBtn")
        self.refresh_btn.setFixedWidth(34)
        self.refresh_btn.clicked.connect(self._populate_devices)
        source_row.addWidget(self.refresh_btn)
        self.form.addRow(self.device_label, source_row)

        self._themed_combos: list[ThemedComboBox] = [
            self.ui_lang_combo,
            self.theme_combo,
            self.provider_combo,
            self.model_combo,
            self.device_combo,
        ]

        self.loopback_note = QLabel()
        self.loopback_note.setWordWrap(True)
        self.form.addRow("", self.loopback_note)

        # Font size
        self.font_label = QLabel()
        self.font_spin = ThemedSpinBox()
        self.font_spin.setRange(12, 36)
        self.font_spin.setValue(font_size)
        self.form.addRow(self.font_label, self.font_spin)

        # Glossary
        self.glossary_label = QLabel()
        self.glossary_input = QPlainTextEdit(glossary)
        self.glossary_input.setMinimumHeight(64)
        self.glossary_input.setMaximumHeight(85)
        self.form.addRow(self.glossary_label, self.glossary_input)

        general_layout.addLayout(self.form)
        self.tabs.addTab(general_tab, "")

        # --- Tab 2: Usage Dashboard ---
        usage_tab = QWidget()
        usage_layout = QVBoxLayout(usage_tab)
        usage_layout.setSpacing(10)

        cards_row = QHBoxLayout()
        cards_row.setSpacing(8)
        self._stat_cards: dict[str, QFrame] = {}
        self._stat_labels: dict[str, tuple[QLabel, QLabel]] = {}
        for key in ("in", "out", "total", "reqs", "cost"):
            card = QFrame()
            card.setObjectName("statCard")
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(10, 8, 10, 8)
            card_layout.setSpacing(2)
            lbl_title = QLabel()
            lbl_title.setStyleSheet("font-size: 11px; opacity: 0.8;")
            lbl_val = QLabel("0")
            lbl_val.setStyleSheet("font-size: 15px; font-weight: 700;")
            card_layout.addWidget(lbl_title)
            card_layout.addWidget(lbl_val)
            cards_row.addWidget(card)
            self._stat_cards[key] = card
            self._stat_labels[key] = (lbl_title, lbl_val)
        usage_layout.addLayout(cards_row)

        self.usage_table = QTableWidget(0, 8)
        self._default_table_row_height = self.usage_table.verticalHeader().defaultSectionSize()
        self.usage_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.usage_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.usage_table.verticalHeader().setVisible(False)
        self.usage_table.horizontalHeader().setStretchLastSection(True)
        self.usage_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.usage_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        usage_layout.addWidget(self.usage_table, 1)

        self.dash_empty_label = QLabel()
        self.dash_empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        usage_layout.addWidget(self.dash_empty_label)

        dash_btn_row = QHBoxLayout()
        self.dash_currency_label = QLabel()
        dash_btn_row.addWidget(self.dash_currency_label)

        self.currency_combo = ThemedComboBox()
        for code, label in SUPPORTED_CURRENCIES:
            self.currency_combo.addItem(label, code)
        curr_idx = max(0, self.currency_combo.findData(self._cost_currency))
        self.currency_combo.setCurrentIndex(curr_idx)
        self._themed_combos.append(self.currency_combo)
        dash_btn_row.addWidget(self.currency_combo)

        dash_btn_row.addStretch()
        self.dash_refresh_btn = QPushButton()
        self.dash_refresh_btn.setObjectName("cyanBtn")
        self.dash_refresh_btn.clicked.connect(self._populate_usage_dashboard)
        dash_btn_row.addWidget(self.dash_refresh_btn)

        self.dash_reset_btn = QPushButton()
        self.dash_reset_btn.setObjectName("dangerBtn")
        self.dash_reset_btn.clicked.connect(self._on_reset_usage)
        dash_btn_row.addWidget(self.dash_reset_btn)
        usage_layout.addLayout(dash_btn_row)

        self.tabs.addTab(usage_tab, "")

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        save_btn = buttons.button(QDialogButtonBox.StandardButton.Save)
        if save_btn is not None:
            save_btn.setObjectName("primaryCtaBtn")
        cancel_btn = buttons.button(QDialogButtonBox.StandardButton.Cancel)
        if cancel_btn is not None:
            cancel_btn.setObjectName("cancelBtn")
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self._populate_models(provider, model)
        self._populate_devices()
        self._apply_dialog_theme()
        self._apply_labels()
        self._populate_usage_dashboard()

        self.provider_combo.currentIndexChanged.connect(self._on_provider_changed)
        self.ui_lang_combo.currentIndexChanged.connect(self._on_ui_lang_changed)
        self.theme_combo.currentIndexChanged.connect(self._on_theme_changed)
        self.currency_combo.currentIndexChanged.connect(self._on_currency_changed)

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

    def paintEvent(self, event) -> None:  # noqa: N802
        if self._theme != "neon-noir":
            super().paintEvent(event)
            return
        p = QPainter(self)
        _paint_neon_noir_chassis(
            p,
            self.width(),
            self.height(),
            radius=10.0,
            bracket_len=16.0,
            margin=3.0,
            fill_void=True,
            glass_alpha=248,
        )
        p.end()

    def _apply_dialog_theme(self) -> None:
        is_neon = self._theme == "neon-noir"
        self.setStyleSheet(_dialog_stylesheet(self._theme))
        self._neon_header.setVisible(is_neon)
        self._neon_divider.setVisible(is_neon)
        if is_neon:
            self._root_layout.setContentsMargins(14, 12, 14, 14)
        else:
            self._root_layout.setContentsMargins(11, 11, 11, 11)

        for combo in self._themed_combos:
            combo.set_neon_noir(is_neon)
        self.font_spin.set_neon_noir(is_neon)

        if is_neon:
            self.form.setVerticalSpacing(6)
            self.provider_note.setStyleSheet("color: #67e8f9; font-size: 11px;")
            self.loopback_note.setStyleSheet("color: #fde047; font-size: 11px;")
            self.dash_empty_label.setStyleSheet("color: #7b93b2; font-size: 12px;")

            card_specs = {
                "in": ("#00f0ff", "#67e8f9", "rgba(0, 240, 255, 22)"),
                "out": ("#ff2a85", "#ff7eb6", "rgba(255, 42, 133, 22)"),
                "total": ("#38bdf8", "#e0f7ff", "rgba(56, 189, 248, 20)"),
                "reqs": ("#a855f7", "#e9d5ff", "rgba(168, 85, 247, 20)"),
                "cost": ("#fcee0a", "#fcee0a", "rgba(252, 238, 10, 26)"),
            }
            for key, (accent_hex, val_hex, bg_tint) in card_specs.items():
                card = self._stat_cards[key]
                lbl_t, lbl_v = self._stat_labels[key]
                card.setStyleSheet(
                    f"QFrame#statCard {{"
                    f"  background-color: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {bg_tint}, stop:1 rgba(10, 15, 28, 238));"
                    f"  border: 1px solid rgba(0, 240, 255, 52);"
                    f"  border-top: 2px solid {accent_hex};"
                    f"  border-radius: 6px;"
                    f"}}"
                )
                lbl_t.setStyleSheet(
                    "color: #93b4d4; font-size: 11px; font-weight: 600; background: transparent; border: none;"
                )
                lbl_v.setStyleSheet(
                    f"color: {val_hex}; font-family: 'Cascadia Mono', 'Consolas'; "
                    f"font-size: 15px; font-weight: 700; background: transparent; border: none;"
                )

            self.usage_table.setAlternatingRowColors(True)
            self.usage_table.setTextElideMode(Qt.TextElideMode.ElideNone)
            self.usage_table.verticalHeader().setDefaultSectionSize(34)
            hh = self.usage_table.horizontalHeader()
            hh.setStretchLastSection(False)
            hh.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
            hh.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
            for col, width in {0: 98, 2: 56, 3: 54, 4: 58, 5: 44, 6: 82, 7: 76}.items():
                self.usage_table.setColumnWidth(col, width)
        else:
            self.form.setVerticalSpacing(-1)
            for key, card in self._stat_cards.items():
                card.setStyleSheet("")
                lbl_t, lbl_v = self._stat_labels[key]
                lbl_t.setStyleSheet("font-size: 11px; opacity: 0.8;")
                lbl_v.setStyleSheet("font-size: 15px; font-weight: 700;")

            self.usage_table.setAlternatingRowColors(False)
            self.usage_table.setTextElideMode(Qt.TextElideMode.ElideRight)
            self.usage_table.verticalHeader().setDefaultSectionSize(self._default_table_row_height)
            hh = self.usage_table.horizontalHeader()
            hh.setStretchLastSection(True)
            hh.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
            hh.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)

            if self._theme == "light":
                self.provider_note.setStyleSheet("color: #0369a1; font-size: 11px;")
                self.loopback_note.setStyleSheet("color: #15803d; font-size: 11px;")
                self.dash_empty_label.setStyleSheet("color: #64748b; font-size: 12px;")
            else:
                self.provider_note.setStyleSheet("color: #93c5fd; font-size: 11px;")
                self.loopback_note.setStyleSheet("color: #86efac; font-size: 11px;")
                self.dash_empty_label.setStyleSheet("color: #9aa4b8; font-size: 12px;")

        self._populate_usage_dashboard()
        self.update()

    def _apply_labels(self) -> None:
        lang = self._ui_lang
        provider = self.provider_combo.currentData() or "gemini"
        provider_name = PROVIDER_NAME_MAP.get(provider, provider)

        self.setWindowTitle(tr(lang, "settings_title"))
        self._neon_header_title.setText(tr(lang, "settings_title"))
        self.tabs.setTabText(0, tr(lang, "tab_general"))
        self.tabs.setTabText(1, tr(lang, "tab_usage"))

        self.ui_lang_label.setText(tr(lang, "label_ui_lang"))
        self.theme_label.setText(tr(lang, "label_theme"))
        self.theme_combo.setItemText(0, tr(lang, "theme_dark"))
        self.theme_combo.setItemText(1, tr(lang, "theme_light"))
        self.theme_combo.setItemText(2, tr(lang, "theme_neon_noir"))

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

        # Usage dashboard labels
        self._stat_labels["in"][0].setText(tr(lang, "dash_total_in"))
        self._stat_labels["out"][0].setText(tr(lang, "dash_total_out"))
        self._stat_labels["total"][0].setText(tr(lang, "dash_total_tokens"))
        self._stat_labels["reqs"][0].setText(tr(lang, "dash_total_reqs"))
        self._stat_labels["cost"][0].setText(tr(lang, "dash_total_cost"))
        self.usage_table.setHorizontalHeaderLabels(
            [
                tr(lang, "dash_col_provider"),
                tr(lang, "dash_col_model"),
                tr(lang, "dash_col_in"),
                tr(lang, "dash_col_out"),
                tr(lang, "dash_col_total"),
                tr(lang, "dash_col_reqs"),
                tr(lang, "dash_col_cost", currency=self._cost_currency),
                tr(lang, "dash_col_last"),
            ]
        )
        self.dash_currency_label.setText(tr(lang, "dash_currency_label"))
        self.dash_empty_label.setText(tr(lang, "dash_empty"))
        self.dash_refresh_btn.setText(tr(lang, "dash_refresh"))
        self.dash_reset_btn.setText(tr(lang, "dash_reset"))

    def _populate_usage_dashboard(self) -> None:
        if self._usage_tracker is None:
            rows = []
            totals = {
                "input_tokens": 0,
                "output_tokens": 0,
                "total_tokens": 0,
                "requests": 0,
                "est_cost_usd": 0.0,
                "est_cost_twd": 0.0,
                "est_cost_eur": 0.0,
            }
        else:
            self._usage_tracker.load()
            rows = self._usage_tracker.get_all()
            totals = self._usage_tracker.get_totals()

        cost_key = f"est_cost_{self._cost_currency.lower()}"
        total_cost_tooltip = tr(
            self._ui_lang,
            "dash_cost_tooltip",
            twd=format_currency(totals["est_cost_twd"], "TWD"),
            usd=format_currency(totals["est_cost_usd"], "USD"),
            eur=format_currency(totals["est_cost_eur"], "EUR"),
        )

        self._stat_labels["in"][1].setText(f"{totals['input_tokens']:,}")
        self._stat_labels["out"][1].setText(f"{totals['output_tokens']:,}")
        self._stat_labels["total"][1].setText(f"{totals['total_tokens']:,}")
        self._stat_labels["reqs"][1].setText(f"{totals['requests']:,}")
        self._stat_labels["cost"][1].setText(format_currency(totals[cost_key], self._cost_currency))
        self._stat_cards["cost"].setToolTip(total_cost_tooltip)

        self.usage_table.setRowCount(len(rows))
        self.dash_empty_label.setVisible(len(rows) == 0)

        is_neon = self._theme == "neon-noir"
        mono_font = QFont("Consolas", 9)
        mono_font.setPixelSize(11)
        prov_font = QFont("Microsoft JhengHei UI", 9)
        prov_font.setPixelSize(11)
        time_font = QFont("Consolas", 9)
        time_font.setPixelSize(10)

        for r_idx, row in enumerate(rows):
            prov_display = PROVIDER_NAME_MAP.get(row["provider"], row["provider"])
            vals = [
                prov_display,
                row["model"],
                f"{row['input_tokens']:,}",
                f"{row['output_tokens']:,}",
                f"{row['total_tokens']:,}",
                f"{row['requests']:,}",
                format_currency(row[cost_key], self._cost_currency),
                row["last_used"],
            ]
            row_cost_tooltip = tr(
                self._ui_lang,
                "dash_cost_tooltip",
                twd=format_currency(row["est_cost_twd"], "TWD"),
                usd=format_currency(row["est_cost_usd"], "USD"),
                eur=format_currency(row["est_cost_eur"], "EUR"),
            )
            for c_idx, val in enumerate(vals):
                item = QTableWidgetItem(val)
                if c_idx == 6:
                    item.setToolTip(row_cost_tooltip)
                if c_idx in (2, 3, 4, 5, 6):
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                if is_neon:
                    if c_idx in (1, 2, 3, 4, 5, 6):
                        item.setFont(mono_font)
                    elif c_idx == 7:
                        item.setFont(time_font)
                        item.setTextAlignment(Qt.AlignmentFlag.AlignCenter | Qt.AlignmentFlag.AlignVCenter)
                    else:
                        item.setFont(prov_font)
                    if r_idx == 0:
                        item.setBackground(QColor(0, 240, 255, 24))
                    neon_col_colors = {
                        0: "#e0f7ff",
                        1: "#67e8f9",
                        2: "#a5f3fc",
                        3: "#ff9ac4",
                        4: "#e6f7ff",
                        5: "#d8b4fe",
                        6: "#fcee0a" if r_idx == 0 else "#fde047",
                        7: "#8ca6c4",
                    }
                    item.setForeground(QColor(neon_col_colors[c_idx]))
                self.usage_table.setItem(r_idx, c_idx, item)

    def _on_reset_usage(self) -> None:
        if self._usage_tracker is None:
            return
        reply = QMessageBox.question(
            self,
            tr(self._ui_lang, "dash_reset_confirm_title"),
            tr(self._ui_lang, "dash_reset_confirm_msg"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self._usage_tracker.reset()
            self._populate_usage_dashboard()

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
        self._populate_usage_dashboard()

    def _on_theme_changed(self) -> None:
        self._theme = self.theme_combo.currentData() or DEFAULT_THEME
        self._apply_dialog_theme()

    def _on_currency_changed(self) -> None:
        self._cost_currency = self.currency_combo.currentData() or DEFAULT_CURRENCY
        self._apply_labels()
        self._populate_usage_dashboard()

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
    sig_usage = Signal(int, int, int)

    def __init__(self) -> None:
        super().__init__()
        load_dotenv(ENV_PATH)

        valid_ui_langs = {code for code, _ in UI_LANGUAGES}
        self.ui_lang: str = os.getenv("UI_LANGUAGE", "zh-TW").strip()
        if self.ui_lang not in valid_ui_langs:
            self.ui_lang = "en"

        self.theme: str = os.getenv("UI_THEME", DEFAULT_THEME).strip().lower()
        if self.theme not in VALID_THEMES:
            self.theme = DEFAULT_THEME

        self.cost_currency: str = os.getenv("COST_CURRENCY", DEFAULT_CURRENCY).strip().upper()
        if self.cost_currency not in VALID_CURRENCIES:
            self.cost_currency = DEFAULT_CURRENCY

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

        self.usage_tracker = UsageTracker(USAGE_STATS_PATH)
        self._session_in_tokens: int = 0
        self._session_out_tokens: int = 0
        self._session_requests: int = 0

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
        self._apply_theme()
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
        self.resize(920, 250)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        self.container = ThemedContainerWidget()
        self.container.setObjectName("container")
        outer.addWidget(self.container)

        main_layout = QVBoxLayout(self.container)
        main_layout.setContentsMargins(14, 10, 14, 8)
        main_layout.setSpacing(6)

        # Top control bar
        top_bar = QHBoxLayout()
        top_bar.setSpacing(6)

        self.live_dot = QLabel("●")
        self.live_dot.setStyleSheet(
            "color: #00f0ff; font-size: 10px; background: transparent; border: none;"
        )
        self.live_dot.setVisible(False)
        top_bar.addWidget(self.live_dot)

        self.title_label = QLabel()
        top_bar.addWidget(self.title_label)

        self.lang_combo = ThemedComboBox()
        for label, prompt_name, lang_code in LANGUAGE_OPTIONS:
            self.lang_combo.addItem(label, (prompt_name, lang_code))
        top_bar.addWidget(self.lang_combo)

        self.toggle_btn = QPushButton()
        self.toggle_btn.setStyleSheet(
            "background-color: #1f8b4c; color: white; border: none; font-weight: 600;"
        )
        top_bar.addWidget(self.toggle_btn)

        self.token_badge = QLabel()
        top_bar.addWidget(self.token_badge)

        top_bar.addStretch()

        self.export_btn = QPushButton()
        top_bar.addWidget(self.export_btn)

        self.clear_btn = QPushButton()
        top_bar.addWidget(self.clear_btn)

        self.settings_btn = QPushButton()
        self.settings_btn.setObjectName("settingsBtn")
        top_bar.addWidget(self.settings_btn)

        self.min_btn = QPushButton("—")
        self.min_btn.setObjectName("winBtn")
        self.min_btn.setFixedWidth(28)
        top_bar.addWidget(self.min_btn)

        self.max_btn = QPushButton("□")
        self.max_btn.setObjectName("winBtn")
        self.max_btn.setFixedWidth(28)
        top_bar.addWidget(self.max_btn)

        self.close_btn = QPushButton("✕")
        self.close_btn.setObjectName("closeBtn")
        self.close_btn.setFixedWidth(28)
        top_bar.addWidget(self.close_btn)

        main_layout.addLayout(top_bar)

        self.top_divider = NeonDividerWidget(reverse=False)
        self.top_divider.setVisible(False)
        main_layout.addWidget(self.top_divider)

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

        self.bottom_divider = NeonDividerWidget(reverse=True)
        self.bottom_divider.setVisible(False)
        main_layout.addWidget(self.bottom_divider)

        # Bottom status + resize grip
        bottom_bar = QHBoxLayout()
        self.status_dot = QLabel("◈")
        self.status_dot.setStyleSheet(
            "color: #00f0ff; font-size: 11px; background: transparent; border: none;"
        )
        self.status_dot.setVisible(False)
        bottom_bar.addWidget(self.status_dot)

        self.status_label = QLabel()
        self.status_label.setStyleSheet("color: #8e96a8; font-size: 11px;")
        bottom_bar.addWidget(self.status_label)
        bottom_bar.addStretch()

        self.hud_tag = QLabel("NEON NOIR · LIVE STREAM 16kHz")
        self.hud_tag.setStyleSheet(
            "color: rgba(0, 240, 255, 145); font-family: 'Cascadia Mono', 'Consolas'; "
            "font-size: 10px; font-weight: 600; letter-spacing: 0.8px; "
            "background: transparent; border: none;"
        )
        self.hud_tag.setVisible(False)
        bottom_bar.addWidget(self.hud_tag)

        self.grip = ThemedSizeGrip(self.container)
        bottom_bar.addWidget(self.grip)
        main_layout.addLayout(bottom_bar)

    def _apply_toggle_button_style(self) -> None:
        if self.theme == "neon-noir":
            if self._is_running:
                self.toggle_btn.setStyleSheet(
                    "background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, "
                    "stop:0 #ff2a85, stop:1 #d6186b); "
                    "color: #ffffff; border: 1px solid #ff75b5; border-radius: 5px; "
                    "padding: 3px 10px; font-weight: 700;"
                )
            else:
                self.toggle_btn.setStyleSheet(
                    "background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, "
                    "stop:0 #00f0ff, stop:1 #00d4aa); "
                    "color: #040912; border: 1px solid #7df9ff; border-radius: 5px; "
                    "padding: 3px 10px; font-weight: 800;"
                )
        elif self._is_running:
            self.toggle_btn.setStyleSheet(
                "background-color: #c93b3b; color: white; border: none; font-weight: 600;"
            )
        else:
            self.toggle_btn.setStyleSheet(
                "background-color: #1f8b4c; color: white; border: none; font-weight: 600;"
            )

    def _apply_theme(self) -> None:
        is_neon = self.theme == "neon-noir"
        self.container.set_neon_noir(is_neon)
        self.lang_combo.set_neon_noir(is_neon)
        self.grip.set_neon_noir(is_neon)
        self.live_dot.setVisible(is_neon)
        self.top_divider.setVisible(is_neon)
        self.bottom_divider.setVisible(is_neon)
        self.status_dot.setVisible(is_neon)
        self.hud_tag.setVisible(is_neon)

        self.container.setStyleSheet(_overlay_stylesheet(self.theme))
        self._apply_toggle_button_style()

        if is_neon:
            self.title_label.setStyleSheet(
                "color: #ecfeff; font-size: 13px; font-weight: 700; letter-spacing: 0.3px; "
                "background: transparent; border: none;"
            )
            self.token_badge.setStyleSheet(
                "background-color: rgba(252, 238, 10, 18); color: #fef08a; "
                "border: 1px solid rgba(252, 238, 10, 145); border-left: 3px solid #fcee0a; "
                "border-radius: 4px; padding: 3px 9px; "
                "font-family: 'Cascadia Mono', 'Consolas', 'Microsoft JhengHei UI'; "
                "font-size: 11px; font-weight: 700;"
            )
            self.subtitle_view.setStyleSheet(
                "QTextEdit { background-color: transparent; color: #ffffff; "
                "selection-background-color: rgba(0, 240, 255, 90); }"
            )
            self.status_label.setStyleSheet(
                "color: #9ac6df; font-size: 11px; font-weight: 600; background: transparent; border: none;"
            )
        elif self.theme == "light":
            self.title_label.setStyleSheet("color: #334155; font-size: 12px; font-weight: 600;")
            self.token_badge.setStyleSheet(
                "background-color: rgba(15, 23, 42, 12); color: #334155; "
                "border: 1px solid rgba(15, 23, 42, 24); border-radius: 6px; "
                "padding: 3px 8px; font-size: 11px; font-weight: 600;"
            )
            self.subtitle_view.setStyleSheet(
                "QTextEdit { background-color: transparent; color: #0f172a; selection-background-color: #2563eb; }"
            )
            self.status_label.setStyleSheet("color: #475569; font-size: 11px;")
        else:
            self.title_label.setStyleSheet("color: #9aa4b8; font-size: 12px; font-weight: 600;")
            self.token_badge.setStyleSheet(
                "background-color: rgba(255, 255, 255, 16); color: #cbd5e1; "
                "border: 1px solid rgba(255, 255, 255, 24); border-radius: 6px; "
                "padding: 3px 8px; font-size: 11px; font-weight: 600;"
            )
            self.subtitle_view.setStyleSheet(
                "QTextEdit { background-color: transparent; color: #ffffff; selection-background-color: #3a7afe; }"
            )
            self.status_label.setStyleSheet("color: #8e96a8; font-size: 11px;")

        if not self._transcript_entries and not self._current_orig_buf and not self._current_trans_buf:
            if is_neon:
                hint_color = "#7bf0ff"
            elif self.theme == "light":
                hint_color = "#475569"
            else:
                hint_color = "#8e96a8"
            self.subtitle_view.setHtml(
                f"<div style='color:{hint_color}; font-size:14px;'>{tr(self.ui_lang, 'welcome_hint')}</div>"
            )
        else:
            self._rebuild_history_html()
            self._render_subtitles()

    def _update_token_badge(self) -> None:
        total = self._session_in_tokens + self._session_out_tokens
        self.token_badge.setText(
            tr(
                self.ui_lang,
                "token_badge",
                inp=format_token_count(self._session_in_tokens),
                out=format_token_count(self._session_out_tokens),
                total=format_token_count(total),
                reqs=self._session_requests,
            )
        )
        self.token_badge.setToolTip(
            tr(
                self.ui_lang,
                "token_tooltip",
                inp=self._session_in_tokens,
                out=self._session_out_tokens,
                total=total,
                reqs=self._session_requests,
            )
        )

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
        self._update_token_badge()

        if not self._transcript_entries and not self._current_orig_buf and not self._current_trans_buf:
            if self.theme == "neon-noir":
                hint_color = "#7bf0ff"
            elif self.theme == "light":
                hint_color = "#475569"
            else:
                hint_color = "#8e96a8"
            self.subtitle_view.setHtml(
                f"<div style='color:{hint_color}; font-size:14px;'>{tr(lang, 'welcome_hint')}</div>"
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
        self.sig_usage.connect(self._handle_usage)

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
            on_usage=self.sig_usage.emit,
        )
        self._translator.start()
        self._is_running = True
        self.toggle_btn.setText(tr(self.ui_lang, "stop_btn"))
        self._apply_toggle_button_style()

    def _stop_translation(self) -> None:
        self._flush_current_turn()
        if self._translator:
            self._translator.stop()
            self._translator = None
        self._is_running = False
        self.toggle_btn.setText(tr(self.ui_lang, "start_btn"))
        self._apply_toggle_button_style()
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
        self._session_in_tokens = 0
        self._session_out_tokens = 0
        self._session_requests = 0
        self._update_token_badge()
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
            theme=self.theme,
            usage_tracker=self.usage_tracker,
            cost_currency=self.cost_currency,
        )
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.ui_lang = dlg.ui_lang_combo.currentData() or "en"
            self.theme = dlg.theme_combo.currentData() or DEFAULT_THEME
            self.cost_currency = dlg.currency_combo.currentData() or DEFAULT_CURRENCY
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
                set_key(str(ENV_PATH), "UI_THEME", self.theme)
                set_key(str(ENV_PATH), "COST_CURRENCY", self.cost_currency)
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

            self._apply_theme()
            self._apply_ui_language()

            if self._is_running:
                self._stop_translation()
                self._start_translation()

    def _render_subtitles(self) -> None:
        if self.theme == "neon-noir":
            raw_turns: list[tuple[str, str]] = [
                (e["original"], e["translated"]) for e in self._transcript_entries[-20:]
            ]
            if self._current_orig_buf or self._current_trans_buf:
                raw_turns.append((self._current_orig_buf, self._current_trans_buf))
            blocks = [
                self._format_block(orig, trans, is_latest=(idx == len(raw_turns) - 1))
                for idx, (orig, trans) in enumerate(raw_turns)
            ]
            divider = (
                "<hr width='100%' size='1' "
                "style='background-color:#15445c; margin-top:8px; margin-bottom:8px;' />"
            )
            self.subtitle_view.setHtml(divider.join(blocks))
        else:
            blocks = list(self._history_html[-20:])
            if self._current_orig_buf or self._current_trans_buf:
                blocks.append(self._format_block(self._current_orig_buf, self._current_trans_buf))
            self.subtitle_view.setHtml("".join(blocks))
        sb = self.subtitle_view.verticalScrollBar()
        sb.setValue(sb.maximum())

    def _format_block(self, orig: str, trans: str, is_latest: bool = True) -> str:
        sz = self.font_size
        orig_tag = tr(self.ui_lang, "orig_tag")
        trans_tag = tr(self.ui_lang, "trans_tag")
        if self.theme == "neon-noir":
            orig_color = "#7bf0ff" if is_latest else "#56c6db"
            trans_color = "#fde047" if is_latest else "#e8cb4a"
            orig_tag_bg = "#0c2b3a" if is_latest else "#0a212e"
            trans_tag_bg = "#321028" if is_latest else "#260d1f"
            left_bar_color = "#00f0ff" if is_latest else "#1c5a70"

            inner_lines: list[str] = []
            if orig.strip():
                inner_lines.append(
                    f"<p style='margin:0px; color:{orig_color}; font-size:{sz}px; font-weight:600; line-height:135%;'>"
                    f"<span style='color:#00f0ff; background-color:{orig_tag_bg}; font-weight:700;'> {orig_tag} </span> "
                    f"{self._escape(orig.strip())}</p>"
                )
            if trans.strip():
                top_margin = "5px" if inner_lines else "0px"
                inner_lines.append(
                    f"<p style='margin-top:{top_margin}; margin-bottom:0px; color:{trans_color}; font-size:{sz}px; font-weight:700; line-height:135%;'>"
                    f"<span style='color:#ff5ca8; background-color:{trans_tag_bg}; font-weight:700;'> {trans_tag} </span> "
                    f"{self._escape(trans.strip())}</p>"
                )
            return (
                "<table width='100%' cellspacing='0' cellpadding='0' border='0'>"
                "<tr>"
                f"<td width='3' bgcolor='{left_bar_color}'></td>"
                "<td style='padding-left:10px; padding-top:2px; padding-bottom:2px;'>"
                f"{''.join(inner_lines)}"
                "</td>"
                "</tr>"
                "</table>"
            )

        if self.theme == "light":
            border_color = "rgba(15,23,42,0.12)"
            orig_color, orig_tag_color = "#0369a1", "#0284c7"
            trans_color, trans_tag_color = "#b45309", "#d97706"
        else:
            border_color = "rgba(255,255,255,0.10)"
            orig_color, orig_tag_color = "#7dd3fc", "#38bdf8"
            trans_color, trans_tag_color = "#fde047", "#facc15"

        parts = [
            f"<div style='margin-bottom:10px; padding-bottom:6px; border-bottom:1px solid {border_color};'>"
        ]
        if orig.strip():
            parts.append(
                f"<div style='color:{orig_color}; font-size:{sz}px; font-weight:600; line-height:1.4;'>"
                f"<span style='color:{orig_tag_color}; font-weight:700;'>{orig_tag}</span> {self._escape(orig.strip())}</div>"
            )
        if trans.strip():
            parts.append(
                f"<div style='color:{trans_color}; font-size:{sz}px; font-weight:700; line-height:1.4; margin-top:2px;'>"
                f"<span style='color:{trans_tag_color};'>{trans_tag}</span> {self._escape(trans.strip())}</div>"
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
        if self.theme == "neon-noir":
            self.status_label.setStyleSheet(
                "color: #9ac6df; font-size: 11px; font-weight: 600; background: transparent; border: none;"
            )
        else:
            status_color = "#475569" if self.theme == "light" else "#8e96a8"
            self.status_label.setStyleSheet(f"color: {status_color}; font-size: 11px;")
        self.status_label.setText(msg)

    def _handle_error(self, msg: str) -> None:
        if self.theme == "neon-noir":
            err_color = "#ff5ca8"
        elif self.theme == "light":
            err_color = "#dc2626"
        else:
            err_color = "#ff7b7b"
        self.status_label.setStyleSheet(f"color: {err_color}; font-size: 11px;")
        self.status_label.setText(msg)

    def _handle_usage(self, input_tokens: int, output_tokens: int, requests: int) -> None:
        self._session_in_tokens += max(0, int(input_tokens))
        self._session_out_tokens += max(0, int(output_tokens))
        self._session_requests += max(0, int(requests))
        self._update_token_badge()
        self.usage_tracker.record(
            self.provider,
            self.model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            requests=requests,
        )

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
