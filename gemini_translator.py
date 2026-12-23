"""Gemini Live API real-time audio-to-subtitle translator."""

from __future__ import annotations

import asyncio
import queue
import threading
from typing import Callable

import zhconv
from google import genai
from google.genai import types

from crash_guard import log_crash, sanitize, valid_api_key
from platform_audio import create_system_capturer


DEFAULT_MODEL = "gemini-3.5-live-translate-preview"

# (model_id, display_label, api_version, is_live_translate)
MODEL_OPTIONS: list[tuple[str, str, str, bool]] = [
    ("gemini-3.5-live-translate-preview", "gemini-3.5-live-translate-preview（預設・高速即時翻譯）", "v1beta", True),
    ("gemini-4-live-translate", "gemini-4-live-translate（穩定版・專用即時翻譯）", "v1beta", True),
    ("gemini-live-1", "gemini-live-1（穩定旗艦＋Glossary）", "v1beta", False),
    ("gemini-4-live", "gemini-4-live（旗艦＋Glossary）", "v1beta", False),
    ("gemini-3.8-live", "gemini-3.8-live（低延遲＋Glossary）", "v1beta", False),
    ("gemini-3.1-flash-live-preview", "gemini-3.1-flash-live-preview（輕量快速）", "v1beta", False),
    ("gemini-2.5-flash-native-audio-latest", "gemini-2.5-flash-native-audio-latest", "v1beta", False),
]

MODEL_META: dict[str, tuple[str, bool]] = {
    m_id: (api_ver, is_translate) for m_id, _, api_ver, is_translate in MODEL_OPTIONS
}

# (display_label, prompt_name, language_code)
LANGUAGE_OPTIONS: list[tuple[str, str, str]] = [
    ("繁體中文 (zh-TW)", "Traditional Chinese (繁體中文)", "zh-TW"),
    ("English", "English", "en"),
    ("日本語", "Japanese (日本語)", "ja"),
    ("한국어", "Korean (한국어)", "ko"),
    ("Español", "Spanish (Español)", "es"),
    ("Français", "French (Français)", "fr"),
    ("Deutsch", "German (Deutsch)", "de"),
    ("Tiếng Việt", "Vietnamese (Tiếng Việt)", "vi"),
]


def build_system_instruction(target_language: str, glossary: str = "") -> str:
    """Build a focused simultaneous-interpretation prompt for subtitle output."""
    glossary_block = ""
    if glossary.strip():
        glossary_block = (
            "\nDomain glossary / preferred terms (preserve or translate accordingly):\n"
            f"{glossary.strip()}\n"
        )

    return (
        "You are a real-time simultaneous interpreter for live video meetings "
        "(Zoom, Microsoft Teams, Google Meet, etc.).\n"
        f"Translate every spoken utterance immediately, accurately, and concisely into {target_language}.\n"
        "Rules:\n"
        "1. Output ONLY the translated subtitle text. Never add greetings, explanations, "
        "labels, brackets, or conversational replies.\n"
        "2. Respond as fast as possible with short, natural subtitle phrases.\n"
        "3. If the target language is Traditional Chinese (繁體中文 / zh-TW), you MUST "
        "STRICTLY use Traditional Chinese characters (台灣正體漢字) ONLY. NEVER output "
        "Simplified Chinese characters (嚴禁輸出任何簡體字).\n"
        "4. If the speaker is already speaking the target language, output a clean "
        "transcription in that target language.\n"
        "5. Ignore background noise, music, or unintelligible sounds (output nothing).\n"
        f"{glossary_block}"
    )


