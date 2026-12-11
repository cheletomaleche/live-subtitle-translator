# Live Meeting Subtitle Translator | 即時會議翻譯字幕工具

A system-level, cross-platform real-time bilingual subtitle overlay for **Zoom, Microsoft Teams, Google Meet, browsers, YouTube**, or any Windows audio source.

Captures system output audio via **Windows WASAPI Loopback** (no plugins or virtual cables needed) and supports **Google Gemini Live API**, **OpenAI (GPT)**, and **Anthropic (Claude)** with a switchable **English / 繁體中文** UI.

---

## Features / 功能特色

- **Multi-Provider AI Support / 支援多家 AI 供應商**：
  - **Google Gemini** (`GEMINI_API_KEY`): Native low-latency audio streaming via Gemini Live API (`gemini-3.8-live`, `gemini-4-live`, `gemini-4-live-translate`, etc.)
  - **OpenAI (GPT)** (`OPENAI_API_KEY`): `gpt-4o-mini-transcribe` STT + streaming GPT translation (`gpt-4o-mini`, `gpt-4.1-mini`, `gpt-4o`, `gpt-4.1`)
  - **Anthropic (Claude)** (`ANTHROPIC_API_KEY`): Speech-to-Text (built-in free ASR, or OpenAI Whisper if `OPENAI_API_KEY` is also set) + streaming Claude translation (`claude-3-5-haiku-latest`, `claude-sonnet-4-20250514`, `claude-3-7-sonnet-latest`)
- **Bilingual UI / 中英介面自由切換**：Switch between **English** and **繁體中文** instantly in Settings (`⚙ Settings / 設定`).
- **OS-Level Audio Capture / 跨平台免插件**：Works with Zoom, Teams, Google Meet, Discord, YouTube, and any Windows app via WASAPI Loopback.
- **High-Contrast Floating Overlay / 高對比懸浮字幕視窗**：Always-on-top, translucent, draggable, resizable, with Minimize (`—`) and Maximize/Restore (`□`).
- **Auto-Saved & Exportable Transcripts / 逐字稿自動備份與匯出**：Auto-saves every turn to `transcripts/transcript_YYYYMMDD_HHMMSS.md` and exports to **Markdown (`.md`)**, **Plain Text (`.txt`)**, or **SRT (`.srt`)**.
- **Domain Glossary / 領域詞彙表**：Add custom acronyms, product names, or terminology to improve meeting translation accuracy.

---

## Quick Start / 快速開始

### 1. Setup Environment / 建立環境

```powershell
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
```

### 2. Launch / 啟動程式

Double-click **`start_translator.bat`** in File Explorer (no terminal window), or run:

```powershell
.\.venv\Scripts\python.exe main.py
```

### 3. Configure API Key / 設定金鑰

Click **⚙ Settings / 設定** in the top bar:
1. Choose **UI Language** (`English` or `繁體中文`).
2. Select your **AI Provider** (`Google Gemini`, `OpenAI (GPT)`, or `Anthropic (Claude)`) and **Model**.
3. Paste your API key and click **Save** (stored locally in `.env`).
4. Click **▶ Start / ▶ 開始翻譯** to begin!
