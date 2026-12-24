"""War Room four themes (T-019): paper / midnight / sage / lavender.

Pure data + Qt stylesheet strings; no Qt import, so it is unit-testable
anywhere. The same theme is applied to the setup page, the in-call mini
window, the results page and the dialogs, so switching theme in Settings
(or the setup top bar) restyles every page at once. Default: lavender
(per the approved cb-preview-1..4 design previews).
"""
from __future__ import annotations

from dataclasses import dataclass


FONT_STACK_CSS = '"Cambria", "Microsoft JhengHei", "Microsoft JhengHei UI", serif'


@dataclass(frozen=True)
class Theme:
    id: str
    name_zh: str
    name_en: str
    bg: str           # window / page background
    surface: str      # card background
    surface_alt: str  # inset / secondary card background
    text: str
    muted: str
    accent: str
    on_accent: str    # text on an accent-filled surface
    border: str
    warn_bg: str
    warn_text: str
    warn_border: str
    danger: str       # recording dot / stop button
    success: str
    btn_bg: str       # higher-contrast secondary button background
    btn_border: str   # higher-contrast secondary button border
    btn_hover_bg: str # secondary button hover background
    pause_bg: str     # pause / resume button fill
    pause_fg: str     # pause / resume button text
    trans_color: str  # default translated subtitle color (contrasts with orig_color)
    orig_color: str   # default original subtitle color (contrasts with trans_color)


THEMES: dict[str, Theme] = {
    "paper": Theme(
        id="paper", name_zh="溫潤紙張", name_en="Warm Paper",
        bg="#f3efe3", surface="#fffdf6", surface_alt="#ece4cf",
        text="#2b2114", muted="#635846",
        accent="#8a4b14", on_accent="#ffffff", border="#cbb999",
        warn_bg="#fdf3d7", warn_text="#7a5200", warn_border="#d9bd73",
        danger="#b3261e", success="#1f6f3b",
        btn_bg="#efe6d2", btn_border="#a89069", btn_hover_bg="#e2d4b5",
        pause_bg="#b45309", pause_fg="#ffffff",
        trans_color="#7c2d12", orig_color="#115e59",
    ),
    "midnight": Theme(
        id="midnight", name_zh="深夜墨藍", name_en="Midnight Ink",
        bg="#0d1220", surface="#161f36", surface_alt="#1e2b4a",
        text="#eef2fa", muted="#a8b4ce",
        accent="#60a5fa", on_accent="#07101f", border="#3a4b73",
        warn_bg="#2e2a16", warn_text="#f7df94", warn_border="#706433",
        danger="#ef4444", success="#4ade80",
        btn_bg="#243356", btn_border="#5a74a8", btn_hover_bg="#314675",
        pause_bg="#d97706", pause_fg="#ffffff",
        trans_color="#fde047", orig_color="#7dd3fc",
    ),
    "sage": Theme(
        id="sage", name_zh="霧林青綠", name_en="Sage Forest",
        bg="#e7efe5", surface="#ffffff", surface_alt="#dcead8",
        text="#1b2919", muted="#4d604a",
        accent="#246b34", on_accent="#ffffff", border="#9fbb97",
        warn_bg="#fdf3d7", warn_text="#7a5200", warn_border="#d9bd73",
        danger="#b3261e", success="#1f6f3b",
        btn_bg="#d8e7d4", btn_border="#6d9266", btn_hover_bg="#c5dcc0",
        pause_bg="#b45309", pause_fg="#ffffff",
        trans_color="#14532d", orig_color="#6b21a8",
    ),
    "lavender": Theme(
        id="lavender", name_zh="晨霧暮紫", name_en="Lavender Dusk",
        bg="#ece6f8", surface="#ffffff", surface_alt="#e2d9f5",
        text="#1d1828", muted="#565066",
        accent="#5b21b6", on_accent="#ffffff", border="#b9a7de",
        warn_bg="#fff5d6", warn_text="#7a4f00", warn_border="#e3c574",
        danger="#c62828", success="#1f6f3b",
        btn_bg="#dfd5f4", btn_border="#8b71c4", btn_hover_bg="#cfc0ee",
        pause_bg="#d97706", pause_fg="#ffffff",
        trans_color="#3b0764", orig_color="#0f5f73",
    ),
}

