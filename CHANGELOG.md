# Changelog

All notable changes to **Live Meeting Subtitle Translator** are documented in this file.

## [v1.5.0] - 2026-12-15
### Added
- **西班牙文介面語言（`Español`）**：於 `i18n.py` 新增完整西班牙文（`es`）UI 翻譯，並於 `overlay_ui.py` 支援 `UI_LANGUAGE=es` 即時切換與保存。
- **API 預估費用支援多幣別（`TWD` / `USD` / `EUR`）**：
  - `usage_tracker.py` 新增 `estimate_cost_usd`、`estimate_cost_eur`、`format_currency` 與 `SUPPORTED_CURRENCIES`，於 `get_all()` / `get_totals()` 同時提供三種幣別預估費用。
  - **📊 用量總覽 Dashboard** 左下角新增幣別切換選單（`TWD (NT$)`、`USD ($)`、`EUR (€)`），即時更新預估總費用卡片與模型費用欄位並自動保存於 `.env` `COST_CURRENCY`；滑鼠懸停於費用卡片或表格欄位會以 Tooltip 同時顯示三幣別換算參考。

## [v1.4.0] - 2026-12-14
### Added
- **賽博龐克預設主題（`⚡ 賽博龐克 (Neon Noir)`）**：
  - 全新 `QPainter` 黑曜石玻璃 HUD 框體（深邃微光漸層、電光青 `#00f0ff` 與賽博洋紅 `#ff2a85` 環境光暈、3px 微掃描線、頂部漸層能量條、雙色 L 型 HUD 轉角括號與專屬青／黃斜線縮放把手 `ThemedSizeGrip`）。
  - 主視窗配備電光青綠「開始」按鈕、賽博洋紅「停止」按鈕與螢光黃（`#fcee0a`）即時 Token 計數標籤；`[原文]`（電光冰青 `#7bf0ff`）與 `[譯文]`（賽博金黃 `#fde047`）維持完全相同字體大小，搭配左側發光導軌與 1px 霓虹分隔線，兼顧長時間會議舒適閱讀。
  - 設定視窗與用量總覽 Dashboard 全面套用 Neon Noir 風格：新增 `SYS // CONFIG` HUD 標題列、五張彩色頂條統計卡片（含螢光黃「預估總費用 NT$」卡片）、八欄無裁切模型用量表、螢光黃主要儲存 CTA，以及自繪青色向量箭頭的 `ThemedComboBox`、`ThemedSpinBox` 與霓虹捲軸。
  - 於 `i18n.py` 新增中英雙語主題名稱 `theme_neon_noir`（`⚡ 賽博龐克 (Neon Noir)` / `⚡ Cyberpunk (Neon Noir)`）。

### Changed
- **預設主題改為 `neon-noir`（完整保留原生深色／淺色面板）**：`overlay_ui.py` 預設與無效值備援主題改為 `neon-noir`（儲存於 `.env` `UI_THEME`）；原生 **🌙 深色 (Dark)** 與 **☀️ 淺色 (Light)** 面板與排版完全不受影響，可於 **⚙ 設定** 即時預覽與自由切換。

## [v1.3.1] - 2026-12-14
### Fixed
- **修正 Gemini Live 模式 Token 重複計數**：改為追蹤每個 WebSocket session 的累計差值（delta），並在連線建立時記 `1` 次請求，避免計數器與請求數灌水。

### Added
- **Usage Dashboard 新增預估費用（NT$）**：`usage_tracker.py` 內建各模型每百萬 tokens 單價換算表，Dashboard 頂部新增「預估總費用」卡片，表格新增「預估費用 NT$」欄位。

## [v1.3.0] - 2026-12-14
### Added
- **即時 Token 計數器**：主視窗 `▶ 開始` 按鈕旁新增即時對話用量標籤（顯示 `In / Out / Total Tokens` 與請求次數，hover 顯示完整千分位明細）。
- **模型用量總覽 Dashboard**：於 `⚙ 設定` 新增 **📊 用量總覽 / Usage Dashboard** 分頁，透過 `usage_tracker.py` 將各供應商／模型累計用量持久保存至本機 `usage_stats.json`，支援重新整理與一鍵重置統計。
- **全後端 Token 回報**：串接 Gemini Live API (`usage_metadata`)、Gemini 省錢模式 (`generate_content`)、OpenAI (`stream_options.include_usage`) 與 Anthropic Claude (`message_start`/`message_delta`) 真實 Token 與請求數統計。
- **深色／淺色介面主題切換**：於設定中可切換 `🌙 深色 (Dark)` 與 `☀️ 淺色 (Light)` 主題（即時預覽並保存於 `.env` `UI_THEME`）。

