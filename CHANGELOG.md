# Changelog / 版本紀錄

## v1.5.7 (2026-12-24)
- EN: Added **🗑 Reset usage** button (with confirmation dialog) in Token Usage Dashboard to clear local `usage_stats.json` and refresh both the dashboard and live usage bar immediately. Added Windows SmartScreen unblock/run-anyway guide in `README.md`.
- 繁中：於 Token 額度 Dashboard 新增 **「🗑 重置紀錄」** 按鈕（含二次確認視窗），可一鍵清空本機 `usage_stats.json` 並即時歸零 Dashboard 與通話小窗即時用量條；於 `README.md` 補齊 Windows SmartScreen 繼續執行教學。

## v1.5.6 (2026-12-23)
- EN: Warning alert dialogs for missing/invalid API keys and all runtime anomalies: clicking ▶ Start without an API key (or with a malformed/multi-line key) now pops up a clear warning dialog with a one-click "Open ⚙ Settings" button before starting; saving a malformed key in Settings warns immediately; all runtime backend/audio/connection errors, prolonged silence/mute warnings, AI meeting minutes fallback errors, file export/autosave failures, and uncaught main/thread exceptions now surface sanitized warning dialogs (with anti-spam deduplication/cooldown and automatic masking of `AIza`/`sk-`/`AQ.` keys).
- 繁中：補齊未填寫 API Key 與全系統異常警告彈窗：未填入 API Key（或格式異常／誤貼多行文字）按下「▶ 開始」時會跳出明確警告視窗並提供一鍵「前往 ⚙ 設定」；設定視窗按儲存時也會即時檢查金鑰格式；所有執行期連線／音訊／權限異常、長時間無音訊警告、AI 會議紀要降級異常、匯出／自動存檔失敗，以及未捕捉的主執行緒／背景執行緒例外，皆會自動遮蔽金鑰（含 `AIza`/`sk-`/`AQ.`）並跳出防洗版警告彈窗提醒。

## v1.5.5 (2026-12-23)
- EN: Windows Process Loopback Depth >= 2 fix (`resolve_process_loopback_pid` + dynamic hot-retargeting + all-endpoint `_audio_session_states` enumeration) so WebView2 comms apps (Muse, WhatsApp, Teams) capture cleanly even when muted; Auto mode now prioritizes actively playing apps across brands. Default model set to `gemini-3.5-live-translate-preview`; AI meeting minutes updated to `gemini-3.5-flash-lite` (no leaked raw error comments). Audio source dropdown filtered to reasonable audio/meeting/browser/media apps (plus any actively playing app). Full UX polish across all 3 pages: Cambria (Latin) + Microsoft JhengHei (CJK) font stack, high-contrast buttons, 8-edge + corner resize on all 3 pages with crisp arrow cursor over buttons, Alt+Tab unlocked by default (Always-on-top opt-in), ⚙ Settings in every header (live-editable during calls with seamless stream reconnect), separate original/translated font sizes (default 12pt) & theme-matched customizable contrasting colors, continuous Live Translate streaming without mid-sentence chopping + automatic paragraph segmentation (2.5s silence / 12s punctuation / 20s max), real-time delta token usage tracking, Pause/Resume button, Discard (delete files) button on Results page, closing translation/results panels returns to main setup page (only closing main setup exits the app), every exported file (transcript `.md`/`.txt`/`.srt`, minutes `.md`/`.txt`, audio `.wav`, and session files) includes date and time (`YYYYMMDD_HHMMSS`), and `start_translator.bat` reuses installed Python / shared `.venv`.
- 繁中：修復 Windows Process Loopback 第 2 層孫程序無聲問題（`resolve_process_loopback_pid` 下鑽解析＋動態熱切換＋跨全端點音訊 session 偵測），讓 Muse／WhatsApp／Teams 等 WebView2 通訊軟體靜音也能抓取；自動模式改為跨品牌優先正在播放音訊的程式。預設模型改為 `gemini-3.5-live-translate-preview`；AI 會議紀要升級為 `gemini-3.5-flash-lite`（且不再顯示多行原始錯誤註解）。精簡音訊來源清單，僅保留合理通訊／瀏覽器／影音程式（與正在發聲程式）。三頁全面優化：中字微軟正黑體＋拉丁文字 Cambria、高對比按鈕、三頁全方向拖曳縮放與右下角縮放點（按鈕維持清晰箭頭游標）、預設不鎖定置頂讓 Alt+Tab 正常切換、三頁頭部皆提供 ⚙ 設定（通話中可直接即時調整與無縫重連）、原文／譯文獨立字體大小（預設 12pt）與主題對比色自訂、連續串流修正跳針問題＋自動切段落（停頓 2.5 秒／滿 12 秒標點／20 秒）、即時 Token 用量更新、暫停／繼續鍵、通話結束頁新增「捨棄（刪除檔案）」鍵並移除多餘清除／回設定鈕、關閉翻譯窗格或通話結束窗格自動回到主窗格（僅關閉主窗格才結束程式）、所有匯出檔案（逐字稿 `.md`／`.txt`／`.srt`、會議紀要 `.md`／`.txt`、錄音 `.wav` 與工作階段檔）均自動加上日期與時間戳記（`YYYYMMDD_HHMMSS`），以及 `start_translator.bat` 優先共用系統 Python／共用 `.venv` 實現秒開。

