"""Entry point for the Live Meeting Subtitle Translator."""

import sys

from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication

from crash_guard import install_crash_guard
from overlay_ui import SubtitleOverlayWindow


def main() -> int:
    install_crash_guard()
    app = QApplication(sys.argv)
    font = QFont()
    font.setFamilies(["Cambria", "Microsoft JhengHei", "Microsoft JhengHei UI"])
    app.setFont(font)
    window = SubtitleOverlayWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
