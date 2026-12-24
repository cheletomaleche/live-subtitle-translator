# Live Meeting Subtitle Translator | 即時會議翻譯字幕工具

[English](#english) | [繁體中文](#繁體中文)

| English UI | 繁體中文介面 |
| :---: | :---: |
| ![Live Translation (EN)](docs/screenshots/02_live_translation_en.png) | ![即時雙語字幕（繁體中文）](docs/screenshots/02_live_translation_zh.png) |

---

## English

A system-level, cross-platform real-time bilingual subtitle overlay for **Zoom, Microsoft Teams, Google Meet, browsers, YouTube**, or any Windows audio source.

It captures system output audio directly via **Windows WASAPI Loopback** (no browser extensions or virtual audio cables required) and supports **Google Gemini Live API**, **OpenAI (GPT)**, and **Anthropic (Claude)** with a switchable **English / Traditional Chinese** interface.

### Screenshots

#### 1. Main Setup — 5 Session Packages
Choose recording, transcript, live translation, and AI meeting minutes at a glance before joining a call:

![Main Setup (EN)](docs/screenshots/01_setup_en.png)

#### 2. Live Bilingual Subtitle Overlay
High-contrast real-time subtitles with automatic paragraph segmentation, Pause/Resume, live Token usage counter, and PID/RMS capture diagnostics:

![Live Translation (EN)](docs/screenshots/02_live_translation_en.png)

#### 3. Call Ended — Transcript & AI Meeting Minutes
Side-by-side bilingual transcript and AI-generated meeting minutes (Key Points, Decisions, Action Items) with timestamped `.md` / `.txt` / `.srt` / `.wav` export and Discard option:

![Call Ended & AI Meeting Minutes (EN)](docs/screenshots/03_results_minutes_en.png)

#### 4. Settings (Live-Editable During Calls)
Switch UI language, translation target, AI provider/model, mute-proof app audio source, font sizes/colors, theme, and domain glossary:

![Settings (EN)](docs/screenshots/04_settings_en.png)

### Features

- **Multi-Provider AI Support**:
  - **Google Gemini** (`GEMINI_API_KEY`): Native low-latency audio streaming via Gemini Live API (`gemini-3.5-live-translate-preview` default, `gemini-4-live-translate`, `gemini-live-1`, `gemini-4-live`, `gemini-3.8-live`)
  - **OpenAI (GPT)** (`OPENAI_API_KEY`): `gpt-4o-mini-transcribe` STT + streaming GPT translation (`gpt-4o-mini`, `gpt-4.1-mini`, `gpt-4o`, `gpt-4.1`)
  - **Anthropic (Claude)** (`ANTHROPIC_API_KEY`): Speech-to-Text (built-in free ASR, or OpenAI Whisper if `OPENAI_API_KEY` is also configured) + streaming Claude translation (`claude-3-5-haiku-latest`, `claude-sonnet-4-20250514`, `claude-3-7-sonnet-latest`)
- **New Layout + Token Usage (v1.5.0)**: Pre-call setup page with five package cards (what each package records / transcribes / translates / sends out, at a glance); in-call mini window that runs only the selected package (translation large, original small) with a live Token in/out/calls usage bar (packages 2/3/4/5; package 1 shows none, and 4/5 say "Capturing (no audio file)"); results page with transcript + translation beside the AI meeting minutes and export buttons. War Room four themes (paper / midnight / sage / lavender, lavender default) sync across setup / mini / results. The Token dashboard shows usage counts only (this session / today / all time / by feature / by model, stored locally in `usage_stats.json`) — no estimated cost, prices or budget; counts are estimated from text volume when the provider stream returns no usage metadata, and the dashboard says so.
- **AI Meeting Minutes (v1.4.0)**: Packages 2/3/4/5 write AI meeting minutes at the end (key points / decisions / action items / open questions, in the transcript's main language; long transcripts are minuted per chunk then merged) using your selected provider/API key. The transcript is sent to that provider and may incur API cost — packages 4/5 keeping no audio file does not keep the transcript on-device. With no key, offline, or on AI failure it falls back to a local key-points extract clearly labelled NOT AI minutes. Package 1 produces no minutes.
- **Mac / Windows / Linux (v1.4.0)**: UI, packages, transcript/translation, AI minutes and export are portable. Capture differs by OS: Windows = WASAPI + per-app Process Loopback; Linux = PipeWire/PulseAudio monitor via `parec` (system audio only, no per-app); macOS capture is **not implemented yet and unverified** (needs a ScreenCaptureKit helper or virtual audio device). See `VERIFICATION_MATRIX.md` — only real-device-tested cells count as supported.
- **Five Session Packages (v1.3.0)**: 1) Record only 2) Record + transcript 3) Record + transcript + translation 4) Transcript only (no audio file) 5) Transcript + translation (no audio file). Recording packages show a privacy reminder before every start (confirm to record, cancel to abort, no "don't show again"); dual-track recording (remote app/system + microphone, time-aligned WAVs + mixed); at the end you choose text / audio / AI meeting minutes to copy out. No speaker diarization.
- **Bilingual UI**: Switch between **English** and **繁體中文** instantly in **⚙ Settings**.
- **OS-Level & Per-App Audio Capture (Process Loopback)**: Capture either overall system output OR target a specific app/browser (e.g., `brave.exe`, `chrome.exe`, `Zoom.exe`, `ms-teams.exe`) via Windows Process Loopback — isolates background noise and works even when **Windows Master Mute (🔇) is ON**!
- **High-Contrast Floating Overlay**: Always-on-top, translucent, draggable, resizable, with Minimize (`—`) and Maximize/Restore (`□`) controls.
- **Auto-Saved & Exportable Transcripts**: Auto-saves every utterance to `transcripts/transcript_YYYYMMDD_HHMMSS.md` and exports to **Markdown (`.md`)**, **Plain Text (`.txt`)**, or **SRT (`.srt`)**.
- **Domain Glossary**: Add custom acronyms, product names, or terminology to improve translation accuracy.