## v1.5.4 (2026-12-22)
- EN: Process Loopback silent-stream fix. Activation mode was already INCLUDE_TARGET_PROCESS_TREE (target + descendants, verified in code) -- the muted Muse.Root.exe (PID 14388) test still got silence, so the suspect is format negotiation: Initialize asked the virtual process-loopback device for 16 kHz mono + AUTOCONVERTPCM, which can activate yet deliver all-silent buffers. Capture now tries native formats first (48 kHz stereo float32, then 48/44.1 kHz stereo PCM16, old converted format last), re-activating per candidate, and converts to 16 kHz mono in `audio_levels.PcmConverter`. App enumeration annotates processes with an ACTIVE WASAPI audio session (🔊, incl. descendants) and auto mode prefers a same-brand process that is actually playing. Mini window shows capture diagnostics: actual PID + live RMS meter + negotiated format, so no-signal is visible at a glance.
- 繁中：Process Loopback 無聲串流修復。啟用模式本來就是 INCLUDE_TARGET_PROCESS_TREE（目標＋子程序，程式碼已證實）——靜音手選 Muse.Root.exe（PID 14388）仍抓不到，嫌疑改為格式協商：Initialize 向虛擬 process-loopback 裝置要求 16 kHz mono＋AUTOCONVERTPCM，可能啟用成功卻送全靜音 buffer。現在先試原生格式（48 kHz 立體聲 float32，再 48／44.1 kHz 立體聲 PCM16，舊轉換格式最後），每個候選重新啟用，並以 `audio_levels.PcmConverter` 轉 16 kHz mono。程式列舉標示有 ACTIVE WASAPI 音訊 session 的程序（🔊，含子程序），自動模式同品牌優先正在播放的。小窗顯示擷取診斷：實際 PID＋即時 RMS 電平＋協商格式，有沒有訊號一眼可見。

## v1.5.3 (2026-12-22)
- EN: Real-device exe names: supervisor's Windows test showed Muse runs as `Muse.Root.exe` and WhatsApp as `WhatsApp.Root.exe`; auto capture did not recognise them and fell back to post-volume system loopback (silent while muted). Auto per-app matching now covers `Muse.Root.exe` / `WhatsApp.Root.exe` and the `*.Root.exe` form of any known brand via name normalisation (unknown brands still match nothing), Muse ranked before browsers, root process preferred over a plain-named sibling; Settings app list sorting and tray enumeration recognise the same names.
- 繁中：實機執行檔名：監督者 Windows 實測顯示 Muse 是 `Muse.Root.exe`、WhatsApp 是 `WhatsApp.Root.exe`；自動擷取先前不認得，退回音量後訊號的系統 loopback（靜音即全零）。自動指定程式比對現在涵蓋 `Muse.Root.exe`／`WhatsApp.Root.exe`，並以名稱正規化涵蓋所有已知品牌的 `*.Root.exe` 形式（未知品牌仍不誤抓）；Muse 優先於瀏覽器，同品牌 root 程序優先於一般名稱程序；設定程式清單排序與系統匣列舉同步認得這些名稱。

