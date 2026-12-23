# T-017 實測步驟 / Testing steps (v1.4.0)

## Windows（監督者實測）

前置：照 `TESTING_T016.md` 先跑 `verify_t014_audio.py --list` 與各程式
60 秒擷取驗證（LINE/WhatsApp/Telegram/Muse，確認 Muse 實際 exe 名）。

AI 會議紀要：
1. 套餐 5（或 2/3/4）開始前，確認頂欄下方有黃色提示：逐字稿會送到
   AI 供應商、可能產生費用；4/5 不存音檔不代表逐字稿不送出。
2. 講一段有「決定＋待辦＋未決問題」的內容後按停止：狀態列應顯示
   「產生 AI 會議紀要中…」，結束對話框的第三項是「AI 會議紀要」。
3. `sessions/<時間>_pkgN/session_minutes.md` 應是 AI 寫的
   重點／決議／待辦／待確認（語言跟逐字稿原文），檔頭標
   `AI Meeting Minutes / AI 會議紀要` 與供應商／模型。
4. 拔掉 API Key 或斷網再測一次：應退回本機節錄，檔頭明標
   「非 AI 會議紀要 / NOT AI meeting minutes」，不假裝是 AI。
5. 套餐 1：不產生 `session_minutes.md`。
6. 三家供應商各測一次（Gemini 會自動用文字模型寫紀要，不是 Live
   模型；可用環境變數 `MINUTES_MODEL` 指定）。

## Linux

1. 裝 `parec`：`sudo apt install pulseaudio-utils`（PipeWire 桌面用
   pipewire-pulse）。`./start_translator.sh` 啟動。
2. 設定裡音訊來源應出現 `@DEFAULT_MONITOR@`；選指定程式不存在
   （Linux 不支援指定程式擷取，會改抓系統音並顯示提示）。
3. 播放通話／影片，套餐 5 測逐字稿＋翻譯＋AI 紀要；套餐 1 測雙軌
   （系統 monitor＋麥克風）WAV。記錄發行版／桌面／PipeWire 或
   PulseAudio 版本，回報後才更新驗證矩陣。

## macOS（未驗證）

介面、套餐、紀要、匯出是可攜層；系統／指定程式擷取尚未實作
（需 ScreenCaptureKit 輔助程式＋螢幕錄製權限，或 BlackHole 之類
虛擬音效裝置），按開始會明說未實作／未驗證，不會假裝擷取。
有 Mac 可測時再排實作與實測，測過前文案不承諾 macOS 擷取。
