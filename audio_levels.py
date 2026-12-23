"""Low-level speech gating + automatic gain for 16 kHz mono PCM16.

Why this exists (v1.5.2): system loopback is post-volume, so a muted or
near-muted Windows output delivers silence / very low-level speech. The
old fixed RMS gate (0.0015) discarded low-level speech before it ever
reached the API. Process loopback (preferred on Windows, see
platform_audio) captures pre-volume audio and is mute-proof, but this
gate is the second line of defence for every capture path:

- adaptive noise floor: speech is detected relative to the observed
  floor, with a much lower absolute minimum than the old fixed gate;
- automatic gain: detected low-level speech is normalised toward a
  recognisable level (capped, peak-limited, smoothed);
- pure silence / steady noise is never amplified and never queued, so
  no noise is sent to the API;
- long total silence raises a one-shot warning callback so the UI can
  hint "system may be muted / wrong device" instead of silently
  showing "Waiting for speech..." forever.

Pure logic, no Qt / PortAudio / network: unit-testable anywhere.
"""
from __future__ import annotations

import array
import math
import time
from typing import Callable


def pcm_rms_peak(pcm: bytes) -> tuple[float, float]:
    """(rms, peak) of PCM16 mono bytes, normalised to 0..1."""
    samples = array.array("h")
    samples.frombytes(pcm[: len(pcm) // 2 * 2])
    if not samples:
        return 0.0, 0.0
    rms = math.sqrt(sum(s * s for s in samples) / len(samples)) / 32768.0
    peak = max(abs(s) for s in samples) / 32768.0
    return rms, peak


def apply_gain(pcm: bytes, gain: float) -> bytes:
    """Scale PCM16 by ``gain`` with hard peak limiting at full scale."""
    if gain == 1.0 or not pcm:
        return pcm
    samples = array.array("h")
    samples.frombytes(pcm[: len(pcm) // 2 * 2])
    out = array.array(
        "h",
        [max(-32768, min(32767, int(round(s * gain)))) for s in samples],
    )
    return out.tobytes()


class SpeechGate:
    """Silence gate + AGC + long-silence warning for PCM16 chunks.

    ``process(pcm)`` returns ``(queue_items, raw_pcm)``: queue_items are
    gain-normalised speech chunks (``None`` marks turn end) for the
    translator queue; raw_pcm is what recording should store (speech
    normalised, silence untouched). ``poll()`` is the watchdog for
    capture paths that stop delivering frames while silent.
    """

    def __init__(
        self,
        *,
        min_speech_rms: float = 0.00035,
        noise_multiplier: float = 5.0,
        target_rms: float = 0.07,
        max_gain: float = 40.0,
        silence_hangover_sec: float = 0.45,
        max_utterance_sec: float = 4.5,
        silence_warning_sec: float = 12.0,
        on_silence_warning: Callable[[], None] | None = None,
    ) -> None:
        self.min_speech_rms = min_speech_rms
        self.noise_multiplier = noise_multiplier
        self.target_rms = target_rms
        self.max_gain = max_gain
        self.silence_hangover_sec = silence_hangover_sec
        self.max_utterance_sec = max_utterance_sec
        self.silence_warning_sec = silence_warning_sec
        self.on_silence_warning = on_silence_warning

        self.noise_floor = 0.00005
        self.gain = 1.0
        self.last_rms = 0.0
        self.speaking = False
        self._utterance_start = 0.0
        self._last_voice = 0.0
        self._started_at: float | None = None
        self._last_speech_at: float | None = None
        self._warned = False

    # ------------------------------------------------------------- core
    def _is_speech(self, rms: float, peak: float) -> bool:
        threshold = max(
            self.min_speech_rms, self.noise_floor * self.noise_multiplier)
        # Peak floor rejects sub-audible rumble; no crest-factor test,
        # so heavily compressed / constant-level speech still passes.
        return rms >= threshold and peak >= 0.0008

    def _update_gain(self, rms: float, peak: float) -> None:
        desired = self.target_rms / max(rms, 1e-9)
        desired = max(1.0, min(self.max_gain, desired))
        if peak > 0:
            desired = min(desired, 0.92 / peak)
            desired = max(1.0, desired)
        # Fast attack (first low-level chunk is already lifted), slow
        # release (no pumping between syllables).
        alpha = 0.65 if desired > self.gain else 0.15
        self.gain += (desired - self.gain) * alpha

    def _maybe_warn(self, now: float) -> None:
        if self._warned or self.on_silence_warning is None:
            return
        reference = self._last_speech_at
        if reference is None:
            reference = self._started_at
        if reference is not None and now - reference >= self.silence_warning_sec:
            self._warned = True
            try:
                self.on_silence_warning()
            except Exception:
                pass  # a UI hint must never kill capture

    def process(
        self, pcm: bytes, now: float | None = None
    ) -> tuple[list[bytes | None], bytes]:
        if not pcm:
            return [], pcm
        now = time.monotonic() if now is None else now
        if self._started_at is None:
            self._started_at = now
        rms, peak = pcm_rms_peak(pcm)
        self.last_rms = rms
        items: list[bytes | None] = []

        if self._is_speech(rms, peak):
            self._update_gain(rms, peak)
            normalised = apply_gain(pcm, self.gain)
            if not self.speaking:
                self.speaking = True
                self._utterance_start = now
            self._last_voice = now
            self._last_speech_at = now
            self._warned = False
            items.append(normalised)
            if now - self._utterance_start >= self.max_utterance_sec:
                self.speaking = False
                items.append(None)
            return items, normalised

        # Non-speech: track the floor slowly (only downward-ish levels,
        # capped so a loud room cannot raise the bar past real speech).
        if rms < self.min_speech_rms * 2:
            self.noise_floor = min(
                0.0006, self.noise_floor * 0.95 + rms * 0.05)
        # Gain decays back toward unity during silence; silence itself
        # is passed through untouched and never queued.
        self.gain += (1.0 - self.gain) * 0.1

        if self.speaking:
            if now - self._last_voice <= self.silence_hangover_sec:
                items.append(apply_gain(pcm, self.gain))
            else:
                self.speaking = False
                items.append(None)
        self._maybe_warn(now)
        return items, pcm

    def poll(self, now: float | None = None) -> list[bytes | None]:
        """Watchdog tick for paths that stop sending frames on silence."""
        now = time.monotonic() if now is None else now
        if self._started_at is None:
            self._started_at = now
        items: list[bytes | None] = []
        if self.speaking and now - self._last_voice > self.silence_hangover_sec:
            self.speaking = False
            items.append(None)
        if not self.speaking:
            self._maybe_warn(now)
        return items


# ------------------------------------------------------- format conversion
# Process Loopback (v1.5.4): capture in a NATIVE format (48 kHz stereo
# float/PCM) and convert here. Asking IAudioClient::Initialize for
# 16 kHz mono + AUTOCONVERTPCM on the virtual process-loopback device
# can yield an all-silent stream on some Windows builds even though
# activation succeeds -- supervisor's muted Muse.Root.exe test got
# exactly that (no error, Token 0, silence warning).
import struct as _struct


class PcmConverter:
    """Stateful native-format -> 16 kHz mono PCM16 converter.

    ``fmt`` = (sample_rate, channels, bits, is_float). Downmix by
    averaging channels, linear-interpolate resample with fractional
    phase carried across buffers (no clicks / drift).
    """

    def __init__(self, sample_rate: int, channels: int, bits: int,
                 is_float: bool, target_rate: int = 16000) -> None:
        self.sample_rate = int(sample_rate)
        self.channels = max(1, int(channels))
        self.bits = int(bits)
        self.is_float = bool(is_float)
        self.target_rate = int(target_rate)
        self._phase = 0.0
        self._last = 0.0

    @property
    def frame_bytes(self) -> int:
        return self.channels * (self.bits // 8)

    def _mono_samples(self, raw: bytes) -> list[float]:
        fb = self.frame_bytes
        n = len(raw) // fb
        raw = raw[: n * fb]
        out: list[float] = []
        if self.is_float and self.bits == 32:
            vals = _struct.unpack("<%df" % (n * self.channels), raw)
        elif self.bits == 16:
            vals = tuple(v / 32768.0 for v in
                         _struct.unpack("<%dh" % (n * self.channels), raw))
        elif self.bits == 32:
            vals = tuple(v / 2147483648.0 for v in
                         _struct.unpack("<%di" % (n * self.channels), raw))
        else:
            return out
        ch = self.channels
        for i in range(n):
            out.append(sum(vals[i * ch:(i + 1) * ch]) / ch)
        return out

    def convert(self, raw: bytes) -> bytes:
        samples = self._mono_samples(raw)
        if not samples:
            return b""
        if self.sample_rate == self.target_rate:
            mono = samples
        else:
            step = self.sample_rate / self.target_rate
            mono = []
            pos = self._phase
            # virtual sample at index -1 is previous buffer's last
            while pos < len(samples):
                i = int(pos)
                frac = pos - i
                a = self._last if i == 0 and frac > 0 and pos < 1 else samples[max(i, 0)]
                b = samples[min(i + 1, len(samples) - 1)]
                mono.append(a + (b - a) * frac)
                pos += step
            self._phase = pos - len(samples)
        self._last = samples[-1]
        return array.array(
            "h",
            [max(-32768, min(32767, int(round(s * 32767)))) for s in mono],
        ).tobytes()


def level_bar(rms: float, width: int = 10) -> str:
    """Tiny RMS meter for the status line, e.g. '▂▂▂▁▁▁▁▁▁▁ -32dB'."""
    if rms <= 0:
        return "▁" * width + " -inf dB"
    db = 20 * math.log10(max(rms, 1e-9))
    filled = max(0, min(width, int(round((db + 60) / 60 * width))))
    return "▂" * filled + "▁" * (width - filled) + f" {db:.0f}dB"