## v1.5.2 (2026-12-22)
- EN: Mute-proof capture: Windows auto mode now prefers per-app Process Loopback (Muse / LINE / WhatsApp / Telegram / Zoom / Teams / Discord / Slack / browsers) which taps pre-volume audio, so capture works while Windows output is muted; system WASAPI loopback (post-volume, silent when muted) is only the fallback when no known app is running or per-app activation fails, and is labelled volume-dependent in Settings and the status line. Adaptive speech gate + automatic gain (`audio_levels.py`) replaces the fixed RMS threshold on every capture path: low-level speech is normalised to a recognisable level instead of being discarded, pure silence/steady noise is never amplified or sent to the API. Long total silence shows an in-window hint (muted / volume too low / wrong device or app) instead of waiting forever.
- 繁中：靜音可抓：Windows 自動模式優先指定程式 Process Loopback（Muse／LINE／WhatsApp／Telegram／Zoom／Teams／Discord／Slack／瀏覽器），抓音量前訊號，Windows 靜音也擷取得到；系統 WASAPI loopback（音量後訊號，靜音即全零）只在找不到已知程式或指定程式啟動失敗時當備援，設定與狀態列明示受音量影響。自適應語音閘門＋自動增益（`audio_levels.py`）取代所有擷取路徑的固定 RMS 門檻：低電平語音正規化到可辨識電平、不再被丟棄；純靜音／穩定噪音不放大、不送 API。長時間全靜音時小窗提示（可能靜音／音量太低／抓錯裝置或程式），不再無聲等待。

## v1.5.1 (2026-12-22)
- EN: Windows flash-crash fix, merged edition (crash.log root cause: dual-track start initialized PortAudio/pyaudiowpatch from two threads at once -> access violation). All PortAudio lifecycle calls (create, device enumeration, stream open/start/stop/close, terminate) now run on one dedicated hub thread (`_PortAudioHub`) sharing a single refcounted PyAudio instance, which also keeps WASAPI COM affinity on the initializing thread. Microphone capture switched from blocking `stream.read()` to non-blocking `stream_callback` mode; blocking reads never enter the hub (they would freeze loopback capture and enumeration). Hub calls time out (default 10 s) with a reported error instead of hanging the caller; still-queued calls are cancelled. Acquire failures in mic/loopback capture report via `on_error` instead of dying silently. `verify_t014_audio.py` probe lifecycle also goes through the hub (its blocking read stays on the probe thread). macOS falls back to plain `pyaudio` when pyaudiowpatch is absent, and WASAPI paths check `hasattr(pyaudio, "paWASAPI")`. Crash-guard faulthandler stream is kept alive for the process lifetime.
- 繁中：Windows 閃退修復合併版（crash.log 根因：雙軌同時啟動時兩個執行緒併發初始化 PortAudio／pyaudiowpatch，造成 access violation）。所有 PortAudio 生命週期呼叫（建立、裝置列舉、stream 開啟／啟動／停止／關閉、terminate）改走單一專屬 hub 執行緒（`_PortAudioHub`），共用一個引用計數的 PyAudio 實例，同時讓 WASAPI COM 親和性留在初始化執行緒。麥克風擷取由阻塞式 `stream.read()` 改為非阻塞 `stream_callback` 模式；阻塞讀取永遠不進 hub（會凍住系統音訊擷取與裝置列舉）。Hub 呼叫有 timeout（預設 10 秒），逾時回報錯誤而不是卡死呼叫端，仍在佇列中的呼叫會被取消。麥克風／loopback 的 acquire 失敗改走 `on_error` 回報，不再靜默死掉。`verify_t014_audio.py` probe 的生命週期也改走 hub（阻塞讀取留在 probe 自己的執行緒）。macOS 無 pyaudiowpatch 時 fallback 一般 `pyaudio`，WASAPI 路徑加 `hasattr(pyaudio, "paWASAPI")` 檢查。Crash guard 的 faulthandler 串流保留引用、活滿整個程序生命週期。
- EN: Window controls: in-call mini window gains minimize / maximize / close buttons (— / □ / ✕, maximize glyph and tooltips stay in sync, incl. after language switch); Settings and Token dashboard dialogs get native minimize/maximize/close window flags; toggling always-on-top pin preserves the maximized state.
- 繁中：視窗控制鍵：通話中小窗加上最小化／最大化／關閉鍵（— / □ / ✕，最大化圖示與 tooltip 保持同步，含切換語言後）；設定與 Token dashboard 彈窗加上原生最小化／最大化／關閉 WindowFlags；切換置頂 pin 時保留最大化狀態。