### Quick Start

#### Option A: Download from GitHub Releases (Recommended)

1. Go to the **[Releases](https://github.com/cheletomaleche/live-subtitle-translator/releases)** page and download either:
   - **`LiveMeetingTranslator-v1.5.7.exe`** — standalone Windows executable (no Python required), or
   - **`live-subtitle-translator-v1.5.7-package.zip`** — portable package with one-click `start_translator.bat`.
2. Double-click `LiveMeetingTranslator-v1.5.7.exe` (or unzip and double-click `start_translator.bat`), then follow **Step 3** below to enter your API key.

> [!NOTE]
> **Windows SmartScreen ("Windows protected your PC" / "Unknown publisher")**
> Because `LiveMeetingTranslator-v1.5.7.exe` is an unsigned open-source build compiled publicly via [GitHub Actions](https://github.com/cheletomaleche/live-subtitle-translator/actions), Windows Defender SmartScreen will warn on first launch. To continue running:
> 1. Click **More info** (其他資訊) on the warning popup.
> 2. Click **Run anyway** (仍要執行).
>
> *(Alternatively, right-click `LiveMeetingTranslator-v1.5.7.exe` → **Properties** → check **Unblock** → **OK**, or run directly from the readable Python source in the `.zip` package.)*

#### Option B: Run from Python Source

#### 1. Setup Environment

```powershell
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
```

#### 2. Launch

Double-click **`start_translator.bat`** in File Explorer (launches without a terminal window), or run:

```powershell
.\.venv\Scripts\python.exe main.py
```

#### 3. Configure API Key & Start

1. Click **⚙ Settings** in the top bar.
2. Choose your **UI Language** (`English` or `繁體中文`).
3. Select your **AI Provider** (`Google Gemini`, `OpenAI (GPT)`, or `Anthropic (Claude)`) and **Model**.
4. Paste your API key and click **Save** (stored locally in `.env`).
5. Click **▶ Start** to begin live subtitles and translation.


### Revision Log

- **v1.5.7 (2026-12-24)** — Added **🗑 Reset usage** button (with confirmation prompt) inside the Token Usage Dashboard to clear local `usage_stats.json` and immediately reset both the dashboard and live in-call usage bar; added Windows SmartScreen run-anyway guide to README.
- **v1.5.6 (2026-12-23)** — Warning alert dialogs for missing/invalid API keys and all anomalies: clicking **▶ Start** without an API key (or with an invalid key format) pops up a warning dialog with a direct **Open ⚙ Settings** button; Settings validates key format on Save; runtime API/audio errors, prolonged silence/mute alerts, AI meeting minutes fallback errors, export/autosave errors, and uncaught main/thread exceptions all display sanitized warning dialogs (with deduplication/cooldown and `AIza`/`sk-`/`AQ.` key masking).
- **v1.5.5 (2026-12-23)** — Windows Process Loopback Depth ≥ 2 fix (`resolve_process_loopback_pid` + dynamic hot-retargeting + all-endpoint audio session detection) so WebView2 comms apps (Muse, WhatsApp, Teams) capture cleanly even when Windows is muted; Auto mode prioritizes actively playing apps across brands. Default model set to `gemini-3.5-live-translate-preview`; AI meeting minutes upgraded to `gemini-3.5-flash-lite` (no leaked raw error comments). Filtered audio source list to reasonable comms/browser/media apps. Full 3-page UX polish: Cambria (Latin) + Microsoft JhengHei (CJK) font stack, high-contrast buttons, 8-edge + corner resize on all pages with crisp arrow cursor over controls, Alt+Tab unlocked by default, ⚙ Settings in every header (live-editable with seamless stream reconnect), separate original/translated font sizes (default 12pt) & theme-harmonized customizable colors, continuous Live Translate streaming (fixes skipped translations) + automatic paragraph segmentation, real-time delta token usage bar, Pause/Resume button, Discard (delete files) button on Results, closing translation/results panels returns to main setup page (only closing main setup exits the app), every exported file (`.md`/`.txt`/`.srt`/minutes/audio `.wav` & session files) includes date and time (`YYYYMMDD_HHMMSS`), and `start_translator.bat` reuses installed Python / shared `.venv`.
- **v1.5.4 (2026-12-22)** — Process Loopback silent-stream fix: native-format capture (48 kHz stereo float/PCM, converted to 16 kHz mono in-app) instead of 16 kHz mono + AUTOCONVERTPCM, which could activate yet deliver silence; apps with an active audio session are marked 🔊 and preferred in auto mode; mini window shows capture PID + live RMS meter + format.
- **v1.5.3 (2026-12-22)** — Real-device exe names: supervisor's Windows test showed the Muse app runs as `Muse.Root.exe` and WhatsApp as `WhatsApp.Root.exe`, which auto capture did not recognise, so it fell back to post-volume system loopback and heard silence while muted. Auto per-app matching now covers `Muse.Root.exe` / `WhatsApp.Root.exe` and the `*.Root.exe` form of any known brand (unknown brands still match nothing), with Muse ranked before browsers; the Settings app list and tray enumeration recognise the same names.
- **v1.5.2 (2026-12-22)** — Mute-proof capture: Windows auto mode now prefers per-app Process Loopback (Muse / LINE / WhatsApp / Telegram / Zoom / Teams / Discord / Slack / browsers) which taps pre-volume audio, so capture works while Windows output is muted; system WASAPI loopback (post-volume, silent when muted) is only the fallback when no known app is running or per-app activation fails, and is labelled volume-dependent in Settings and the status line. Adaptive speech gate + automatic gain (`audio_levels.py`) replaces the fixed RMS threshold on every capture path: low-level speech is normalised to a recognisable level instead of being discarded, pure silence/steady noise is never amplified or sent to the API. Long total silence shows an in-window hint (muted / volume too low / wrong device or app) instead of waiting forever.
- **v1.5.1 (2026-12-22)** — Windows flash-crash fix (merged): all PortAudio lifecycle calls (create / enumerate / open / start / stop / close / terminate) run on one dedicated hub thread sharing a single refcounted PyAudio instance, so dual-track start no longer initializes pyaudiowpatch from two threads at once (the crash.log access-violation root cause) and WASAPI COM affinity stays on the initializing thread; microphone capture is non-blocking `stream_callback` mode and blocking reads never enter the hub; hub calls time out (default 10 s) with a reported error instead of hanging the caller; acquire failures report via `on_error`; macOS plain-`pyaudio` fallback + `paWASAPI` capability check; crash-guard faulthandler stream kept alive. Window controls: mini window gains — / □ / ✕ (glyph/tooltip sync), Settings / Token dialogs get native minimize/maximize/close flags, pin toggle preserves maximized state.
- **v1.5.0 (2026-12-22)** — Layout revision (approved previews, lavender default): pre-call package-card setup page (five cards with recording/transcript/translation/AI-minutes ticks and sent-out tags, Settings / Token usage / Theme entries, AI-minutes notice, call source, target language, platform status); in-call mini window running only the selected package with live Token in/out/calls usage bar (no money; package 1 shows none; 4/5 labelled "Capturing (no audio file)"); results page (transcript + translation | AI minutes, export transcript/minutes/audio, clear, back to setup); translation language pair (source auto-detect -> target, separate from UI language); War Room four themes paper/midnight/sage/lavender synced across pages, provider/model locked while capturing; Token dashboard with usage counts only (session/today/all-time/by-feature/by-model, local `usage_stats.json`, text-volume estimation flagged when the provider returns no usage metadata, AI-minutes calls recorded). UI not yet verified on a real device — see `TESTING_T019.md`.
  - Mini-window usage bar labels estimated counts inline: "Token in X · out Y · N calls (estimated)".
  - Crash guard: connection errors never crash the window, API keys are masked in errors, crashes log to crash.log.
- **v1.4.0 (2026-12-22)** — AI meeting minutes by default for packages 2/3/4/5 (key points / decisions / action items / open questions in the transcript's main language, chunked + merged for long transcripts; local extract only as a clearly-labelled non-AI fallback; package 1 gets no minutes; in-app notice that the transcript is sent to the selected provider and may cost API fees, and that 4/5 keeping no audio does not keep the transcript on-device). Cross-platform layer for Mac/Windows/Linux: portable UI/packages/minutes/export, Windows WASAPI + Process Loopback unchanged, Linux system-monitor capture via PipeWire/PulseAudio `parec` (no per-app), macOS capture not implemented and unverified (ScreenCaptureKit helper or virtual device still needed); `VERIFICATION_MATRIX.md` tracks OS × app × package status and sales copy promises nothing unverified.
- **v1.3.0 (2026-12-22)** — Package edition: five session packages (record / transcript / translation combinations); recording privacy reminder on every recording start for packages 1/2/3, none for 4/5; dual-track time-aligned recording (remote + microphone + mixed WAV); live transcript/translation plus final transcript, local extractive summary, and end-of-session choice of text/audio/summary; LINE/WhatsApp/Telegram/Muse added as per-app capture candidates (step-by-step verification on Windows still pending — sales copy does not promise unverified capture).

### Troubleshooting

#### "Windows protected your PC" (SmartScreen warning) when opening `LiveMeetingTranslator.exe`
This open-source executable is built transparently by GitHub Actions without a paid commercial Code Signing Certificate, so Windows displays **Publisher: Unknown publisher** on first launch:
1. Click **More info** → **Run anyway** to proceed.
2. To unblock permanently before launching: right-click `LiveMeetingTranslator.exe` → **Properties** → check **Unblock** at the bottom → **OK**.
3. Prefer not to run an unsigned `.exe`? Download the portable `.zip` or clone the repository and inspect/run the Python source via `start_translator.bat`.

#### No subtitles appear when playing YouTube / browser / meeting audio
1. **Windows Master Mute is ON (🔇)**: since v1.5.2 auto mode prefers per-app Process Loopback (pre-volume), so muted output still captures when a known call app (Muse / LINE / WhatsApp / Telegram / ...) is running. Only the system-loopback fallback is post-volume and hears silence when muted; if the status line says "System loopback · volume-dependent", unmute, raise the volume, or pick a 🎯 app in **⚙ Settings → Audio Source**. Long total silence shows a hint in the mini window.
2. **Want silent mode (no speaker sound) while still capturing subtitles?**: keep Windows muted and let auto mode capture the app directly, or select the 🎯 app explicitly in **⚙ Settings → Audio Source**.
3. **Switched between Speakers / Headphones / Bluetooth mid-session**: Click **⏹ Stop → ▶ Start** so the app re-detects your current default output device, or pick it manually in **⚙ Settings → Audio Source**.
4. **Browser routed to a different device in Windows Volume Mixer**: Check **Windows Settings → System → Sound → Volume mixer** and make sure your browser or meeting app outputs to the same device selected in **⚙ Settings**.

---

## 繁體中文

這是一款系統層級、跨平台的即時雙語字幕懸浮工具，適用於 **Zoom、Microsoft Teams、Google Meet、瀏覽器、YouTube** 或任何 Windows 音訊來源。

透過 **Windows WASAPI Loopback** 直接擷取系統輸出音訊（不需安裝瀏覽器外掛或虛擬音效卡），並支援 **Google Gemini Live API**、**OpenAI (GPT)** 與 **Anthropic (Claude)**，同時提供 **繁體中文 / English** 雙語介面即時切換。

### 介面截圖預覽

#### 1. 主畫面 — 五種通話套餐一目了然
通話前直接選擇是否錄音、逐字稿、即時翻譯與 AI 會議紀要，以及資料是否外送：

![主畫面套餐選擇（繁體中文）](docs/screenshots/01_setup_zh.png)

#### 2. 即時雙語翻譯視窗
高對比原文與譯文、自動分段、暫停／繼續鍵、即時 Token 用量條與音訊擷取診斷（PID＋電平表）：

![即時雙語字幕（繁體中文）](docs/screenshots/02_live_translation_zh.png)

#### 3. 通話結束 — 完整逐字稿與 AI 會議紀要
左側雙語逐字稿、右側自動彙整會議重點／決議／待辦事項，支援自動附日期時間戳的 `.md`／`.txt`／`.srt`／`.wav` 匯出與「捨棄（刪除檔案）」：

![通話結束與 AI 會議紀要（繁體中文）](docs/screenshots/03_results_minutes_zh.png)

#### 4. 設定視窗（通話中可即時調整）
支援中英介面切換、AI 供應商與模型、靜音可抓的指定程式音源、原文／譯文獨立字體大小與選色、主題與領域詞彙表：

![設定視窗（繁體中文）](docs/screenshots/04_settings_zh.png)

### 功能特色

- **支援多家 AI 供應商**：
  - **Google Gemini**（`GEMINI_API_KEY`）：透過 Gemini Live API 原生低延遲音訊串流（預設 `gemini-3.5-live-translate-preview`，支援 `gemini-4-live-translate`、`gemini-live-1`、`gemini-4-live`、`gemini-3.8-live`）
  - **OpenAI (GPT)**（`OPENAI_API_KEY`）：採用 `gpt-4o-mini-transcribe` 語音轉文字 ＋ GPT 即時串流翻譯（支援 `gpt-4o-mini`、`gpt-4.1-mini`、`gpt-4o`、`gpt-4.1`）
  - **Anthropic (Claude)**（`ANTHROPIC_API_KEY`）：內建免費語音辨識（若同時設定 `OPENAI_API_KEY` 則自動改用 OpenAI Whisper）＋ Claude 即時串流翻譯（支援 `claude-3-5-haiku-latest`、`claude-sonnet-4-20250514`、`claude-3-7-sonnet-latest`）
- **新版面＋Token 用量（v1.5.0）**：通話前五張套餐卡片設定畫面（每種套餐錄不錄音、有沒有翻譯、逐字稿會不會外送，一眼看清）；通話中迷你小窗只執行所選 package（譯文為主、原文小字），常駐即時 Token in／out／呼叫次數用量條（套餐 2/3/4/5；套餐 1 不顯示，4/5 標「擷取中（不存音檔）」）；通話後結果畫面左逐字稿＋翻譯、右 AI 會議紀要，附匯出鈕。War Room 四主題（paper／midnight／sage／lavender，預設 lavender）同步設定頁／小窗／結果頁。Token dashboard 只顯示用量次數（本次 session／今日／累計／依功能／依模型，本機 `usage_stats.json` 保存）——不顯示預估金額、價格或預算；供應商串流未回 usage metadata 時以文字量估算並註明。
- **AI 會議紀要（v1.4.0）**：套餐 2/3/4/5 結束時用你選的供應商／API Key 產生 AI 會議紀要（重點／決議／待辦／待確認，語言跟逐字稿原文；長逐字稿分段產生再合併）。逐字稿會送到該供應商、可能產生 API 費用——套餐 4/5 不存音檔不代表逐字稿不送出本機。無 Key、離線或 AI 失敗時退回本機重點節錄並明標「非 AI 會議紀要」；套餐 1 不產生紀要。
- **Mac／Windows／Linux（v1.4.0）**：介面、套餐、逐字稿／翻譯、AI 紀要與匯出可跨平台；擷取依系統而異：Windows＝WASAPI＋指定程式 Process Loopback；Linux＝PipeWire/PulseAudio monitor（`parec`，只抓系統音、不支援指定程式）；macOS 擷取**尚未實作、未驗證**（需 ScreenCaptureKit 輔助程式或虛擬音效裝置）。見 `VERIFICATION_MATRIX.md`，實機測過才算支援。
- **五種套餐（v1.3.0）**：1) 只錄音 2) 錄音＋逐字稿 3) 錄音＋逐字稿＋翻譯 4) 逐字稿（不存音檔）5) 逐字稿＋翻譯（不存音檔）。含錄音套餐每次開始前跳隱私提醒（確認才錄、取消不錄、不設「不再顯示」）；雙軌錄音（對方程式／系統音＋麥克風，時間對齊 WAV＋混合檔）；結束時自選文字／音檔／AI 會議紀要複製出來。不做說話人辨識。
- **中英介面自由切換**：在 **⚙ 設定** 中可隨時切換 **繁體中文** 與 **English** 介面。
- **系統整體＋指定程式擷取（Process Loopback）**：支援擷取系統整體輸出，或直接指定單一程式／瀏覽器（如 `brave.exe`、`chrome.exe`、`Zoom.exe`、`ms-teams.exe`），徹底隔離系統通知音，且**即使 Windows 主喇叭靜音（🔇）依然可以擷取翻譯**！
- **高對比懸浮字幕視窗**：置頂半透明視窗、可自由拖曳與調整大小，並附帶縮小至工作列（`—`）與放大／還原（`□`）按鈕；原文與譯文採高對比配色顯示。
- **逐字稿自動備份與匯出**：每句完成皆會即時寫入 `transcripts/transcript_YYYYMMDD_HHMMSS.md` 防止遺失，並可隨時匯出為 **Markdown (`.md`)**、**純文字 (`.txt`)** 或 **SRT 字幕檔 (`.srt`)**。
- **領域詞彙表（Glossary）**：可自訂專有名詞、公司縮寫或人名對照，大幅提升會議翻譯準確率。

