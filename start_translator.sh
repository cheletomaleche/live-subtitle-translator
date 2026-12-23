#!/bin/sh
# macOS / Linux launcher (Windows: start_translator.bat)
# Linux capture also needs parec:  sudo apt install pulseaudio-utils
#   (or pipewire-pulse on PipeWire desktops)
# macOS capture is not implemented yet / unverified; see
# VERIFICATION_MATRIX.md.
cd "$(dirname "$0")" || exit 1
if [ -x ".venv/bin/python" ]; then
  exec ".venv/bin/python" main.py
fi
exec python3 main.py
