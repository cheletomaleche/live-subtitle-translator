# Verification Matrix / 驗證矩陣 (T-019, v1.5.0)

Rule: a cell counts as supported only after a real-device test.
Offline/unit tests prove logic, not capture. Sales copy must not
promise anything marked pending/unverified here.
原則：實機測過才算支援；離線測試只證明邏輯、不證明擷取。
販售文案不得承諾本表標示待測／未驗證的功能。

Status key: ✅ real-device verified · 🧪 offline/unit tested only ·
⏳ pending real-device test · ❌ not implemented / unverified

## Capture layer / 擷取層

| OS | System audio | Per-app (LINE/WhatsApp/Telegram/Muse) | Microphone |
|---|---|---|---|
| Windows | WASAPI loopback 🧪⏳ | Process Loopback 🧪⏳ (Muse exe name still to confirm via `verify_t014_audio.py --list`) | pyaudiowpatch 🧪⏳ |
| Linux | PipeWire/PulseAudio monitor via `parec` 🧪 (depends on distro/desktop; no live desktop test yet) | ❌ not offered — falls back to system monitor with an on-screen note | `parec` default source 🧪 |
| macOS | ❌ not implemented (needs ScreenCaptureKit helper, macOS 13+, screen-recording permission, or a virtual audio device) — UNVERIFIED, no Mac available | ❌ not implemented | PyAudio if installed 🧪⏳ |

## Portable layer / 可攜層 (UI, packages, transcript/translation, AI minutes, export)

| Layer | Windows | Linux | macOS |
|---|---|---|---|
| UI + five packages + privacy reminder (1/2/3) | 🧪⏳ | 🧪 (imports cleanly; Qt UI not run here) | 🧪⏳ (imports guarded; not run on a Mac) |
| AI meeting minutes 2/3/4/5 (chunk + merge, local fallback labelled) | 🧪⏳ (needs supervisor's API key test) | 🧪 | 🧪⏳ |
| Package 1 = no minutes; 4/5 = no audio file | 🧪 | 🧪 | 🧪 |
| T-019 layout: setup cards C / mini window B / results page | 🧪⏳ (logic + i18n/theme tests; Qt UI not run in build env — no PySide6; needs Windows run per TESTING_T019.md) | 🧪⏳ (same; not run) | 🧪⏳ (same; capture still ❌) |
| War Room four themes paper/midnight/sage/lavender (lavender default) | 🧪⏳ (theme data/stylesheet unit-tested; visual check pending) | 🧪⏳ | 🧪⏳ |
| Token dashboard + live usage bar (counts only, no money) | 🧪⏳ (usage_stats aggregation/estimation unit-tested; live provider usage pending real call) | 🧪⏳ | 🧪⏳ |
| AI-minutes usage recording (feature=minutes) | 🧪⏳ (fake-HTTP tested incl. usage metadata parsing; real provider pending) | 🧪 | 🧪⏳ |
| Export (md/txt/srt) + end-of-session copy choice | 🧪⏳ | 🧪 | 🧪⏳ |

## Packages × OS (end-to-end, real device)

| Package | Windows | Linux | macOS |
|---|---|---|---|
| 1 record only | ⏳ | ⏳ (system monitor + mic) | ❌ capture missing |
| 2 record + transcript | ⏳ | ⏳ | ❌ capture missing |
| 3 record + transcript + translation | ⏳ | ⏳ | ❌ capture missing |
| 4 transcript, no audio file | ⏳ | ⏳ | ❌ capture missing |
| 5 transcript + translation, no audio file | ⏳ | ⏳ | ❌ capture missing |

## What unblocks each pending cell / 待測解除條件

- Windows: supervisor runs `TESTING_T019.md` (layout/theme/token checks
  against previews cb-preview-1..4, incl. the T-016/T-017 capture checks
  and one AI-minutes run per provider he uses).
- Linux: one real desktop session (note distro, desktop, PipeWire vs
  PulseAudio, `parec --version`) with a call playing.
- macOS: a concrete Mac + macOS version, then either a ScreenCaptureKit
  helper or a virtual-device (e.g. BlackHole) route, tested end to end.
  Until then macOS capture stays UNVERIFIED and unpromised.