### Changed
- **原文與譯文同字級＋雙主題高對比配色**：`[原文]` 與 `[譯文]` 統一採用相同字體大小（`font_size`），深色模式配亮天藍／亮金黃，淺色模式配深寶藍／深琥珀橘。

## [v1.2.0] - 2026-12-14
### Added
- **Gemini 省錢模式**：模型選單新增 `gemini-3.5-flash-lite（省錢模式）` 與 `gemini-3.5-flash（省錢模式）`，透過 `GeminiBatchTranslator` 停頓或滿 10 秒切段，單次 `generate_content` 回傳 JSON `{"original", "translated"}` 純文字並帶前兩段文字上下文，省去 Live API 語音輸出費與複利重複計費。
- **自適應 VAD（`AdaptiveVadGate`）**：系統擷取（`audio_capture.py`）與指定程式擷取（`process_loopback.py`）共用動態噪音底門檻（最低 `0.0035`、上限 `0.02`、噪音底 4 倍），加入 `300ms` 字頭預錄與 `450ms` hangover，靜音與底噪完全不送出。

### Changed
- **Live 模式溫和上下文壓縮**：`gemini_translator.py` 設定 `ContextWindowCompressionConfig(trigger_tokens=5000, sliding_window=SlidingWindow(target_tokens=1800))`，保留約 1 分鐘上下文與術語表，不再累積到數萬 tokens 才截斷。

## [v1.1.1] - 2026-12-11
### Changed & Added
- **預設模型改為 `gemini-4-live`**：實測連續新聞與快速語音最順暢。
- **`live-translate` 補上伺服器端 VAD**：改善專用翻譯模型連續講話不斷句問題。
- **UI 層強制自動分段計時器**：累積滿 12 秒且遇句號／問號等標點即切段，滿 20 秒無條件切段並自動存檔，長篇會議更易閱讀。

## [v1.1.0] - 2026-12-11
### Added
- **Windows 指定程式擷取（Process Loopback）**：新增 `process_loopback.py`（純 `ctypes` COM 實作 `ActivateAudioInterfaceAsync`），可直接鎖定瀏覽器（Brave / Chrome / Edge / Firefox）或會議軟體（Zoom / Teams / Discord 等），隔離系統雜音，且**即使 Windows 主喇叭靜音（🔇）仍可擷取翻譯**。
- **Troubleshooting 排錯指南**：於 `README.md` 補上中英雙語 Windows 靜音、VB-Cable 無聲擷取與音訊裝置切換排錯說明。

## [v1.0.2] - 2026-12-11
### Fixed
- **修復 YouTube 連續音訊與靜音凍結**：`audio_capture.py` 改為非阻塞 `stream_callback` ＋ 80ms watchdog；`gemini_translator.py` 以 `while` 迴圈包覆 `session.receive()` 支援多輪不中斷接收。

## [v1.0.1] - 2026-12-11
### Improved
- **大幅縮減 `.exe` 體積**：移除 `numpy` 改用 Python 標準函式庫 `audioop`（含 Python 3.13+ 純 Python 備援），並於 PyInstaller 排除未使用的 Qt 模組與啟用 UPX 壓縮。

## [v1.0.0] - 2026-12-11
### Added
- **初始完整版本**：
  - 跨平台即時會議雙語字幕懸浮工具（`main.py`、`audio_capture.py`、`gemini_translator.py`、`translators.py`、`overlay_ui.py`、`i18n.py`）。
  - 支援 **Google Gemini Live API**、**OpenAI (GPT)** 與 **Anthropic (Claude)** 多家供應商與多模型切換。
  - **繁體中文 / English** 雙語介面即時切換，並整合 `zhconv` 強制台灣正體中文輸出。
  - 逐字稿自動備份至 `transcripts/` 與手動匯出 `.md` / `.txt` / `.srt`。
  - 一鍵啟動 `start_translator.bat`（無黑窗）與 GitHub Actions 自動編譯上架 `LiveMeetingTranslator.exe`。
