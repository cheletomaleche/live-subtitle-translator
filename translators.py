"""Multi-provider real-time meeting translator backends (Gemini, OpenAI GPT, Anthropic Claude)."""

from __future__ import annotations

import io
import json
import queue
import threading
import wave
from typing import Callable

import httpx
import speech_recognition as sr
import zhconv

from crash_guard import log_crash, sanitize, valid_api_key
from platform_audio import TARGET_SAMPLE_RATE, create_system_capturer
from gemini_translator import (
    DEFAULT_MODEL as GEMINI_DEFAULT_MODEL,
    MODEL_OPTIONS as GEMINI_MODEL_OPTIONS,
    GeminiLiveTranslator,
    build_system_instruction,
)


# (provider_id, display_name, env_var_name)
PROVIDER_OPTIONS: list[tuple[str, str, str]] = [
    ("gemini", "Google Gemini", "GEMINI_API_KEY"),
    ("openai", "OpenAI (GPT)", "OPENAI_API_KEY"),
    ("anthropic", "Anthropic (Claude)", "ANTHROPIC_API_KEY"),
]

PROVIDER_ENV_MAP: dict[str, str] = {pid: env for pid, _, env in PROVIDER_OPTIONS}
PROVIDER_NAME_MAP: dict[str, str] = {pid: name for pid, name, _ in PROVIDER_OPTIONS}

PROVIDER_MODELS: dict[str, list[tuple[str, str]]] = {
    "gemini": [(m_id, label) for m_id, label, _, _ in GEMINI_MODEL_OPTIONS],
    "openai": [
        ("gpt-4o-mini", "gpt-4o-mini (Fast & Low-cost)"),
        ("gpt-4.1-mini", "gpt-4.1-mini (Fast & Accurate)"),
        ("gpt-4o", "gpt-4o (High Quality)"),
        ("gpt-4.1", "gpt-4.1 (Flagship)"),
    ],
    "anthropic": [
        ("claude-3-5-haiku-latest", "claude-3-5-haiku-latest (Fastest)"),
        ("claude-sonnet-4-20250514", "claude-sonnet-4-20250514 (Balanced)"),
        ("claude-3-7-sonnet-latest", "claude-3-7-sonnet-latest (High Quality)"),
    ],
}

DEFAULT_MODEL_BY_PROVIDER: dict[str, str] = {
    "gemini": GEMINI_DEFAULT_MODEL,
    "openai": "gpt-4o-mini",
    "anthropic": "claude-3-5-haiku-latest",
}


def _pcm16_to_wav_bytes(pcm_bytes: bytes, sample_rate: int = TARGET_SAMPLE_RATE) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    return buf.getvalue()