## v1.5.0 (2026-12-22)
- EN: Crash guard after Windows test window vanished: connection errors only show a message and reconnect (bad key stops retrying), API keys are masked in every error, multi-line key pastes are rejected up front, and uncaught/native crashes are logged to crash.log.
- 繁中：Windows 實測視窗自己跳掉後加 crash guard：連線錯誤只顯示訊息重連（key 錯誤停止重試）、所有錯誤訊息遮蔽 API key、多行貼上 key 直接擋下、未捕捉／原生崩潰寫入 crash.log。
- EN: Mini-window usage bar now labels estimated counts inline — "Token in X · out Y · N calls (estimated)" — matching the dashboard note (Chele T-019 review point 1).
- 繁中：迷你小窗用量條加上明顯估算標記——「Token in X · out Y · 呼叫 N 次（估算）」——與 dashboard 註記一致（Chele T-019 複核第 1 點）。
- EN: Layout revision (T-019, approved cb-preview-1..4, lavender default).
  Pre-call setup page C: five package cards (recording / transcript /
  translation / AI-minutes ticks + sent-out tag, selected card
  highlighted), Settings / Token usage / Theme top-bar entries, AI-minutes
  notice bar, call source, target language, platform status, Start;
  recording packages 1/2/3 still show the privacy reminder before every
  start, 4/5 do not. In-call mini window B runs only the selected
  package (1 recording status only; 2/4 transcript only; 3/5 transcript +
  live translation, translation large / original small) with red dot,
  timer, package badge, always-on-top toggle and Stop; packages 2/3/4/5
  keep a live usage bar (Token in / out / calls, updated every call, no
  money), package 1 shows none; 4/5 read "Capturing (no audio file)",
  never "Recording"; changing package means stopping and re-selecting.
  Results page: transcript + translation left (translation large,
  original small, timestamps), AI meeting minutes right (AI-generated vs
  non-AI fallback labelled), export transcript / minutes / audio, Clear,
  Back to setup; existing finalize/export logic reused. Settings add the
  translation language pair (source auto-detect -> target, separate from
  UI language) and War Room four themes paper/midnight/sage/lavender
  synced across setup / mini / results; provider/model locked while
  capturing; API key stays in local .env only. Token dashboard shows
  usage counts only (this session / today / all time / by feature / by
  model) from local usage_stats.json — no money, prices, currency or
  budget; counts are estimated from text volume when the provider stream
  returns no usage metadata, and the dashboard says so; AI-minutes calls
  are recorded too (feature=minutes). New pure-logic modules themes.py
  and usage_stats.py with offline tests. UI not yet run on a real device
  (no PySide6 in the build environment) — see TESTING_T019.md.
