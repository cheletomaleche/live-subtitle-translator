"""Entry point for the Live Meeting Subtitle Translator."""

import sys

from PySide6.QtWidgets import QApplication

from overlay_ui import SubtitleOverlayWindow


def main() -> int:
    app = QApplication(sys.argv)
    window = SubtitleOverlayWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
