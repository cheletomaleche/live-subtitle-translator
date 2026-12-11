# Live Meeting Subtitle Translator | 即時會議翻譯字幕工具

[English](#english) | [繁體中文](#繁體中文)

---

## English

A system-level, cross-platform real-time bilingual subtitle overlay for **Zoom, Microsoft Teams, Google Meet, browsers, YouTube**, or any Windows audio source.

It captures system output audio directly via **Windows WASAPI Loopback** (no browser extensions or virtual audio cables required) and supports **Google Gemini Live API**, **OpenAI (GPT)**, and **Anthropic (Claude)** with a switchable **English / Traditional Chinese** interface.

### Features

- **Multi-Provider AI Support**:
  - **Google Gemini** (`GEMINI_API_KEY`): Native low-latency audio streaming via Gemini Live API (`gemini-3.8-live`, `gemini-4-live`, `gemini-4-live-translate`, etc.)
  - **OpenAI (GPT)** (`OPENAI_API_KEY`): `gpt-4o-mini-transcribe` STT + streaming GPT translation (`gpt-4o-mini`, `gpt-4.1-mini`, `gpt-4o`, `gpt-4.1`)
  - **Anthropic (Claude)** (`ANTHROPIC_API_KEY`): Speech-to-Text (built-in free ASR, or OpenAI Whisper if `OPENAI_API_KEY` is also configured) + streaming Claude translation (`claude-3-5-haiku-latest`, `claude-sonnet-4-20250514`, `claude-3-7-sonnet-latest`)
- **Bilingual UI**: Switch between **English** and **繁體中文** instantly in **⚙ Settings**.
- **OS-Level & Per-App Audio Capture (Process Loopback)**: Capture either overall system output OR target a specific app/browser (e.g., `brave.exe`, `chrome.exe`, `Zoom.exe`, `ms-teams.exe`) via Windows Process Loopback — isolates background noise and works even when **Windows Master Mute (🔇) is ON**!
- **High-Contrast Floating Overlay**: Always-on-top, translucent, draggable, resizable, with Minimize (`—`) and Maximize/Restore (`□`) controls.
- **Auto-Saved & Exportable Transcripts**: Auto-saves every utterance to `transcripts/transcript_YYYYMMDD_HHMMSS.md` and exports to **Markdown (`.md`)**, **Plain Text (`.txt`)**, or **SRT (`.srt`)**.
- **Domain Glossary**: Add custom acronyms, product names, or terminology to improve translation accuracy.

### Quick Start

#### Option A: Download Windows `.exe` (No Python Required)

1. Go to the **[Releases](https://github.com/cheletomaleche/live-subtitle-translator/releases)** page and download `LiveMeetingTranslator.exe`.
2. Double-click `LiveMeetingTranslator.exe` to launch, then follow **Step 3** below to enter your API key.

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

### Troubleshooting

#### No subtitles appear when playing YouTube / browser / meeting audio
1. **Windows Master Mute is ON (🔇)**: Windows WASAPI Loopback captures audio *after* the system master volume/mute control. If Windows output is muted, the captured signal is silent (`0`). **Unmute Windows** (or plug in headphones) and ensure the browser tab is not muted.
2. **Want silent mode (no speaker sound) while still capturing subtitles?**: Install a free virtual audio device such as [VB-Cable](https://vb-audio.com/Cable/), set your Windows or browser output to `CABLE Input` (your physical speakers stay completely silent), and select `CABLE Input [Loopback]` in **⚙ Settings → Audio Source**.
3. **Switched between Speakers / Headphones / Bluetooth mid-session**: Click **⏹ Stop → ▶ Start** so the app re-detects your current default output device, or pick it manually in **⚙ Settings → Audio Source**.
4. **Browser routed to a different device in Windows Volume Mixer**: Check **Windows Settings → System → Sound → Volume mixer** and make sure your browser or meeting app outputs to the same device selected in **⚙ Settings**.

---

## 繁體中文

這是一款系統層級、跨平台的即時雙語字幕懸浮工具，適用於 **Zoom、Microsoft Teams、Google Meet、瀏覽器、YouTube** 或任何 Windows 音訊來源。

透過 **Windows WASAPI Loopback** 直接擷取系統輸出音訊（不需安裝瀏覽器外掛或虛擬音效卡），並支援 **Google Gemini Live API**、**OpenAI (GPT)** 與 **Anthropic (Claude)**，同時提供 **繁體中文 / English** 雙語介面即時切換。

### 功能特色

- **支援多家 AI 供應商**：
  - **Google Gemini**（`GEMINI_API_KEY`）：透過 Gemini Live API 原生低延遲音訊串流（支援 `gemini-3.8-live`、`gemini-4-live`、`gemini-4-live-translate` 等模型）
  - **OpenAI (GPT)**（`OPENAI_API_KEY`）：採用 `gpt-4o-mini-transcribe` 語音轉文字 ＋ GPT 即時串流翻譯（支援 `gpt-4o-mini`、`gpt-4.1-mini`、`gpt-4o`、`gpt-4.1`）
  - **Anthropic (Claude)**（`ANTHROPIC_API_KEY`）：內建免費語音辨識（若同時設定 `OPENAI_API_KEY` 則自動改用 OpenAI Whisper）＋ Claude 即時串流翻譯（支援 `claude-3-5-haiku-latest`、`claude-sonnet-4-20250514`、`claude-3-7-sonnet-latest`）
- **中英介面自由切換**：在 **⚙ 設定** 中可隨時切換 **繁體中文** 與 **English** 介面。
- **系統整體＋指定程式擷取（Process Loopback）**：支援擷取系統整體輸出，或直接指定單一程式／瀏覽器（如 `brave.exe`、`chrome.exe`、`Zoom.exe`、`ms-teams.exe`），徹底隔離系統通知音，且**即使 Windows 主喇叭靜音（🔇）依然可以擷取翻譯**！
- **高對比懸浮字幕視窗**：置頂半透明視窗、可自由拖曳與調整大小，並附帶縮小至工作列（`—`）與放大／還原（`□`）按鈕；原文與譯文採高對比配色顯示。
- **逐字稿自動備份與匯出**：每句完成皆會即時寫入 `transcripts/transcript_YYYYMMDD_HHMMSS.md` 防止遺失，並可隨時匯出為 **Markdown (`.md`)**、**純文字 (`.txt`)** 或 **SRT 字幕檔 (`.srt`)**。
- **領域詞彙表（Glossary）**：可自訂專有名詞、公司縮寫或人名對照，大幅提升會議翻譯準確率。

### 快速開始

#### 方式 A：直接下載 Windows `.exe`（免安裝 Python）

1. 前往右側 **[Releases](https://github.com/cheletomaleche/live-subtitle-translator/releases)** 頁面下載 `LiveMeetingTranslator.exe`。
2. 直接雙擊執行，接著依照下方 **步驟 3** 輸入你的 API Key 即可開始使用。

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

#### 播放 YouTube / 瀏覽器 / 會議聲音時沒有出現字幕
1. **Windows 系統主喇叭處於靜音（🔇）**：Windows WASAPI Loopback 是在系統套用主音量與主靜音**之後**才擷取訊號；一旦右下角喇叭打叉靜音，程式收到的音源會全為 `0`。請先**解除 Windows 主喇叭靜音**（或插上耳機），並確認瀏覽器分頁本身沒有靜音。
2. **希望電腦完全安靜不出聲、但照樣擷取字幕**：可安裝免費虛擬音效卡 [VB-Cable](https://vb-audio.com/Cable/)，將 Windows（或瀏覽器）輸出切到 `CABLE Input`（實體喇叭不會出聲），再到工具的 **⚙ 設定 → 擷取音訊來源** 選取 `CABLE Input [Loopback]`，即可在無聲狀態下滿音量擷取字幕。
3. **翻譯中途切換了輸出裝置（喇叭 ↔ 耳機／藍牙）**：按一下 **⏹ 停止 → ▶ 開始** 重新偵測目前預設輸出裝置，或在 **⚙ 設定 → 擷取音訊來源** 手動切換。
4. **瀏覽器在音量混音程式被指定到不同裝置**：請檢查 **Windows 設定 → 系統 → 音效 → 音量混音程式**，確認瀏覽器或會議軟體的輸出裝置與本工具設定的擷取來源一致。