class GeminiLiveTranslator:
    """Streams 16kHz PCM audio from WasapiLoopbackCapturer to Gemini Live API."""

    def __init__(
        self,
        api_key: str,
        target_language: str = "Traditional Chinese (繁體中文)",
        target_language_code: str = "zh-TW",
        glossary: str = "",
        device_index: int | None = None,
        device_name: str = "",
        target_pid: int | None = None,
        target_app_name: str = "",
        model: str = DEFAULT_MODEL,
        on_original: Callable[[str], None] | None = None,
        on_translated: Callable[[str], None] | None = None,
        on_turn_complete: Callable[[], None] | None = None,
        on_status: Callable[[str], None] | None = None,
        on_error: Callable[[str], None] | None = None,
        on_silence_warning: Callable[[], None] | None = None,
        on_level=None,
        on_usage: Callable[[int, int, int], None] | None = None,
        translate: bool = True,
        on_audio_chunk: Callable[[bytes], None] | None = None,
    ) -> None:
        self.translate = translate
        self.on_audio_chunk = on_audio_chunk
        self.api_key = api_key
        self.target_language = target_language
        self.target_language_code = target_language_code
        self.glossary = glossary
        self.device_index = device_index
        self.device_name = device_name
        self.target_pid = target_pid
        self.target_app_name = target_app_name
        self.model = model

        self.on_original = on_original
        self.on_translated = on_translated
        self.on_turn_complete = on_turn_complete
        self.on_status = on_status
        self.on_error = on_error
        self.on_silence_warning = on_silence_warning
        self.on_level = on_level
        self.on_usage = on_usage

        self._stop_event = threading.Event()
        self._pause_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._capturer = None

    def set_paused(self, paused: bool) -> None:
        if paused:
            self._pause_event.set()
        else:
            self._pause_event.clear()

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._thread_entry, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._capturer:
            self._capturer.stop()
        if self._thread:
            self._thread.join(timeout=3.0)
            self._thread = None

    def _emit_status(self, msg: str) -> None:
        if self.on_status:
            self.on_status(msg)

    def _emit_error(self, msg: str) -> None:
        if self.on_error:
            self.on_error(msg)

    def _thread_entry(self) -> None:
        try:
            asyncio.run(self._run_loop())
        except Exception as exc:  # never take the window down
            log_crash("gemini thread", exc, self.api_key)
            self._emit_error(sanitize(f"連線錯誤：{exc}", self.api_key))

    async def _run_loop(self) -> None:
        if not valid_api_key(self.api_key):
            self._emit_error(
                "API key 格式不正確（不可含空白或換行），"
                "請到設定重新貼上正確的 key。")
            return
        # Live API performs continuous streaming & server-side VAD; do NOT
        # artificially chop continuous speech every 4.5s (which aborts
        # mid-sentence translations and causes skipped/desynced outputs).
        self._capturer = create_system_capturer(
            device_index=self.device_index,
            device_name=self.device_name,
            target_pid=self.target_pid,
            target_app_name=self.target_app_name,
            on_error=self._emit_error,
            raw_tap=self.on_audio_chunk,
            on_silence_warning=self.on_silence_warning,
            on_notice=self._emit_status,
            on_level=self.on_level,
            max_utterance_sec=3600.0,
            silence_hangover_sec=0.8,
        )
        self._capturer.start()

        api_ver, is_translate_model = MODEL_META.get(self.model, ("v1beta", False))
        client = genai.Client(
            api_key=self.api_key,
            http_options={"api_version": api_ver},
        )
        if is_translate_model:
            live_tr_kwargs = dict(
                response_modalities=[types.Modality.AUDIO],
                translation_config=types.TranslationConfig(
                    target_language_code=self.target_language_code,
                    echo_target_language=True,
                ),
                input_audio_transcription=types.AudioTranscriptionConfig(),
                output_audio_transcription=types.AudioTranscriptionConfig(),
            )
            if self.glossary.strip():
                live_tr_kwargs["system_instruction"] = types.Content(
                    parts=[types.Part(text=(
                        f"Translate smoothly into {self.target_language}. "
                        f"Preferred terms:\n{self.glossary.strip()}"
                    ))]
                )
            config = types.LiveConnectConfig(**live_tr_kwargs)
        else:
            config = types.LiveConnectConfig(
                response_modalities=[types.Modality.AUDIO],
                system_instruction=types.Content(
                    parts=[types.Part(text=(
                        build_system_instruction(self.target_language, self.glossary)
                        if self.translate else
                        "Transcribe the spoken audio verbatim in its original "
                        "language. Output only the transcription, no translation, "
                        "no labels or explanations."
                    ))]
                ),
                input_audio_transcription=types.AudioTranscriptionConfig(),
                output_audio_transcription=types.AudioTranscriptionConfig(),
                realtime_input_config=types.RealtimeInputConfig(
                    automatic_activity_detection=types.AutomaticActivityDetection(
                        end_of_speech_sensitivity=types.EndSensitivity.END_SENSITIVITY_HIGH,
                        silence_duration_ms=300,
                    )
                ),
                context_window_compression=types.ContextWindowCompressionConfig(
                    sliding_window=types.SlidingWindow()
                ),
            )

        reconnect_delay = 1.0
        while not self._stop_event.is_set():
            try:
                self._emit_status("連線 Gemini Live API 中...")
                async with client.aio.live.connect(model=self.model, config=config) as session:
                    dev_name = self._capturer.active_device_name or "系統音訊"
                    self._emit_status(f"翻譯中 ({dev_name})")
                    reconnect_delay = 1.0
                    if self.on_usage:
                        self.on_usage(0, 0, 1)  # 1 Live session connect

                    sender_task = asyncio.create_task(
                        self._send_audio(session, is_translate_model)
                    )
                    receiver_task = asyncio.create_task(self._receive_events(session))
                    done, pending = await asyncio.wait(
                        {sender_task, receiver_task},
                        return_when=asyncio.FIRST_COMPLETED,
                    )
                    for task in pending:
                        task.cancel()
                    for task in done:
                        exc = task.exception()
                        if exc and not isinstance(exc, asyncio.CancelledError):
                            raise exc
            except Exception as exc:
                if self._stop_event.is_set():
                    break
                msg = sanitize(str(exc), self.api_key)
                if any(k in msg.lower() for k in
                       ("api key", "api_key", "unauthorized",
                        "permission denied", "invalid x-goog")):
                    # Bad key: retrying forever only spams; stop cleanly.
                    self._emit_error(
                        f"連線失敗（key 可能不正確，已停止重連）：{msg}")
                    break
                self._emit_error(
                    f"連線中斷，{reconnect_delay:.0f} 秒後重連：{msg}")
                await asyncio.sleep(reconnect_delay)
                reconnect_delay = min(reconnect_delay * 2, 10.0)

        self._capturer.stop()
        self._emit_status("已停止")

    async def _send_audio(self, session, is_translate_model: bool = False) -> None:
        assert self._capturer is not None
        audio_q = self._capturer.audio_queue
        was_paused = False
        # 300ms of 16kHz 16-bit mono silence so continuous Live Translate
        # detects a natural breath pause without aborting output generation.
        silence_tail = b"\x00" * (16000 * 2 * 300 // 1000)
        while not self._stop_event.is_set():
            try:
                chunk = await asyncio.to_thread(audio_q.get, True, 0.25)
            except queue.Empty:
                if self._pause_event.is_set() and not was_paused:
                    was_paused = True
                    try:
                        await session.send_realtime_input(audio_stream_end=True)
                    except Exception:
                        pass
                continue

            if self._pause_event.is_set():
                if not was_paused:
                    was_paused = True
                    try:
                        await session.send_realtime_input(audio_stream_end=True)
                    except Exception:
                        pass
                continue
            was_paused = False

            if chunk is None:
                if is_translate_model:
                    # Live Translate is a continuous pipeline: send a brief
                    # silence tail instead of audio_stream_end=True so pending
                    # translations are NEVER aborted mid-sentence.
                    await session.send_realtime_input(
                        audio=types.Blob(data=silence_tail, mime_type="audio/pcm;rate=16000")
                    )
                else:
                    await session.send_realtime_input(audio_stream_end=True)
            else:
                await session.send_realtime_input(
                    audio=types.Blob(data=chunk, mime_type="audio/pcm;rate=16000")
                )

    def _normalize_output(self, text: str) -> str:
        if self.target_language_code == "zh-TW":
            return zhconv.convert(text, "zh-tw")
        return text

    async def _receive_events(self, session) -> None:
        prev_in = 0
        prev_out = 0
        while not self._stop_event.is_set():
            async for response in session.receive():
                if self._stop_event.is_set():
                    return

                um = getattr(response, "usage_metadata", None)
                if um and self.on_usage:
                    cur_in = int(getattr(um, "prompt_token_count", 0) or 0)
                    cur_out = int(
                        getattr(um, "response_token_count", 0)
                        or getattr(um, "candidates_token_count", 0)
                        or 0
                    )
                    # Live API reports cumulative session totals; emit deltas only.
                    d_in = cur_in - prev_in if cur_in >= prev_in else cur_in
                    d_out = cur_out - prev_out if cur_out >= prev_out else cur_out
                    prev_in, prev_out = cur_in, cur_out
                    if d_in > 0 or d_out > 0:
                        self.on_usage(d_in, d_out, 0)

                content = getattr(response, "server_content", None)
                if not content:
                    continue

                if getattr(content, "input_transcription", None):
                    text = content.input_transcription.text
                    if text and self.on_original:
                        self.on_original(text)

                if getattr(content, "output_transcription", None):
                    text = content.output_transcription.text
                    if text and self.translate and self.on_translated:
                        self.on_translated(self._normalize_output(text))

                if getattr(content, "model_turn", None) and content.model_turn.parts:
                    for part in content.model_turn.parts:
                        if getattr(part, "text", None) and self.translate and self.on_translated:
                            self.on_translated(self._normalize_output(part.text))

                if getattr(content, "turn_complete", False) and self.on_turn_complete:
                    self.on_turn_complete()