class _BufferedUtteranceTranslator:
    """Base class for turn-buffered audio capture -> STT -> streaming LLM translation."""

    provider_label = "LLM"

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
        model: str = "",
        openai_api_key_fallback: str = "",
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
        self.openai_api_key_fallback = openai_api_key_fallback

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
        self._thread = threading.Thread(target=self._run_guarded, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._capturer:
            self._capturer.stop()
        if self._thread:
            self._thread.join(timeout=3.0)
            self._thread = None

    def _normalize_output(self, text: str) -> str:
        if self.target_language_code == "zh-TW":
            return zhconv.convert(text, "zh-tw")
        return text

    def _emit_status(self, msg: str) -> None:
        if self.on_status:
            self.on_status(msg)

    def _emit_error(self, msg: str) -> None:
        if self.on_error:
            self.on_error(msg)

    def _transcribe_openai(self, client: httpx.Client, wav_bytes: bytes, openai_key: str) -> str:
        resp = client.post(
            "https://api.openai.com/v1/audio/transcriptions",
            headers={"Authorization": f"Bearer {openai_key}"},
            data={"model": "gpt-4o-mini-transcribe"},
            files={"file": ("audio.wav", wav_bytes, "audio/wav")},
            timeout=25.0,
        )
        if resp.status_code != 200:
            raise RuntimeError(f"OpenAI STT HTTP {resp.status_code}: {resp.text[:200]}")
        return resp.json().get("text", "").strip()

    def _transcribe(self, client: httpx.Client, pcm_bytes: bytes) -> str:
        raise NotImplementedError

    def _stream_translate(self, client: httpx.Client, text: str) -> None:
        raise NotImplementedError

    def _run_guarded(self) -> None:
        try:
            if not valid_api_key(self.api_key):
                self._emit_error(
                    "API key 格式不正確（不可含空白或換行），"
                    "請到設定重新貼上正確的 key。")
                return
            self._run()
        except Exception as exc:  # never take the window down
            log_crash(f"{self.provider_label} thread", exc,
                      (self.api_key, self.openai_api_key_fallback))
            self._emit_error(sanitize(
                f"{self.provider_label} error: {exc}",
                (self.api_key, self.openai_api_key_fallback)))

    def _run(self) -> None:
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
        )
        self._capturer.start()

        # Wait briefly for device name to populate
        for _ in range(10):
            if self._capturer.active_device_name or self._stop_event.is_set():
                break
            self._stop_event.wait(0.05)

        dev_name = self._capturer.active_device_name or "System Audio"
        self._emit_status(f"{self.provider_label} / {self.model} ({dev_name})")

        # Min ~0.35s audio (11200 bytes @ 16kHz 16-bit mono), max ~7s (224000 bytes)
        min_bytes = int(TARGET_SAMPLE_RATE * 2 * 0.35)
        max_bytes = int(TARGET_SAMPLE_RATE * 2 * 7.0)
        pcm_buf = bytearray()

        with httpx.Client() as client:
            while not self._stop_event.is_set():
                try:
                    chunk = self._capturer.audio_queue.get(timeout=0.25)
                except queue.Empty:
                    continue

                if self._pause_event.is_set():
                    pcm_buf.clear()
                    continue

                if chunk is not None:
                    pcm_buf.extend(chunk)
                    if len(pcm_buf) < max_bytes:
                        continue

                if len(pcm_buf) < min_bytes:
                    pcm_buf.clear()
                    continue

                utterance = bytes(pcm_buf)
                pcm_buf.clear()

                try:
                    transcript = self._transcribe(client, utterance)
                    if not transcript or self._stop_event.is_set():
                        continue
                    if self.on_original:
                        self.on_original(transcript)
                    if self.translate:
                        self._stream_translate(client, transcript)
                    if self.on_turn_complete:
                        self.on_turn_complete()
                except Exception as exc:
                    if not self._stop_event.is_set():
                        self._emit_error(sanitize(f"{self.provider_label} error: {exc}",
                                         (self.api_key, self.openai_api_key_fallback)))

        self._capturer.stop()
        self._emit_status("Stopped")


class OpenAITranslator(_BufferedUtteranceTranslator):
    """OpenAI Whisper/gpt-4o-mini-transcribe STT + GPT streaming translation."""

    provider_label = "OpenAI"

    def _transcribe(self, client: httpx.Client, pcm_bytes: bytes) -> str:
        wav_bytes = _pcm16_to_wav_bytes(pcm_bytes)
        return self._transcribe_openai(client, wav_bytes, self.api_key)

    def _stream_translate(self, client: httpx.Client, text: str) -> None:
        sys_prompt = build_system_instruction(self.target_language, self.glossary)
        payload = {
            "model": self.model or "gpt-4o-mini",
            "stream": True,
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": text},
            ],
        }
        with client.stream(
            "POST",
            "https://api.openai.com/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=30.0,
        ) as resp:
            if resp.status_code != 200:
                body = resp.read().decode("utf-8", errors="ignore")
                raise RuntimeError(f"OpenAI Chat HTTP {resp.status_code}: {body[:200]}")
            for line in resp.iter_lines():
                if self._stop_event.is_set():
                    break
                if not line or not line.startswith("data: "):
                    continue
                data_str = line[6:].strip()
                if data_str == "[DONE]":
                    break
                try:
                    event = json.loads(data_str)
                    delta = event["choices"][0]["delta"].get("content", "")
                    if delta and self.on_translated:
                        self.on_translated(self._normalize_output(delta))
                except (KeyError, IndexError, json.JSONDecodeError):
                    continue


