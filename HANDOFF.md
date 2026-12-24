# Project Handoff Guide — Live Meeting Subtitle Translator

Use this document in a new Antigravity session on any machine (e.g. `@HANDOFF.md`) to resume development with full architectural, UX, and technical context.

---

## 1. Current State & Repository

- **Repository**: `https://github.com/cheletomaleche/live-subtitle-translator`
- **Active Branch**: `main`
- **Current Released Version**: **`v1.5.7`** (`APP_VERSION = "1.5.7"` in `overlay_ui.py`)
- **Latest GitHub Release**: `https://github.com/cheletomaleche/live-subtitle-translator/releases/tag/v1.5.7`
  - `LiveMeetingTranslator-v1.5.7.exe` (PyInstaller one-file Windows executable)
  - `live-subtitle-translator-v1.5.7-package.zip` (portable source + one-click `start_translator.bat`)
- **Automated CI/CD**: `.github/workflows/release.yml` triggers on any pushed `v*` tag (or manual `workflow_dispatch`), builds `LiveMeetingTranslator-<tag>.exe` + `live-subtitle-translator-<tag>-package.zip`, removes any legacy unversioned `LiveMeetingTranslator.exe`, and publishes both to GitHub Releases.

---

## 2. Architecture & File Map

| File | Responsibility |
| :--- | :--- |
| `main.py` | Entry point: initializes `install_crash_guard()`, sets app-wide font stack (`Cambria`, `Microsoft JhengHei`), launches `SubtitleOverlayWindow`, wires uncaught exceptions to `window.sig_error.emit`. |
| `overlay_ui.py` | Single frameless 3-page PySide6 window (`PAGE_SETUP`, `PAGE_MINI`, `PAGE_RESULTS`), `PackageCard`, `SettingsDialog`, `TokenDashboardDialog`, warning popup system, timestamped exports, 8-edge frameless resize + `QSizeGrip`. |
| `themes.py` | 4 War Room themes (`paper`, `midnight`, `sage`, `lavender` default), `FONT_STACK_CSS`, main window & dialog QSS (including `#primary`, `#pause`, `#stop`, `#danger_outline`, `#winctrl`, `#winctrl_close`). |
| `i18n.py` | Full bilingual `zh-TW` and `en` UI string tables (`tr(lang, key, **kwargs)`). |
| `gemini_translator.py` | Gemini Live & Live Translate WebSocket streaming (`v1beta`), `DEFAULT_MODEL = "gemini-3.5-live-translate-preview"`, delta `usage_metadata` reporting, `set_paused(bool)`, `zhconv` Traditional Chinese (`zh-tw`) conversion. |
| `translators.py` | Unified provider factory (`create_translator`) for Google Gemini, OpenAI (GPT + `gpt-4o-mini-transcribe`), and Anthropic Claude (ASR / Whisper fallback + Claude streaming). |
| `meeting_minutes.py` | Post-call AI meeting minutes generator (`gemini-3.5-flash-lite` default for Gemini, chunked + merged for long transcripts, honest non-AI local fallback on missing key or error). |
| `session_packages.py` | 5 session packages (1–5), `DualTrackRecorder` (time-aligned remote + mic + mixed 16 kHz mono WAV), callback-mode `MicCapturer`, `finalize_session`, `build_summary`. |
| `audio_capture.py` | Windows WASAPI system loopback + single-thread `_PortAudioHub` actor owning the shared refcounted `pyaudio.PyAudio` instance. |
| `process_loopback_windows.py` | Windows 10/11 pure-`ctypes` COM Process Loopback (`ActivateAudioInterfaceAsync`), all-endpoint `_audio_session_states()`, Depth ≥ 2 WebView2 drill-down (`resolve_process_loopback_pid`), dynamic hot-retargeting, filtered `list_audio_target_apps()`. |
| `process_loopback.py` | OS wrapper importing `process_loopback_windows` on `win32` and clean stubs elsewhere. |
| `platform_audio.py` | Cross-platform audio factory (`Windows` Process Loopback + WASAPI fallback, `Linux` `parec` monitor, `macOS` unimplemented/unverified stubs). Auto mode prioritizes any actively playing app across brands. |
| `audio_levels.py` | Adaptive `SpeechGate`, AGC normalization, `PcmConverter` (48/44.1 kHz stereo float32/PCM16 -> 16 kHz mono PCM16), live RMS level bar. |
| `usage_stats.py` | Local `usage_stats.json` append-only token count tracker (`record`, `aggregate`, `session_bucket`, `reset`, `estimate_tokens`, `format_usage_line`). Counts only — NO prices/money/currency. |
| `crash_guard.py` | `sanitize()` (masks `Bearer`, `x-goog-api-key`, `AIza`, `sk-`, `AQ.`), `valid_api_key()`, `log_crash()`, `install_crash_guard(secrets, on_error)` with persistent `_FAULT_FH` for `faulthandler`. |
| `start_translator.bat` | Pure-ASCII CRLF Windows launcher: reuses local `.venv` -> shared `%LOCALAPPDATA%\LiveSubtitleTranslator\.venv` -> system Python (`pyw main.py`) -> one-time shared `.venv` install. |
| `docs/screenshots/` | 8 real Windows HiDPI screenshots (4 `en` + 4 `zh`) embedded in `README.md`. |