THEME_ORDER: list[str] = ["paper", "midnight", "sage", "lavender"]
DEFAULT_THEME = "lavender"


def get_theme(theme_id: str | None) -> Theme:
    """Theme by id; unknown / empty falls back to the lavender default."""
    return THEMES.get((theme_id or "").strip().lower(), THEMES[DEFAULT_THEME])


def theme_label(theme: Theme, lang: str) -> str:
    """'lavender · 晨霧暮紫' (zh) / 'lavender · Lavender Dusk' (en)."""
    name = theme.name_zh if lang == "zh-TW" else theme.name_en
    return f"{theme.id} · {name}"


def build_stylesheet(theme: Theme) -> str:
    """Stylesheet for the main window (setup / mini / results pages)."""
    t = theme
    return f"""
    * {{
        font-family: {FONT_STACK_CSS};
    }}
    #container {{
        background-color: {t.bg};
        border: 2px solid {t.btn_border};
        border-radius: 14px;
    }}
    QLabel {{ color: {t.text}; background: transparent; }}
    QLabel#muted {{ color: {t.muted}; }}
    QLabel#accent {{ color: {t.accent}; font-weight: 700; }}
    QLabel#danger {{ color: {t.danger}; font-weight: 700; }}
    QFrame#card, QWidget#card {{
        background-color: {t.surface};
        border: 1.5px solid {t.border};
        border-radius: 12px;
    }}
    QFrame#warnbar {{
        background-color: {t.warn_bg};
        border: 1.5px solid {t.warn_border};
        border-radius: 10px;
    }}
    QLabel#warn {{ color: {t.warn_text}; background: transparent; }}
    QPushButton {{
        background-color: {t.btn_bg};
        color: {t.text};
        border: 1.5px solid {t.btn_border};
        border-radius: 8px;
        padding: 5px 13px;
        font-size: 12px;
        font-weight: 700;
    }}
    QPushButton:hover {{
        background-color: {t.btn_hover_bg};
        border-color: {t.accent};
        color: {t.accent};
    }}
    QPushButton:pressed {{
        background-color: {t.accent};
        color: {t.on_accent};
        border-color: {t.accent};
    }}
    QPushButton:disabled {{
        background-color: {t.surface_alt};
        color: {t.muted};
        border-color: {t.border};
    }}
    QPushButton#primary {{
        background-color: {t.accent};
        color: {t.on_accent};
        border: 1.5px solid {t.accent};
        font-weight: 700;
        padding: 8px 22px;
        font-size: 14px;
    }}
    QPushButton#primary:hover {{
        background-color: {t.accent};
        color: {t.on_accent};
        border-color: {t.text};
    }}
    QPushButton#pause {{
        background-color: {t.pause_bg};
        color: {t.pause_fg};
        border: 1.5px solid {t.pause_bg};
        font-weight: 700;
        padding: 5px 14px;
    }}
    QPushButton#pause:hover {{
        border-color: {t.text};
        color: {t.pause_fg};
    }}
    QPushButton#stop {{
        background-color: {t.danger};
        color: #ffffff;
        border: 1.5px solid {t.danger};
        font-weight: 700;
        padding: 5px 16px;
    }}
    QPushButton#stop:hover {{
        border-color: {t.text};
        color: #ffffff;
    }}
    QPushButton#danger_outline {{
        background-color: {t.surface};
        color: {t.danger};
        border: 1.5px solid {t.danger};
        font-weight: 700;
        padding: 5px 14px;
    }}
    QPushButton#danger_outline:hover {{
        background-color: {t.danger};
        color: #ffffff;
    }}
    QPushButton#winctrl {{
        background-color: {t.btn_bg};
        color: {t.text};
        border: 1.5px solid {t.btn_border};
        border-radius: 7px;
        padding: 3px 0px;
        font-size: 13px;
        font-weight: 700;
    }}
    QPushButton#winctrl:hover {{
        background-color: {t.accent};
        color: {t.on_accent};
        border-color: {t.accent};
    }}
    QPushButton#winctrl_close {{
        background-color: {t.btn_bg};
        color: {t.danger};
        border: 1.5px solid {t.btn_border};
        border-radius: 7px;
        padding: 3px 0px;
        font-size: 13px;
        font-weight: 700;
    }}
    QPushButton#winctrl_close:hover {{
        background-color: {t.danger};
        color: #ffffff;
        border-color: {t.danger};
    }}
    QPushButton#badge {{
        background-color: {t.accent};
        color: {t.on_accent};
        border: none;
        border-radius: 10px;
        padding: 3px 12px;
        font-weight: 700;
    }}
    QPushButton#badge:hover {{ color: {t.on_accent}; }}
    QComboBox {{
        background-color: {t.btn_bg};
        color: {t.text};
        border: 1.5px solid {t.btn_border};
        border-radius: 8px;
        padding: 4px 10px;
        font-size: 12px;
        font-weight: 700;
    }}
    QComboBox:hover {{ border-color: {t.accent}; }}
    QComboBox:disabled {{ color: {t.muted}; }}
    QComboBox QAbstractItemView {{
        background-color: {t.surface};
        color: {t.text};
        selection-background-color: {t.accent};
        selection-color: {t.on_accent};
    }}
    QTextEdit {{
        background-color: {t.surface};
        color: {t.text};
        border: 1px solid {t.border};
        border-radius: 10px;
        padding: 10px;
        selection-background-color: {t.accent};
        selection-color: {t.on_accent};
    }}
    QScrollBar:vertical {{ background: transparent; width: 10px; }}
    QScrollBar::handle:vertical {{
        background: {t.btn_border}; border-radius: 5px; min-height: 24px;
    }}
    QSizeGrip {{
        background-color: transparent;
    }}
    """


