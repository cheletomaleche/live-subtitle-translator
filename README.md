# 即時會議翻譯字幕工具 (Live Meeting Subtitle Translator)

跨平台（Zoom / Microsoft Teams / Google Meet / 瀏覽器 / YouTube）的系統層級即時雙語字幕工具。
透過 Windows **WASAPI Loopback** 擷取系統輸出音訊，並串接 **Gemini Live API (`gemini-3.8-live`)** 即時顯示原文與翻譯字幕，同時自動備份逐字稿。

## 功能特色
- **雙擊直接啟動**：直接雙擊資料夾內的 `start_translator.bat` 即可開啟（無需開 PowerShell，也不會跳出黑色終端機視窗）。
- **跨平台免插件**：直接擷取系統輸出音訊（支援選擇特定輸出裝置），適用任何視訊軟體或網頁。
- **即時雙語懸浮字幕**：無邊框半透明置頂視窗，支援拖曳、縮放、縮小至工作列 (`—`) 與放大／還原 (`□`)。
- **自動存檔與匯出逐字稿 (Transcript)**：每句翻譯完成會自動即時寫入 `transcripts/transcript_YYYYMMDD_HHMMSS.md` 防止遺失；也可隨時點擊 **「💾 匯出紀錄」** 另存為 **Markdown (`.md`)**、**純文字 (`.txt`)** 或 **SRT 字幕檔 (`.srt`)**。
- **可隨時切換目標語言**：預設繁體中文 (`zh-TW`)，支援英、日、韓、西、法、德、越等語言即時切換。
- **靜音過濾 (Hybrid VAD)**：自動過濾空白靜音段落，節省 API 用量並加快斷句翻譯速度。
- **領域詞彙表 (Glossary)**：可自訂專有名詞與縮寫對照，提升技術／商業會議翻譯準確率。

## 啟動方式
直接雙擊資料夾中的 **`start_translator.bat`** 即可開啟。
（金鑰已設定於 `.env`，若要更換可在右上角 **「⚙ 設定」** 修改。）