---

## 3. Established User Preferences & Product Rules (Do Not Regress)

1. **UI Language & Replies**: Communicate with the user concisely in **Traditional Chinese (繁體中文)**; app supports `zh-TW` (default) and `en`.
2. **Layout & Theme**: Keep the current 3-page layout (`lavender` default theme; 4 selectable themes). Do **not** replace the layout with experimental redesigns unless explicitly asked.
3. **Typography & Subtitle Styling**:
   - Font stack: **Cambria** (Latin) + **Microsoft JhengHei** (CJK).
   - Default original & translated font sizes: **`12 pt`** each (separately adjustable in Settings, plus customizable colors with theme-harmonized defaults).
4. **Window Behavior**:
   - **Alt+Tab unlocked by default** (`self._pinned = False`; Always-on-top is opt-in via `置頂` toggle).
   - All 3 pages have 8-edge frameless resize + bottom-right `QSizeGrip`, and crisp `ArrowCursor` over all buttons/dropdowns.
   - `⚙ Settings` and `Token 額度` are in the top header of all 3 pages; changing Settings during a call hot-restarts the stream seamlessly.
   - **Subpage Close Behavior**: Closing `PAGE_MINI` (translation) or `PAGE_RESULTS` (call ended) via `✕` or `Alt+F4` stops capture (if running) and **returns to `PAGE_SETUP`**. Only closing `PAGE_SETUP` exits the app.
   - `PAGE_RESULTS` bottom bar: left has `🗑 捨棄（刪除檔案）` (deletes saved session folder & autosave file after confirmation), right has `匯出逐字稿` / `匯出紀要` / `匯出音檔` (no redundant `清除` or `回設定` buttons; top-left `←` arrow returns to setup).
5. **Timestamped Exports**:
   - Every exported file of any type MUST include date and time (`YYYYMMDD_HHMMSS` in filename via `_ensure_timestamp_path`, plus `YYYY-MM-DD HH:MM:SS` in `.md`, `.txt`, and minutes content; `.srt` keeps strict valid SRT syntax inside and timestamp in filename).
   - Audio export creates `audio_YYYYMMDD_HHMMSS.wav`, `_remote.wav`, `_mic.wav`.
6. **Warning Alert Dialogs**:
   - Pressing `▶ Start` on packages 2–5 with missing or malformed API key pops up a warning dialog with a one-click **`前往 ⚙ 設定` / `Open ⚙ Settings`** button (checked *before* recording privacy confirmation).
   - Saving a malformed API key (spaces/newlines) in Settings immediately warns and blocks saving.
   - All runtime backend/audio errors, prolonged silence warnings, AI minutes fallback errors, file export/autosave failures, and uncaught main/thread exceptions pop up sanitized warning dialogs (with re-entrancy guard and dedup cooldown so dialogs never stack or spam).
7. **Token Usage Dashboard**:
   - **Counts only** (`in` / `out` / `calls` — never show estimated money, currency, or cost).
   - Includes **🗑 重置紀錄 / 🗑 Reset usage** button with confirmation dialog that clears `usage_stats.json` and immediately refreshes both the dialog and live usage bar.
8. **Release Naming & Versioning**:
   - Both release artifacts carry the tag version: `LiveMeetingTranslator-<tag>.exe` and `live-subtitle-translator-<tag>-package.zip`.
   - Do not bump the version tag unless adding a new release; follow user direction when updating an existing tag vs creating a new tag.

---

## 4. Critical Technical Findings & Gotchas

1. **Windows 11 Process Loopback Depth ≥ 2 Silent Capture**:
   - `PROCESS_LOOPBACK_MODE_INCLUDE_TARGET_PROCESS_TREE` captures Depth 0 and Depth 1 (direct children) even when Windows master volume is muted (`0%`), but **silently returns all zeros at Depth ≥ 2**.
   - WebView2 desktop apps (`Muse.Root.exe`, `WhatsApp.Root.exe`, `ms-teams.exe`) run `App.Root.exe (0) -> msedgewebview2.exe (1) -> msedgewebview2.exe AudioService (2)`.
   - `resolve_process_loopback_pid()` drills down to the Depth 1 `msedgewebview2.exe` parent so `AudioService` sits at Depth 1, combined with all-endpoint `_audio_session_states()` (`EnumAudioEndpoints(eRender=0, DEVICE_STATE_ACTIVE=1)`) and dynamic hot-retargeting after 1.5s silence.