def build_dialog_stylesheet(theme: Theme) -> str:
    """Stylesheet for Settings / Token dashboard dialogs."""
    t = theme
    return f"""
    * {{
        font-family: {FONT_STACK_CSS};
    }}
    QDialog {{ background-color: {t.bg}; color: {t.text}; }}
    QLabel {{ color: {t.text}; background: transparent; }}
    QLabel#muted {{ color: {t.muted}; }}
    QLabel#accent {{ color: {t.accent}; font-weight: 700; }}
    QLineEdit, QPlainTextEdit, QComboBox, QSpinBox {{
        background-color: {t.surface};
        color: {t.text};
        border: 1.5px solid {t.btn_border};
        border-radius: 6px;
        padding: 6px;
    }}
    QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled {{
        color: {t.muted};
        border-color: {t.border};
    }}
    QComboBox QAbstractItemView {{
        background-color: {t.surface};
        color: {t.text};
        selection-background-color: {t.accent};
        selection-color: {t.on_accent};
    }}
    QPushButton {{
        background-color: {t.btn_bg};
        color: {t.text};
        border: 1.5px solid {t.btn_border};
        border-radius: 8px;
        padding: 6px 14px;
        font-weight: 700;
    }}
    QPushButton:hover {{
        background-color: {t.btn_hover_bg};
        border-color: {t.accent};
        color: {t.accent};
    }}
    QPushButton#primary {{
        background-color: {t.accent};
        color: {t.on_accent};
        border: 1.5px solid {t.accent};
        font-weight: 700;
    }}
    QPushButton#primary:hover {{ color: {t.on_accent}; }}
    QPushButton#danger_outline {{
        background-color: {t.surface};
        color: {t.danger};
        border: 1.5px solid {t.danger};
        font-weight: 700;
    }}
    QPushButton#danger_outline:hover {{
        background-color: {t.danger};
        color: #ffffff;
    }}
    QPushButton:disabled {{
        background-color: {t.surface_alt};
        color: {t.muted};
        border-color: {t.border};
    }}
    QFrame#card, QWidget#card {{
        background-color: {t.surface};
        border: 1.5px solid {t.border};
        border-radius: 12px;
    }}
    QProgressBar {{
        background-color: {t.surface_alt};
        border: 1px solid {t.border};
        border-radius: 5px;
        height: 10px;
        text-align: center;
        color: transparent;
    }}
    QProgressBar::chunk {{ background-color: {t.accent}; border-radius: 5px; }}
    """
