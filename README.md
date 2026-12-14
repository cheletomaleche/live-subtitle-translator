# Live Meeting Subtitle Translator | 即時會議翻譯字幕工具

[English](#english) | [繁體中文](#繁體中文)

---

## English

A system-level, cross-platform real-time bilingual subtitle overlay for **Zoom, Microsoft Teams, Google Meet, browsers, YouTube**, or any Windows audio source.

It captures system output audio directly via **Windows WASAPI Loopback** (no browser extensions or virtual audio cables required) and supports **Google Gemini Live API**, **OpenAI (GPT)**, and **Anthropic (Claude)** with a switchable **English / Traditional Chinese / Spanish** interface.

### Features

- **Multi-Provider AI Support**:
  - **Google Gemini** (`GEMINI_API_KEY`):
    - **Live Mode**: Native ultra-low-latency audio streaming via Gemini Live API (`gemini-4-live` default, `gemini-4-live-translate`, `gemini-3.8-live`, etc.) with gentle context window compression (`trigger=5000`, `target=1800`)
    - **Budget Mode**: Segmented `generateContent` JSON text translation (`gemini-3.5-flash-lite`, `gemini-3.5-flash`) with 2-segment context — zero audio output tokens, no compounding re-billing
  - **OpenAI (GPT)** (`OPENAI_API_KEY`): `gpt-4o-mini-transcribe` STT + streaming GPT translation (`gpt-4o-mini`, `gpt-4.1-mini`, `gpt-4o`, `gpt-4.1`)
  - **Anthropic (Claude)** (`ANTHROPIC_API_KEY`): Speech-to-Text (built-in free ASR, or OpenAI Whisper if `OPENAI_API_KEY` is also configured) + streaming Claude translation (`claude-3-5-haiku-latest`, `claude-sonnet-4-20250514`, `claude-3-7-sonnet-latest`)
- **Live Token Counter & Multi-Currency Usage Dashboard**: Real-time session Input/Output/Total tokens & request counter next to **▶ Start**, plus a persistent per-model **📊 Usage Dashboard** tab in **⚙ Settings** with switchable **TWD (`NT$`) / USD (`$`) / EUR (`€`)** estimated cost display and multi-currency hover tooltips.
- **Cyberpunk (Neon Noir) Default Theme, Dark / Light & Trilingual UI**: Ships with the **⚡ Cyberpunk (Neon Noir)** HUD theme by default, while keeping native **🌙 Dark** and **☀️ Light** themes plus **English** / **繁體中文** / **Español** instantly switchable in **⚙ Settings**.
- **OS-Level & Per-App Audio Capture (Process Loopback + Adaptive VAD)**: Capture overall system output OR target a specific app/browser (e.g., `brave.exe`, `chrome.exe`, `Zoom.exe`, `ms-teams.exe`) via Windows Process Loopback — works even when **Windows Master Mute (🔇) is ON**, with an **Adaptive VAD Gate** (300ms pre-roll + 450ms hangover) that suppresses silence and background noise completely.
- **Equal-Size High-Contrast Floating Overlay**: Always-on-top, translucent, draggable, resizable, with Minimize (`—`) and Maximize/Restore (`□`) controls; Original and Translated subtitles share the exact same font size with theme-aware high-contrast colors.
- **Auto-Saved & Exportable Transcripts**: Auto-saves every utterance (with 12s/20s auto-segmentation for continuous speech) to `transcripts/transcript_YYYYMMDD_HHMMSS.md` and exports to **Markdown (`.md`)**, **Plain Text (`.txt`)**, or **SRT (`.srt`)**.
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
2. Choose your **UI Language** (`English`, `繁體中文`, or `Español`).
3. Select your **AI Provider** (`Google Gemini`, `OpenAI (GPT)`, or `Anthropic (Claude)`) and **Model**.
4. Paste your API key and click **Save** (stored locally in `.env`).
5. Click **▶ Start** to begin live subtitles and translation.

### Troubleshooting

#### No subtitles appear when playing YouTube / browser / meeting audio
1. **Windows Master Mute is ON (🔇)**: Windows WASAPI Loopback captures audio *after* the system master volume/mute control. If Windows output is muted, the captured signal is silent (`0`). **Unmute Windows** (or plug in headphones) and ensure the browser tab is not muted.
2. **Want silent mode (no speaker sound) while still capturing subtitles?**: Install a free virtual audio device such as [VB-Cable](https://vb-audio.com/Cable/), set your Windows or browser output to `CABLE Input` (your physical speakers stay completely silent), and select `CABLE Input [Loopback]` in **⚙ Settings → Audio Source**.
3. **Switched between Speakers / Headphones / Bluetooth mid-session**: Click **⏹ Stop → ▶ Start** so the app re-detects your current default output device, or pick it manually in **⚙ Settings → Audio Source**.
4. **Browser routed to a different device in Windows Volume Mixer**: Check **Windows Settings → System → Sound → Volume mixer** and make sure your browser or meeting app outputs to the same device selected in **⚙ Settings**.

### Release History

See [CHANGELOG.md](./CHANGELOG.md) for full details.

- **v1.5.0** *(2026-12-15)* — Added **Spanish (`Español`)** UI localization alongside English and Traditional Chinese; added **USD (`$`)** and **EUR (`€`)** estimated API cost calculation with a persistent currency switcher (`TWD` / `USD` / `EUR`, saved to `.env` `COST_CURRENCY`) and 3-currency reference tooltips in the Usage Dashboard.
- **v1.4.0** *(2026-12-14)* — Added **⚡ Cyberpunk (Neon Noir)** as the new default theme (custom obsidian glass HUD, electric cyan/magenta accents & corner brackets, micro-scanlines, neon-yellow Token Counter & Est. Cost card, and equal-size high-contrast `[Original]`/`[Translated]` rails) while keeping native **🌙 Dark** and **☀️ Light** panels intact and selectable in Settings.
- **v1.3.1** *(2026-12-14)* — Fixed Gemini Live API token double-counting by tracking per-session cumulative deltas (and counting 1 request per Live session); added **Est. Cost (NT$)** summary card and column in the Usage Dashboard.
- **v1.3.0** *(2026-12-14)* — Live session token counter (`In / Out / Total / Requests`) next to **▶ Start**, persistent per-model **📊 Usage Dashboard** tab in Settings, **Dark / Light** theme switcher, and equal font size with high-contrast colors for both Original and Translated subtitles.
- **v1.2.0** *(2026-12-14)* — Added **Gemini Budget Mode** (`gemini-3.5-flash-lite`, `gemini-3.5-flash`) using segmented `generateContent` JSON text translation with 2-segment context; shared **Adaptive VAD Gate** (dynamic noise-floor tracking + 300ms pre-roll + 450ms hangover) for both System and Process Loopback; gentle Live API context compression (`trigger=5000`, `target=1800`).
- **v1.1.1** *(2026-12-11)* — Set `gemini-4-live` as default model; added VAD to `live-translate` models; added 12s/20s UI auto-segmentation timer so long continuous speech splits into readable paragraphs automatically.
- **v1.1.0** *(2026-12-11)* — Added Windows **Process Loopback** (`🎯 [App]`) to capture specific browsers or meeting apps directly, even when Windows Master Mute (🔇) is enabled; added bilingual Troubleshooting guide.
- **v1.0.2** *(2026-12-11)* — Fixed YouTube/continuous audio stalls and WASAPI loopback silence freeze (switched to non-blocking callback mode + 80ms watchdog + multi-turn `session.receive()`).
- **v1.0.1** *(2026-12-11)* — Reduced standalone `.exe` size significantly by replacing `numpy` with stdlib `audioop`, excluding unused Qt modules, and enabling UPX compression.
- **v1.0.0** *(2026-12-11)* — Initial release with Gemini Live API, OpenAI GPT & Anthropic Claude support, bilingual EN/zh-TW UI, transcript auto-save & export (`.md`/`.txt`/`.srt`), one-click `start_translator.bat`, and GitHub Actions automated Windows `.exe` builds.

---

## 繁體中文

這是一款系統層級、跨平台的即時雙語字幕懸浮工具，適用於 **Zoom、Microsoft Teams、Google Meet、瀏覽器、YouTube** 或任何 Windows 音訊來源。

透過 **Windows WASAPI Loopback** 直接擷取系統輸出音訊（不需安裝瀏覽器外掛或虛擬音效卡），並支援 **Google Gemini Live API**、**OpenAI (GPT)** 與 **Anthropic (Claude)**，同時提供 **繁體中文 / English / Español** 三語介面即時切換。

### 功能特色

- **支援多家 AI 供應商**：
  - **Google Gemini**（`GEMINI_API_KEY`）：
    - **即時 Live 模式**：透過 Gemini Live API 原生低延遲音訊串流（預設 `gemini-4-live`，支援 `gemini-4-live-translate`、`gemini-3.8-live` 等），內建溫和上下文壓縮（`trigger=5000`、`target=1800`）
    - **省錢分段模式**：支援 `gemini-3.5-flash-lite`、`gemini-3.5-flash`，停頓或滿 10 秒切段並單次 `generateContent` 回傳 JSON 純文字（附前兩段上下文），無語音輸出費、無複利重複計費
  - **OpenAI (GPT)**（`OPENAI_API_KEY`）：採用 `gpt-4o-mini-transcribe` 語音轉文字 ＋ GPT 即時串流翻譯（支援 `gpt-4o-mini`、`gpt-4.1-mini`、`gpt-4o`、`gpt-4.1`）
  - **Anthropic (Claude)**（`ANTHROPIC_API_KEY`）：內建免費語音辨識（若同時設定 `OPENAI_API_KEY` 則自動改用 OpenAI Whisper）＋ Claude 即時串流翻譯（支援 `claude-3-5-haiku-latest`、`claude-sonnet-4-20250514`、`claude-3-7-sonnet-latest`）
- **即時 Token 計數器與多幣別用量總覽 Dashboard**：主視窗 **▶ 開始** 旁即時顯示本次對話 `In / Out / 總計 / 請求次數`，**⚙ 設定** 內建 **📊 用量總覽** 分頁持久記錄各模型累計用量，支援 **TWD（`NT$`）/ USD（`$`）/ EUR（`€`）** 預估費用即時切換與三幣別 Tooltip 對照。
- **賽博龐克預設主題 ＋ 深淺色切換 ＋ 中英西三語介面**：預設啟用 **⚡ 賽博龐克 (Neon Noir)** HUD 主題，並完整保留原生 **🌙 深色 / ☀️ 淺色** 主題與 **繁體中文 / English / Español** 介面，於 **⚙ 設定** 即時切換。
- **系統整體＋指定程式擷取（Process Loopback ＋ 自適應 VAD）**：支援擷取系統整體輸出，或直接指定單一程式／瀏覽器（如 `brave.exe`、`chrome.exe`、`Zoom.exe`、`ms-teams.exe`），**即使 Windows 主喇叭靜音（🔇）依然可以擷取翻譯**；並內建 **自適應 VAD**（動態噪音底門檻＋300ms 字頭預錄＋450ms hangover），靜音與底噪完全不送出。
- **同字級高對比懸浮字幕視窗**：置頂半透明視窗、可自由拖曳與調整大小，附縮小（`—`）與放大／還原（`□`）按鈕；原文與譯文字體大小一致並依深淺主題自動切換高對比雙色。
- **逐字稿自動備份與匯出**：每句完成（含 12 秒／20 秒連續語音自動分段）即時寫入 `transcripts/transcript_YYYYMMDD_HHMMSS.md`，並可匯出為 **Markdown (`.md`)**、**純文字 (`.txt`)** 或 **SRT 字幕檔 (`.srt`)**。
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
2. 選擇 **介面語言**（`繁體中文`、`English` 或 `Español`）。
3. 選擇 **AI 供應商**（`Google Gemini`、`OpenAI (GPT)` 或 `Anthropic (Claude)`）與對應 **模型**。
4. 貼上你的 API Key 並按下 **Save**（會儲存於本機 `.env`，不會被上傳至 Git）。
5. 點擊 **▶ 開始** 即可開始擷取系統音訊並顯示即時雙語字幕。

### 常見問題與排除（Troubleshooting）

#### 播放 YouTube / 瀏覽器 / 會議聲音時沒有出現字幕
1. **Windows 系統主喇叭處於靜音（🔇）**：Windows WASAPI Loopback 是在系統套用主音量與主靜音**之後**才擷取訊號；一旦右下角喇叭打叉靜音，程式收到的音源會全為 `0`。請先**解除 Windows 主喇叭靜音**（或插上耳機），並確認瀏覽器分頁本身沒有靜音。
2. **希望電腦完全安靜不出聲、但照樣擷取字幕**：可安裝免費虛擬音效卡 [VB-Cable](https://vb-audio.com/Cable/)，將 Windows（或瀏覽器）輸出切到 `CABLE Input`（實體喇叭不會出聲），再到工具的 **⚙ 設定 → 擷取音訊來源** 選取 `CABLE Input [Loopback]`，即可在無聲狀態下滿音量擷取字幕。
3. **翻譯中途切換了輸出裝置（喇叭 ↔ 耳機／藍牙）**：按一下 **⏹ 停止 → ▶ 開始** 重新偵測目前預設輸出裝置，或在 **⚙ 設定 → 擷取音訊來源** 手動切換。
4. **瀏覽器在音量混音程式被指定到不同裝置**：請檢查 **Windows 設定 → 系統 → 音效 → 音量混音程式**，確認瀏覽器或會議軟體的輸出裝置與本工具設定的擷取來源一致。

### 版本更新紀錄（Release History）

完整技術細節請見 [CHANGELOG.md](./CHANGELOG.md)。

- **v1.5.0** *（2026-12-15）* — 介面語言新增 **西班牙文（`Español`）** 完整在地化支援；**📊 用量總覽 Dashboard** 的 API 預估費用新增 **USD（`$`）** 與 **EUR（`€`）** 換算與即時幣別切換選單（`TWD` / `USD` / `EUR`，自動保存於 `.env` `COST_CURRENCY`），滑鼠移至費用卡片或表格欄位可一次檢視三種幣別對照。
- **v1.4.0** *（2026-12-14）* — 新增 **⚡ 賽博龐克 (Neon Noir)** 並設為預設主題（黑曜石玻璃 HUD、電光青／賽博洋紅雙色邊框與 HUD 轉角括號、微掃描線、螢光黃 Token 計數標籤與預估費用卡片、同字級高對比 `[原文]`／`[譯文]` 側邊導軌），同時完整保留原生 **🌙 深色** 與 **☀️ 淺色** 面板可於設定自由切換。
- **v1.3.1** *（2026-12-14）* — 修正 Gemini Live 模式 token 重複計數與請求數灌水問題（改採 session 累計差值 delta 計算，每個 Live session 記 1 次請求）；Usage Dashboard 新增 **預估費用（NT$）** 總計卡片與各模型欄位。
- **v1.3.0** *（2026-12-14）* — **▶ 開始** 按鈕旁新增即時對話 Token 計數器（`In / Out / 總計 / 請求次數`）；**⚙ 設定** 新增 **📊 用量總覽 Dashboard** 持久記錄各模型累計用量；新增 **深色／淺色** 主題切換；原文與譯文統一為相同字體大小並套用雙主題高對比配色。
- **v1.2.0** *（2026-12-14）* — 新增 **Gemini 省錢模式**（`gemini-3.5-flash-lite`、`gemini-3.5-flash` 分段 `generateContent` 純文字 JSON 翻譯＋前兩段上下文）；系統與指定程式擷取全面升級共用 **自適應 VAD**（動態噪音底 4 倍門檻 0.0035–0.02 ＋ 300ms 字頭預錄 ＋ 450ms hangover）；Live 模式加入溫和上下文壓縮（`trigger=5000`、`target=1800`）。
- **v1.1.1** *（2026-12-11）* — 預設模型改為最順暢的 `gemini-4-live`；為 `live-translate` 補上伺服器端 VAD；新增 UI 層 **12 秒（遇標點）／20 秒（無條件）** 自動強制分段與存檔，長篇連續演講更易閱讀。
- **v1.1.0** *（2026-12-11）* — 新增 Windows **指定程式擷取（Process Loopback）**，可直接鎖定單一瀏覽器或會議軟體，隔離雜音且 **Windows 主喇叭靜音（🔇）也能照常抓取**；補上中英雙語 Troubleshooting 排錯指南。
- **v1.0.2** *（2026-12-11）* — 修復 YouTube 連續音訊與 WASAPI Loopback 靜音時卡住不出字幕的問題（改為非阻塞 callback 模式＋80ms watchdog＋多輪 `session.receive()`）。
- **v1.0.1** *（2026-12-11）* — 大幅縮減 `.exe` 檔案大小（移除 `numpy` 改用標準函式庫 `audioop`、排除未使用 Qt 模組並啟用 UPX 壓縮）。
- **v1.0.0** *（2026-12-11）* — 首次正式發佈：整合 Gemini Live API、OpenAI GPT 與 Anthropic Claude、中英雙語介面、逐字稿自動備份與匯出（`.md`/`.txt`/`.srt`）、一鍵 `start_translator.bat` 與 GitHub Actions 自動編譯上架 Windows `.exe`。