- 繁中：版面修訂（T-019，照核可預覽 cb-preview-1..4，lavender 預設）。
  通話前 C 套餐卡片設定畫面：五卡（錄音／逐字稿／翻譯／AI 紀要勾選與
  外送標籤、已選高亮）、頂欄設定／Token 額度／主題入口、AI 紀要提醒條、
  通話來源、目標語言、平台狀態、開始鈕；套餐 1/2/3 開始前隱私提醒
  每次跳、4/5 不跳。通話中 B 迷你小窗只執行所選 package（1 只錄音狀態、
  2/4 只逐字稿、3/5 逐字稿＋即時翻譯、譯文為主原文小字），紅點＋計時＋
  package 徽章＋置頂開關＋停止；2/3/4/5 常駐即時用量條（Token in／out／
  呼叫次數、每次呼叫更新、無金額），套餐 1 不顯示；4/5 頂欄「擷取中
  （不存音檔）」不寫錄音中；換 package 須停止重選。通話後結果畫面：左
  逐字稿＋翻譯（譯文大、原文小、時間戳）、右 AI 會議紀要（AI 已生成／
  非 AI 備援標明）、匯出逐字稿／紀要／音檔、清除、回設定；既有
  finalize／匯出邏輯重用。設定新增翻譯語言對（來源自動→目標，與介面
  語言分開）與 War Room 四主題 paper／midnight／sage／lavender 同步
  設定頁／小窗／結果頁；擷取中供應商／模型鎖定；API Key 只存本機 .env。
  Token dashboard 只顯示用量（本次 session／今日／累計／依功能／依模型），
  本機 usage_stats.json 保存——嚴禁金額／價格／幣別／預算；供應商串流未回
  usage metadata 時以文字量估算並在 dashboard 註明；AI 紀要呼叫也記錄
  （功能=minutes）。新增純邏輯模組 themes.py、usage_stats.py 與離線測試。
  UI 尚未實機跑過（建置環境無 PySide6），見 TESTING_T019.md。

## v1.4.0 (2026-12-22)
- EN: AI meeting minutes by default for packages 2/3/4/5 (key points /
  decisions / action items / open questions in the transcript's main
  language; long transcripts chunked then merged; local extract only as
  a clearly-labelled NOT-AI fallback; package 1 gets no minutes; UI
  notice that the transcript is sent to the selected provider, may cost
  API fees, and 4/5 keeping no audio does not keep the transcript
  on-device). Mac/Windows/Linux layer: portable UI/packages/minutes/
  export; Windows WASAPI + Process Loopback unchanged; Linux system
  monitor via PipeWire/PulseAudio parec (no per-app capture); macOS
  capture not implemented and UNVERIFIED (ScreenCaptureKit helper or
  virtual device needed). VERIFICATION_MATRIX.md (OS x app x package);
  sales copy promises nothing unverified.
- 繁中：套餐 2/3/4/5 預設 AI 會議紀要（重點／決議／待辦／待確認，
  語言跟逐字稿原文；長逐字稿分段＋合併；本機節錄只作明標「非 AI」
  的備援；套餐 1 不產生紀要；介面明示逐字稿送到所選供應商、可能
  產生 API 費用，4/5 不存音檔不代表逐字稿不送出本機）。
  Mac／Windows／Linux 跨平台層：介面／套餐／紀要／匯出可攜；
  Windows WASAPI＋Process Loopback 不變；Linux 以 PipeWire/PulseAudio
  parec 抓系統 monitor（不支援指定程式）；macOS 擷取未實作、
  未驗證（待 ScreenCaptureKit 輔助程式或虛擬裝置）。
  VERIFICATION_MATRIX.md（系統×程式×套餐）；文案不承諾未驗證功能。

## v1.3.0 (2026-12-22)
- EN: Package edition — five session packages (1 record only, 2 record+transcript,
  3 record+transcript+translation, 4 transcript only/no audio file,
  5 transcript+translation/no audio file); privacy reminder before every
  recording start (packages 1/2/3 only, no "don't show again"); dual-track
  time-aligned recording (remote + mic + mixed WAV); final transcript, local
  extractive summary, end-of-session text/audio/summary choice; no speaker
  diarization; LINE/WhatsApp/Telegram/Muse per-app capture candidates pending
  step-by-step Windows verification (not promised in sales copy).
- 繁中：套餐版——五種套餐（1 只錄音、2 錄音＋逐字稿、3 錄音＋逐字稿＋翻譯、
  4 逐字稿不存音檔、5 逐字稿＋翻譯不存音檔）；含錄音套餐每次開始前隱私提醒
  （不設「不再顯示」）；雙軌時間對齊錄音（對方軌＋麥克風軌＋混合 WAV）；
  逐字稿定稿、本機擷取式摘要、結束自選文字／音檔／摘要；不做說話人辨識；
  LINE／WhatsApp／Telegram／Muse 指定程式擷取候選待 Windows 逐步驗證
  （販售文案不承諾）。