2. **Windows PortAudio Crash (`0xc0000005`)**:
   - Initializing `pyaudio.PyAudio()` from two threads concurrently crashes `_portaudiowpatch`. A simple lock is insufficient because WASAPI has COM STA thread affinity.
   - **Rule**: All PortAudio lifecycle calls (create, enumerate, open, start, stop, close, terminate) MUST go through `_PortAudioHub` (`audio_capture.py`). Blocking `stream.read()` must **never** run inside the hub; `MicCapturer` uses non-blocking `stream_callback`.
3. **Gemini Live Translate Streaming ("跳針" Fix)**:
   - Default model: `gemini-3.5-live-translate-preview` on `v1beta`.
   - Do **not** spam `audio_stream_end=True` every few seconds on Live Translate models (aborts pending `output_transcription` and drops translations). Use continuous audio streaming + 300ms silence tail on pauses, and UI-side paragraph segmentation (2.5s silence / 12s with punctuation / 20s max; hold `turn_complete` up to 4.5s if original arrived without translation yet).
4. **Gemini Meeting Minutes Model**:
   - `gemini-2.5-flash` is retired (HTTP 404). `meeting_minutes.py` uses `gemini-3.5-flash-lite`.
   - Never inject raw multi-line API error JSON comments into `session_minutes.md`.
5. **Batch Launcher (`start_translator.bat`)**:
   - MUST stay **pure ASCII with Windows CRLF (`\r\n`)** line endings. UTF-8 Chinese characters or Unix LF break `cmd.exe` `if (...)` block parsing.
6. **PySide6 Notes**:
   - `QObject.findChildren()` accepts a single class, not a tuple.
   - On Windows, `QT_QPA_PLATFORM=offscreen` works great for headless logic/signal tests, but renders tofu squares (`□□□`) for CJK glyphs. To capture real screenshots, run without `QT_QPA_PLATFORM=offscreen` and move widgets offscreen (`move(-4000, -4000)`) before `grab()`.
7. **Secrets & Git Hygiene**:
   - Never commit `.env`, API keys (`AQ.A...`, `AIza...`, `sk-...`), `crash.log`, `usage_stats.json`, `sessions/`, `transcripts/`, or `.venv/`.
   - On Windows shells, set `GIT_TERMINAL_PROMPT=0` and `GCM_INTERACTIVE=never` before `git push` / `git fetch` so Git Credential Manager never blocks waiting for a GUI prompt.

---

## 5. Setup, Verification & Release Commands (New Machine)

### Setup
```powershell
git clone https://github.com/cheletomaleche/live-subtitle-translator.git
cd live-subtitle-translator
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
# Copy .env.example to .env and add your GEMINI_API_KEY (or configure via Settings UI)
```

### Run Full Verification Suite
```powershell
# 1. Syntax check all Python files
python -m py_compile *.py

# 2. Run all offline unit tests
python test_audio_levels.py
python test_crash_guard.py
python test_meeting_minutes.py
python test_platform_audio.py
python test_session_packages.py
python test_themes.py
python test_usage_stats.py
```

### Release Workflow
```powershell
# Update APP_VERSION (overlay_ui.py), CHANGELOG.md, README.md if bumping version
git add -A
git commit -m "Release vX.Y.Z: summary"
git tag -a vX.Y.Z -m "vX.Y.Z: summary"
git push origin main vX.Y.Z
# GitHub Actions builds LiveMeetingTranslator-vX.Y.Z.exe + live-subtitle-translator-vX.Y.Z-package.zip (~3 min)
```

---

## 6. Known Future / Optional Work (Not Yet Requested)

- **macOS Audio Capture**: UI, packages, AI minutes, and export are portable, but macOS system/per-app audio capture requires a ScreenCaptureKit helper or virtual audio device (currently documented as unimplemented/unverified in `VERIFICATION_MATRIX.md`).
- **Windows Code Signing**: Applying for free OSS code signing (e.g. SignPath Foundation) or Microsoft Trusted Signing to remove the Windows SmartScreen "Unknown publisher" warning on `.exe` downloads.
- **Optional UI Redesign**: User reviewed 3 visual concepts earlier and decided to keep the current 3-page layout for now; revisit only if requested.