### 快速開始

#### 方式 A：直接從 GitHub Releases 下載（推薦）

1. 前往右側 **[Releases](https://github.com/cheletomaleche/live-subtitle-translator/releases)** 頁面下載以下任一版本：
   - **`LiveMeetingTranslator-v1.5.7.exe`** — 免安裝 Windows 單一執行檔（不需安裝 Python），或
   - **`live-subtitle-translator-v1.5.7-package.zip`** — 可攜安裝壓縮包（解壓後雙擊 `start_translator.bat` 一鍵啟動）。
2. 啟動後依照下方 **步驟 3** 輸入你的 API Key 即可開始使用。

> [!NOTE]
> **Windows SmartScreen 警告（「Windows 已保護您的電腦」／「不明的發行者」）**
> 由於 `LiveMeetingTranslator-v1.5.7.exe` 是透過 [GitHub Actions](https://github.com/cheletomaleche/live-subtitle-translator/actions) 公開編譯的開源執行檔，未購買付費商業程式碼簽章憑證，首次執行時 Windows 會跳出保護提示。請依以下步驟繼續執行：
> 1. 在藍色警告視窗中點擊 **「其他資訊」（More info）**。
> 2. 點擊下方出現的 **「仍要執行」（Run anyway）** 即可正常開啟。
>
> *（若希望永久解除提示：對 `LiveMeetingTranslator-v1.5.7.exe` 按右鍵 → **內容** → 勾選最下方的 **解除封鎖** → **確定**；或改用可攜 `.zip` 原始碼版直接執行 `start_translator.bat`。）*

#### 方式 B：從 Python 原始碼執行

#### 1. 建立 Python 環境

```powershell
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
```

#### 2. 啟動程式

直接於檔案總管雙擊 **`start_translator.bat`** 即可開啟（不會跳出黑色終端機視窗），或於終端機執行：

```powershell
.\.venv\Scripts\python.exe main.py
```

#### 3. 設定 API Key 並開始使用

1. 點擊視窗右上角 **⚙ 設定**。
2. 選擇 **介面語言**（`繁體中文` 或 `English`）。
3. 選擇 **AI 供應商**（`Google Gemini`、`OpenAI (GPT)` 或 `Anthropic (Claude)`）與對應 **模型**。
4. 貼上你的 API Key 並按下 **Save**（會儲存於本機 `.env`，不會被上傳至 Git）。
5. 點擊 **▶ 開始** 即可開始擷取系統音訊並顯示即時雙語字幕。

### 常見問題與排除（Troubleshooting）

#### 執行 `LiveMeetingTranslator.exe` 時出現「Windows 已保護您的電腦」（SmartScreen 警告）
本工具為公開原始碼、由 GitHub Actions 自動編譯上架，未購買付費商業程式碼簽章（Code Signing Certificate），因此 Windows 首次啟動會顯示「不明的發行者」：
1. 點擊警告畫面上的 **「其他資訊」（More info）** → **「仍要執行」（Run anyway）** 即可繼續執行。
2. 或於啟動前對 `LiveMeetingTranslator.exe` 按右鍵 → **內容** → 勾選底部的 **解除封鎖（Unblock）** → **確定**。
3. 若不希望執行未簽章 `.exe`，可直接下載可攜 `.zip` 壓縮包或 `git clone`，自行檢視 Python 原始碼並雙擊 `start_translator.bat` 執行。

#### 播放 YouTube / 瀏覽器 / 會議聲音時沒有出現字幕
1. **Windows 系統主喇叭處於靜音（🔇）**：v1.5.2 起自動模式優先指定程式 Process Loopback（音量前訊號），已知通話程式（Muse／LINE／WhatsApp／Telegram 等）執行中時靜音也抓得到。只有系統 loopback 備援是音量後訊號、靜音即全零；狀態列若顯示「System loopback · volume-dependent」，請解除靜音／調高音量，或到 **⚙ 設定 → 擷取音訊來源** 改選 🎯 指定程式。長時間全靜音小窗會跳提示。
2. **希望電腦完全安靜不出聲、但照樣擷取字幕**：保持 Windows 靜音，讓自動模式直接擷取程式，或在 **⚙ 設定 → 擷取音訊來源** 明確選 🎯 指定程式。
3. **翻譯中途切換了輸出裝置（喇叭 ↔ 耳機／藍牙）**：按一下 **⏹ 停止 → ▶ 開始** 重新偵測目前預設輸出裝置，或在 **⚙ 設定 → 擷取音訊來源** 手動切換。
4. **瀏覽器在音量混音程式被指定到不同裝置**：請檢查 **Windows 設定 → 系統 → 音效 → 音量混音程式**，確認瀏覽器或會議軟體的輸出裝置與本工具設定的擷取來源一致。

### 版本紀錄（Revision Log）

- **v1.5.7（2026-12-24）** — Token 額度 Dashboard 新增 **「🗑 重置紀錄」** 按鈕（附二次確認視窗），可一鍵清除本機 `usage_stats.json` 並即時更新 Dashboard 與即時用量條；README 補上 Windows SmartScreen 繼續執行說明。
- **v1.5.6（2026-12-23）** — 新增未填寫 API Key 與全系統異常警告彈窗：未填 API Key（或格式異常）按下「▶ 開始」會立刻跳出警告視窗並附「前往 ⚙ 設定」按鈕；設定儲存時同步驗證金鑰格式；執行期 API／音訊異常、長時間無音訊、AI 會議紀要失敗降級、匯出／自動存檔錯誤及未捕捉例外，均會自動遮蔽金鑰並跳出防洗版警告提醒。
- **v1.5.5（2026-12-23）** — 修復 Windows Process Loopback 第 2 層孫程序無聲問題（`resolve_process_loopback_pid` 下鑽解析＋動態熱切換＋跨全端點音訊 session 偵測），讓 Muse／WhatsApp／Teams 等 WebView2 通訊軟體靜音也能抓取；自動模式跨品牌優先正在播放音訊的程式。預設模型改為 `gemini-3.5-live-translate-preview`；AI 會議紀要升級為 `gemini-3.5-flash-lite`（不再出現原始錯誤註解）。精簡音訊來源清單為合理通訊／瀏覽器／影音程式。三頁全面優化：中字微軟正黑體＋拉丁文字 Cambria、高對比按鈕、三頁全方向縮放（按鈕維持箭頭游標）、預設不鎖定置頂讓 Alt+Tab 正常切換、三頁頭部皆提供 ⚙ 設定（通話中可直接即時調整並無縫重連）、原文／譯文獨立字體大小（預設 12pt）與主題對比色自訂、連續串流修正跳針問題＋自動切段落、即時 Token 用量更新、暫停／繼續鍵、通話結束頁新增「捨棄（刪除檔案）」鍵、關閉翻譯窗格或通話結束窗格自動回到主窗格（僅關閉主窗格才結束程式）、所有匯出檔案（逐字稿 `.md`/`.txt`/`.srt`、會議紀要 `.md`/`.txt`、錄音 `.wav` 與工作階段檔）均自動加上日期與時間（`YYYYMMDD_HHMMSS`），以及 `start_translator.bat` 優先共用系統 Python／共用 `.venv` 實現秒開。
- **v1.5.4（2026-12-22）** — Process Loopback 無聲串流修復：改原生格式擷取（48 kHz 立體聲 float／PCM，程式內轉 16 kHz mono），不再用可能啟用成功卻送靜音的 16 kHz mono＋AUTOCONVERTPCM；有 active 音訊 session 的程式標 🔊 並在自動模式優先；小窗顯示擷取 PID＋即時 RMS 電平＋格式。
- **v1.5.3（2026-12-22）** — 實機執行檔名：監督者 Windows 實測顯示 Muse 是 `Muse.Root.exe`、WhatsApp 是 `WhatsApp.Root.exe`，自動擷取先前不認得，退回音量後訊號的系統 loopback、靜音時抓不到。自動指定程式比對現在涵蓋 `Muse.Root.exe`／`WhatsApp.Root.exe` 與所有已知品牌的 `*.Root.exe` 形式（未知品牌仍不誤抓），Muse 優先於瀏覽器；設定程式清單與系統匣列舉同步認得這些名稱。
- **v1.5.2（2026-12-22）** — 靜音可抓：Windows 自動模式優先指定程式 Process Loopback（Muse／LINE／WhatsApp／Telegram／Zoom／Teams／Discord／Slack／瀏覽器），抓音量前訊號，Windows 靜音也擷取得到；系統 WASAPI loopback（音量後訊號，靜音即全零）只在找不到已知程式或指定程式啟動失敗時當備援，設定與狀態列明示受音量影響。自適應語音閘門＋自動增益（`audio_levels.py`）取代所有擷取路徑的固定 RMS 門檻：低電平語音正規化到可辨識電平、不再被丟棄；純靜音／穩定噪音不放大、不送 API。長時間全靜音時小窗提示（可能靜音／音量太低／抓錯裝置或程式），不再無聲等待。
- **v1.5.1（2026-12-22）** — Windows 閃退修復（合併版）：所有 PortAudio 生命週期呼叫（建立／列舉／開啟／啟動／停止／關閉／terminate）改走單一專屬 hub 執行緒、共用一個引用計數的 PyAudio 實例，雙軌啟動不再兩個執行緒併發初始化 pyaudiowpatch（crash.log 抓到的 access violation 根因），WASAPI COM 親和性也留在初始化執行緒；麥克風改非阻塞 `stream_callback` 擷取，阻塞讀取不進 hub；hub 呼叫 timeout（預設 10 秒）回報錯誤、不卡死呼叫端；acquire 失敗走 `on_error` 回報；macOS 一般 `pyaudio` fallback＋`paWASAPI` 能力檢查；crash guard faulthandler 串流保活。視窗控制鍵：小窗加上 — / □ / ✕（圖示／tooltip 同步），設定／Token 彈窗加原生最小化／最大化／關閉 flags，pin 切換保留最大化狀態。
- **v1.5.0（2026-12-22）** — 版面修訂（照核可預覽，lavender 預設）：通話前套餐卡片設定畫面（五卡含錄音／逐字稿／翻譯／AI 紀要勾選與外送標籤、設定／Token 額度／主題入口、AI 紀要提醒條、通話來源、目標語言、平台狀態）；通話中迷你小窗只執行所選 package，常駐即時 Token in／out／呼叫次數用量條（無金額；套餐 1 不顯示；4/5 標「擷取中（不存音檔）」）；結果畫面（逐字稿＋翻譯｜AI 紀要、匯出逐字稿／紀要／音檔、清除、回設定）；翻譯語言對（來源自動→目標，與介面語言分開）；War Room 四主題 paper／midnight／sage／lavender 跨頁同步，擷取中供應商／模型鎖定；Token dashboard 只顯示用量（本次／今日／累計／依功能／依模型，本機 `usage_stats.json`，供應商未回 usage metadata 時文字量估算並註明，AI 紀要呼叫也記錄）。UI 尚未實機驗證，見 `TESTING_T019.md`。
  - 迷你小窗用量條加上估算標記：「Token in X · out Y · 呼叫 N 次（估算）」。
  - Crash guard：連線錯誤不讓視窗崩潰、錯誤訊息遮蔽 API key、崩潰寫入 crash.log。
- **v1.4.0（2026-12-22）** — 套餐 2/3/4/5 預設 AI 會議紀要（重點／決議／待辦／待確認，語言跟逐字稿原文，長逐字稿分段＋合併；本機節錄只作明標「非 AI」的備援；套餐 1 不產生紀要；介面明示逐字稿會送到所選供應商、可能產生 API 費用，且 4/5 不存音檔不代表逐字稿不送出本機）。Mac／Windows／Linux 跨平台層：介面／套餐／紀要／匯出可攜，Windows WASAPI＋Process Loopback 不變，Linux 以 PipeWire/PulseAudio `parec` 抓系統 monitor（不支援指定程式），macOS 擷取未實作、未驗證（待 ScreenCaptureKit 輔助程式或虛擬裝置）；`VERIFICATION_MATRIX.md` 追蹤系統×程式×套餐狀態，販售文案不承諾未驗證功能。
- **v1.3.0（2026-12-22）** — 套餐版：五種套餐（錄音／逐字稿／翻譯組合）；套餐 1/2/3 每次開始錄音前跳隱私提醒、4/5 不跳；雙軌時間對齊錄音（對方軌＋麥克風軌＋混合 WAV）；即時逐字稿／翻譯＋結束定稿、本機擷取式摘要、結束自選文字／音檔／摘要；LINE／WhatsApp／Telegram／Muse 加入指定程式擷取候選（Windows 逐步驗證待實測，販售文案不承諾未驗證擷取）。