class ClaudeTranslator(_BufferedUtteranceTranslator):
    """Speech-to-Text (OpenAI Whisper if configured, else built-in Google Web Speech) + Claude streaming."""

    provider_label = "Claude"

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._recognizer = sr.Recognizer()

    def _transcribe(self, client: httpx.Client, pcm_bytes: bytes) -> str:
        if self.openai_api_key_fallback:
            wav_bytes = _pcm16_to_wav_bytes(pcm_bytes)
            return self._transcribe_openai(client, wav_bytes, self.openai_api_key_fallback)

        audio_data = sr.AudioData(pcm_bytes, TARGET_SAMPLE_RATE, 2)
        try:
            return self._recognizer.recognize_google(audio_data).strip()
        except sr.UnknownValueError:
            return ""
        except sr.RequestError as exc:
            raise RuntimeError(f"Speech recognition failed: {exc}") from exc

    def _stream_translate(self, client: httpx.Client, text: str) -> None:
        sys_prompt = build_system_instruction(self.target_language, self.glossary)
        payload = {
            "model": self.model or "claude-3-5-haiku-latest",
            "max_tokens": 512,
            "stream": True,
            "system": sys_prompt,
            "messages": [{"role": "user", "content": text}],
        }
        with client.stream(
            "POST",
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": self.api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json=payload,
            timeout=30.0,
        ) as resp:
            if resp.status_code != 200:
                body = resp.read().decode("utf-8", errors="ignore")
                raise RuntimeError(f"Anthropic HTTP {resp.status_code}: {body[:200]}")
            for line in resp.iter_lines():
                if self._stop_event.is_set():
                    break
                if not line or not line.startswith("data: "):
                    continue
                data_str = line[6:].strip()
                try:
                    event = json.loads(data_str)
                    if event.get("type") == "content_block_delta":
                        delta = event.get("delta", {}).get("text", "")
                        if delta and self.on_translated:
                            self.on_translated(self._normalize_output(delta))
                except json.JSONDecodeError:
                    continue


def create_translator(
    provider: str,
    api_key: str,
    model: str,
    target_language: str,
    target_language_code: str,
    glossary: str = "",
    device_index: int | None = None,
    device_name: str = "",
    target_pid: int | None = None,
    target_app_name: str = "",
    openai_api_key_fallback: str = "",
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
):
    """Factory that creates the matching translator backend for Gemini, OpenAI, or Claude."""
    common_kwargs = dict(
        api_key=api_key,
        target_language=target_language,
        target_language_code=target_language_code,
        glossary=glossary,
        device_index=device_index,
        device_name=device_name,
        target_pid=target_pid,
        target_app_name=target_app_name,
        model=model or DEFAULT_MODEL_BY_PROVIDER.get(provider, GEMINI_DEFAULT_MODEL),
        on_original=on_original,
        on_translated=on_translated,
        on_turn_complete=on_turn_complete,
        on_status=on_status,
        on_error=on_error,
        on_silence_warning=on_silence_warning,
        on_level=on_level,
        on_usage=on_usage,
        translate=translate,
        on_audio_chunk=on_audio_chunk,
    )
    if provider == "openai":
        return OpenAITranslator(**common_kwargs)
    if provider == "anthropic":
        return ClaudeTranslator(openai_api_key_fallback=openai_api_key_fallback, **common_kwargs)
    return GeminiLiveTranslator(**common_kwargs)
