# T-016 套餐版實測步驟（Windows）/ Testing steps

先做（逐步驗證擷取）：開真實通話、雙方講話，依序跑
`python verify_t014_audio.py --list`（確認 Muse 實際 exe 名稱；瀏覽器通話抓 chrome.exe/brave.exe）
再各跑 `python verify_t014_audio.py --app line.exe --seconds 60`（WhatsApp/Telegram/Muse 換名稱），
聽 verify_out 兩個 WAV 是否完整、看 drift。

再測套餐（`python main.py`，頂欄選套餐）：
1. 套餐1：按開始應跳隱私提醒；按取消不錄；再按開始→確認，講話後停止，結束對話框選音檔，
   sessions/<時間>_pkg1/ 應有 session.wav、session_remote.wav、session_mic.wav，兩軌對齊。
2. 套餐2：同上＋即時逐字稿（無翻譯），結束選文字＋摘要。
3. 套餐3：錄音＋逐字稿＋翻譯即時顯示，結束三項都選。
4. 套餐4：不跳提醒、不產生音檔，只有逐字稿＋摘要。
5. 套餐5：不跳提醒、不產生音檔，逐字稿＋翻譯＋摘要。
6. 套餐1 不需 API Key；套餐2-5 需要。指定程式擷取在 ⚙ 設定選 🎯 程式（LINE/WhatsApp/Telegram/Muse 候選）。
