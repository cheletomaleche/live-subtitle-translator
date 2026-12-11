"""UI localization (i18n) supporting English and Traditional Chinese."""

from __future__ import annotations

UI_LANGUAGES: list[tuple[str, str]] = [
    ("zh-TW", "繁體中文"),
    ("en", "English"),
]

STRINGS: dict[str, dict[str, str]] = {
    "zh-TW": {
        "window_title": "即時翻譯字幕 (Live Meeting Translator)",
        "header_title": "🎙️ 即時翻譯字幕",
        "start_btn": "▶ 開始翻譯",
        "stop_btn": "⏹ 停止",
        "export_btn": "💾 匯出紀錄",
        "export_tooltip": "將逐字稿與翻譯紀錄存檔為 Markdown / TXT / SRT",
        "clear_btn": "清除",
        "settings_btn": "⚙ 設定",
        "min_tooltip": "縮小至工作列",
        "max_tooltip": "放大 / 還原視窗",
        "close_tooltip": "關閉程式",
        "welcome_hint": "點擊「▶ 開始翻譯」即可擷取 Zoom / Teams / 瀏覽器等任何系統音訊並即時顯示翻譯字幕。",
        "status_ready": "就緒 | {provider} ({model})",
        "status_need_key": "就緒（請先至 ⚙ 設定 輸入 {provider} API Key）",
        "status_connecting": "連線 {provider} ({model}) 中...",
        "status_translating": "翻譯中 ({device}) [{provider} / {model}]",
        "status_stopped": "已停止",
        "status_exported": "已匯出逐字稿至：{filename}",
        "orig_tag": "[原文]",
        "trans_tag": "[譯文]",
        "settings_title": "設定 — 即時會議翻譯字幕",
        "label_ui_lang": "介面語言 (UI Language):",
        "label_provider": "AI 供應商 (Provider):",
        "label_model": "模型 (Model):",
        "label_api_key": "{provider} API Key:",
        "label_audio_source": "擷取音訊來源:",
        "label_font_size": "字幕字體大小:",
        "label_glossary": "領域詞彙表 (Glossary):",
        "device_auto": "自動偵測系統預設輸出 (Recommended)",
        "device_default_tag": " [預設]",
        "glossary_placeholder": (
            "選填：輸入專有名詞、公司縮寫或人名對照，可大幅提升翻譯準確率\n"
            "例如：\nLatency = 延遲\nOKR = 目標與關鍵結果"
        ),
        "claude_asr_note": "提示：Claude 採「語音轉文字 (免費語音辨識 / 若有設定 OpenAI Key 則自動用 Whisper) ＋ Claude 即時翻譯」。",
        "openai_asr_note": "提示：OpenAI 採「gpt-4o-mini-transcribe 語音轉文字 ＋ GPT 即時串流翻譯」。",
        "gemini_asr_note": "提示：Gemini 採「Gemini Live API 原生即時音訊串流翻譯」。",
        "no_transcript_title": "尚無逐字稿內容",
        "no_transcript_msg": "目前沒有可匯出的逐字稿紀錄，請先開始翻譯並擷取語音。",
        "export_dialog_title": "匯出逐字稿與翻譯紀錄",
        "export_filters": "Markdown 逐字稿 (*.md);;純文字 (*.txt);;SRT 字幕檔 (*.srt)",
        "save_error_title": "儲存失敗",
        "save_error_msg": "無法寫入 .env：{err}",
        "md_title": "# 會議即時翻譯逐字稿",
        "md_time": "紀錄時間",
        "md_start_time": "開始時間",
        "md_target_lang": "目標語言",
        "md_total_lines": "總句數",
        "md_orig": "原文",
        "md_trans": "翻譯",
    },
    "en": {
        "window_title": "Live Meeting Translator",
        "header_title": "🎙️ Live Translator",
        "start_btn": "▶ Start",
        "stop_btn": "⏹ Stop",
        "export_btn": "💾 Export",
        "export_tooltip": "Export transcript & translations as Markdown / TXT / SRT",
        "clear_btn": "Clear",
        "settings_btn": "⚙ Settings",
        "min_tooltip": "Minimize to taskbar",
        "max_tooltip": "Maximize / Restore",
        "close_tooltip": "Close",
        "welcome_hint": "Click '▶ Start' to capture system audio from Zoom, Teams, Google Meet, or any browser and display real-time translated subtitles.",
        "status_ready": "Ready | {provider} ({model})",
        "status_need_key": "Ready (Please set your {provider} API Key in ⚙ Settings)",
        "status_connecting": "Connecting to {provider} ({model})...",
        "status_translating": "Translating ({device}) [{provider} / {model}]",
        "status_stopped": "Stopped",
        "status_exported": "Transcript exported to: {filename}",
        "orig_tag": "[Original]",
        "trans_tag": "[Translated]",
        "settings_title": "Settings — Live Meeting Translator",
        "label_ui_lang": "UI Language:",
        "label_provider": "AI Provider:",
        "label_model": "Model:",
        "label_api_key": "{provider} API Key:",
        "label_audio_source": "Audio Source (Loopback):",
        "label_font_size": "Subtitle Font Size:",
        "label_glossary": "Domain Glossary:",
        "device_auto": "Auto-detect Default System Output (Recommended)",
        "device_default_tag": " [Default]",
        "glossary_placeholder": (
            "Optional: Add domain terms, acronyms, or names to improve translation accuracy.\n"
            "Example:\nLatency = 延遲\nOKR = Objectives and Key Results"
        ),
        "claude_asr_note": "Note: Claude uses Speech-to-Text (built-in free ASR, or OpenAI Whisper if OPENAI_API_KEY is set) + Claude streaming translation.",
        "openai_asr_note": "Note: OpenAI uses gpt-4o-mini-transcribe (STT) + GPT streaming translation.",
        "gemini_asr_note": "Note: Gemini uses native real-time audio streaming via Gemini Live API.",
        "no_transcript_title": "No Transcript Yet",
        "no_transcript_msg": "There are no transcript entries to export yet. Start translating first.",
        "export_dialog_title": "Export Transcript",
        "export_filters": "Markdown Transcript (*.md);;Plain Text (*.txt);;SRT Subtitles (*.srt)",
        "save_error_title": "Save Failed",
        "save_error_msg": "Could not write to .env: {err}",
        "md_title": "# Live Meeting Translation Transcript",
        "md_time": "Recorded At",
        "md_start_time": "Started At",
        "md_target_lang": "Target Language",
        "md_total_lines": "Total Utterances",
        "md_orig": "Original",
        "md_trans": "Translation",
    },
}


def tr(lang: str, key: str, **kwargs) -> str:
    """Translate a UI string key for the given UI language ('en' or 'zh-TW')."""
    table = STRINGS.get(lang, STRINGS["en"])
    template = table.get(key, STRINGS["en"].get(key, key))
    return template.format(**kwargs) if kwargs else template
