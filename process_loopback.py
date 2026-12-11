"""Windows 10/11 Application (Process) Loopback audio capture via pure ctypes COM.

Captures audio from a specific target application and its entire child process tree
(including multi-process browsers like Brave, Chrome, Edge, Firefox, Zoom, Teams)
even when Windows master speaker output is muted.
"""

from __future__ import annotations

import array
import ctypes
import ctypes.wintypes as wt
import math
import os
import queue
import threading
import time
from dataclasses import dataclass
from typing import Callable

try:
    import audioop
except ImportError:
    audioop = None

from audio_capture import TARGET_SAMPLE_RATE


ole32 = ctypes.windll.ole32
kernel32 = ctypes.windll.kernel32
user32 = ctypes.windll.user32
mmdevapi = ctypes.windll.LoadLibrary("Mmdevapi.dll")

# COM / WASAPI constants
COINIT_MULTITHREADED = 0x0
VT_BLOB = 65
AUDIOCLIENT_ACTIVATION_TYPE_PROCESS_LOOPBACK = 1
PROCESS_LOOPBACK_MODE_INCLUDE_TARGET_PROCESS_TREE = 0

AUDCLNT_SHAREMODE_SHARED = 0
AUDCLNT_STREAMFLAGS_LOOPBACK = 0x00020000
AUDCLNT_STREAMFLAGS_EVENTCALLBACK = 0x00040000
AUDCLNT_STREAMFLAGS_AUTOCONVERTPCM = 0x80000000
AUDCLNT_STREAMFLAGS_SRC_DEFAULT_QUALITY = 0x08000000
AUDCLNT_BUFFERFLAGS_SILENT = 0x2

TH32CS_SNAPPROCESS = 0x00000002
WAIT_OBJECT_0 = 0x00000000


class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", ctypes.c_ulong),
        ("Data2", ctypes.c_ushort),
        ("Data3", ctypes.c_ushort),
        ("Data4", ctypes.c_ubyte * 8),
    ]

    @classmethod
    def from_str(cls, s: str) -> "GUID":
        g = cls()
        ole32.CLSIDFromString(ctypes.c_wchar_p(s), ctypes.byref(g))
        return g


IID_IUnknown = GUID.from_str("{00000000-0000-0000-C000-000000000046}")
IID_IAgileObject = GUID.from_str("{94EA2B94-E9CC-49E0-C0FF-EE64CA8F5B90}")
IID_IActivateHandler = GUID.from_str("{41D949AB-9862-444A-80F6-C261334DA5EB}")
IID_IAudioClient = GUID.from_str("{1CB9AD4C-DBFA-4c32-B178-C2F568A703B2}")
IID_IAudioCaptureClient = GUID.from_str("{C8ADBD64-E71E-48a0-A4DE-185C395CD317}")


def _guid_eq(p_guid: int, ref_guid: GUID) -> bool:
    return ctypes.string_at(p_guid, 16) == bytes(ref_guid)


class AUDIOCLIENT_PROCESS_LOOPBACK_PARAMS(ctypes.Structure):
    _fields_ = [
        ("TargetProcessId", wt.DWORD),
        ("ProcessLoopbackMode", ctypes.c_int),
    ]


class AUDIOCLIENT_ACTIVATION_PARAMS(ctypes.Structure):
    _fields_ = [
        ("ActivationType", ctypes.c_int),
        ("ProcessLoopbackParams", AUDIOCLIENT_PROCESS_LOOPBACK_PARAMS),
    ]


class BLOB(ctypes.Structure):
    _fields_ = [
        ("cbSize", wt.ULONG),
        ("pBlobData", ctypes.c_void_p),
    ]


class PROPVARIANT_BLOB(ctypes.Structure):
    _fields_ = [
        ("vt", ctypes.c_ushort),
        ("wReserved1", ctypes.c_ushort),
        ("wReserved2", ctypes.c_ushort),
        ("wReserved3", ctypes.c_ushort),
        ("blob", BLOB),
    ]


class WAVEFORMATEX(ctypes.Structure):
    _fields_ = [
        ("wFormatTag", wt.WORD),
        ("nChannels", wt.WORD),
        ("nSamplesPerSec", wt.DWORD),
        ("nAvgBytesPerSec", wt.DWORD),
        ("nBlockAlign", wt.WORD),
        ("wBitsPerSample", wt.WORD),
        ("cbSize", wt.WORD),
    ]


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wt.DWORD),
        ("cntUsage", wt.DWORD),
        ("th32ProcessID", wt.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wt.DWORD),
        ("cntThreads", wt.DWORD),
        ("th32ParentProcessID", wt.DWORD),
        ("pcPriClassBase", ctypes.c_long),
        ("dwFlags", wt.DWORD),
        ("szExeFile", ctypes.c_wchar * 260),
    ]


kernel32.CreateToolhelp32Snapshot.argtypes = [wt.DWORD, wt.DWORD]
kernel32.CreateToolhelp32Snapshot.restype = wt.HANDLE
kernel32.Process32FirstW.argtypes = [wt.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
kernel32.Process32FirstW.restype = wt.BOOL
kernel32.Process32NextW.argtypes = [wt.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
kernel32.Process32NextW.restype = wt.BOOL
kernel32.CloseHandle.argtypes = [wt.HANDLE]
kernel32.CloseHandle.restype = wt.BOOL
kernel32.CreateEventW.argtypes = [ctypes.c_void_p, wt.BOOL, wt.BOOL, ctypes.c_wchar_p]
kernel32.CreateEventW.restype = wt.HANDLE
kernel32.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
kernel32.WaitForSingleObject.restype = wt.DWORD

user32.IsWindowVisible.argtypes = [wt.HWND]
user32.IsWindowVisible.restype = wt.BOOL
user32.GetWindowTextLengthW.argtypes = [wt.HWND]
user32.GetWindowTextLengthW.restype = ctypes.c_int
user32.GetWindowTextW.argtypes = [wt.HWND, ctypes.c_wchar_p, ctypes.c_int]
user32.GetWindowTextW.restype = ctypes.c_int
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.GetWindowThreadProcessId.restype = wt.DWORD


QI_FUNC = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p))
ADDREF_FUNC = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)
RELEASE_FUNC = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)
COMPLETED_FUNC = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p)


class _HandlerVTable(ctypes.Structure):
    _fields_ = [
        ("QueryInterface", QI_FUNC),
        ("AddRef", ADDREF_FUNC),
        ("Release", RELEASE_FUNC),
        ("ActivateCompleted", COMPLETED_FUNC),
    ]


class _HandlerObj(ctypes.Structure):
    _fields_ = [("lpVtbl", ctypes.POINTER(_HandlerVTable))]


mmdevapi.ActivateAudioInterfaceAsync.argtypes = [
    ctypes.c_wchar_p,
    ctypes.POINTER(GUID),
    ctypes.c_void_p,
    ctypes.c_void_p,
    ctypes.POINTER(ctypes.c_void_p),
]
mmdevapi.ActivateAudioInterfaceAsync.restype = ctypes.c_long


@dataclass
class TargetApp:
    pid: int
    exe_name: str
    window_title: str

    @property
    def display_label(self) -> str:
        title = self.window_title.strip()
        if len(title) > 42:
            title = title[:39] + "..."
        if title:
            return f"{self.exe_name} — {title} (PID {self.pid})"
        return f"{self.exe_name} (PID {self.pid})"


def _snapshot_processes() -> dict[int, tuple[int, str]]:
    """Return {pid: (parent_pid, exe_name)} for all running processes."""
    procs: dict[int, tuple[int, str]] = {}
    snap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snap == -1 or snap == 0:
        return procs
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        if kernel32.Process32FirstW(snap, ctypes.byref(entry)):
            while True:
                procs[entry.th32ProcessID] = (entry.th32ParentProcessID, entry.szExeFile)
                if not kernel32.Process32NextW(snap, ctypes.byref(entry)):
                    break
    finally:
        kernel32.CloseHandle(snap)
    return procs


def _find_root_pid(pid: int, procs: dict[int, tuple[int, str]]) -> tuple[int, str]:
    """Walk up parent PIDs while parent shares the same executable name (crucial for browsers)."""
    if pid not in procs:
        return pid, ""
    exe = procs[pid][1]
    exe_lower = exe.lower()
    cur = pid
    visited = {cur}
    while True:
        parent_pid, _ = procs[cur]
        if parent_pid in visited or parent_pid not in procs:
            break
        if procs[parent_pid][1].lower() == exe_lower:
            cur = parent_pid
            visited.add(cur)
        else:
            break
    return cur, exe


def list_audio_target_apps() -> list[TargetApp]:
    """Enumerate visible Windows applications (browsers, Zoom, Teams, players) with root PIDs."""
    procs = _snapshot_processes()
    my_pid = os.getpid()
    seen_roots: dict[int, TargetApp] = {}

    ignored_exes = {
        "explorer.exe",
        "textinputhost.exe",
        "applicationframehost.exe",
        "systemsettings.exe",
        "shellexperiencehost.exe",
        "searchhost.exe",
        "startmenuexperiencehost.exe",
        "nvidia overlay.exe",
    }

    WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

    def _enum_cb(hwnd, lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return True
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        title = buf.value.strip()
        if not title:
            return True

        win_pid = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(win_pid))
        pid = win_pid.value
        if pid == my_pid or pid == 0:
            return True

        root_pid, exe_name = _find_root_pid(pid, procs)
        if not exe_name or exe_name.lower() in ignored_exes:
            return True

        if root_pid not in seen_roots:
            seen_roots[root_pid] = TargetApp(pid=root_pid, exe_name=exe_name, window_title=title)
        return True

    user32.EnumWindows(WNDENUMPROC(_enum_cb), 0)

    # Also include running known browsers, meeting apps, and media players even if minimized to tray
    known_apps: dict[str, str] = {
        "brave.exe": "Brave Browser",
        "chrome.exe": "Google Chrome",
        "msedge.exe": "Microsoft Edge",
        "firefox.exe": "Mozilla Firefox",
        "opera.exe": "Opera Browser",
        "vivaldi.exe": "Vivaldi Browser",
        "zoom.exe": "Zoom",
        "ms-teams.exe": "Microsoft Teams",
        "teams.exe": "Microsoft Teams",
        "discord.exe": "Discord",
        "slack.exe": "Slack",
        "line.exe": "LINE",
        "weixin.exe": "WeChat",
        "wechat.exe": "WeChat",
        "spotify.exe": "Spotify",
        "vlc.exe": "VLC Media Player",
        "potplayermini64.exe": "PotPlayer",
    }
    for pid, (_, exe_name) in procs.items():
        low = exe_name.lower()
        if low in known_apps and pid != my_pid:
            root_pid, root_exe = _find_root_pid(pid, procs)
            if root_pid not in seen_roots:
                seen_roots[root_pid] = TargetApp(
                    pid=root_pid,
                    exe_name=root_exe,
                    window_title=known_apps[low],
                )

    # Sort browsers and meeting apps to the top for convenience
    priority_names = (
        "brave.exe",
        "chrome.exe",
        "msedge.exe",
        "firefox.exe",
        "zoom.exe",
        "ms-teams.exe",
        "teams.exe",
        "discord.exe",
        "line.exe",
    )

    def _sort_key(app: TargetApp):
        low = app.exe_name.lower()
        prio = priority_names.index(low) if low in priority_names else 99
        return (prio, low, app.window_title.lower())

    return sorted(seen_roots.values(), key=_sort_key)


def _calc_rms_int16(pcm_bytes: bytes) -> float:
    if not pcm_bytes:
        return 0.0
    if audioop is not None:
        return audioop.rms(pcm_bytes, 2) / 32768.0
    samples = array.array("h")
    samples.frombytes(pcm_bytes)
    if not samples:
        return 0.0
    return math.sqrt(sum(s * s for s in samples) / len(samples)) / 32768.0


def _com_release(ptr: ctypes.c_void_p) -> None:
    if not ptr or not ptr.value:
        return
    try:
        vtbl = ctypes.cast(ctypes.cast(ptr, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
        release_fn = RELEASE_FUNC(vtbl[2])
        release_fn(ptr)
    except Exception:
        pass


class ProcessLoopbackCapturer:
    """Captures 16kHz mono PCM audio directly from a target process tree via Windows Process Loopback."""

    def __init__(
        self,
        target_pid: int,
        target_app_name: str = "",
        silence_threshold: float = 0.0015,
        silence_hangover_sec: float = 0.45,
        max_utterance_sec: float = 12.0,
        on_error: Callable[[str], None] | None = None,
    ) -> None:
        self.target_pid = target_pid
        self.target_app_name = target_app_name or f"PID {target_pid}"
        self.silence_threshold = silence_threshold
        self.silence_hangover_sec = silence_hangover_sec
        self.max_utterance_sec = max_utterance_sec
        self.on_error = on_error

        self.audio_queue: queue.Queue[bytes | None] = queue.Queue(maxsize=150)
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self.active_device_name: str = f"App: {self.target_app_name}"

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=2.0)
            self._thread = None

    def _put_item(self, item: bytes | None) -> None:
        try:
            self.audio_queue.put_nowait(item)
        except queue.Full:
            try:
                self.audio_queue.get_nowait()
            except queue.Empty:
                pass
            try:
                self.audio_queue.put_nowait(item)
            except queue.Full:
                pass

    def _run(self) -> None:
        hr_co = ole32.CoInitializeEx(None, COINIT_MULTITHREADED)
        async_op = ctypes.c_void_p()
        audio_client = ctypes.c_void_p()
        cap_client = ctypes.c_void_p()
        h_evt = None
        started = False

        try:
            done_evt = threading.Event()
            ref_cnt = [1]

            def _qi(this, riid, ppv):
                if _guid_eq(riid, IID_IUnknown) or _guid_eq(riid, IID_IAgileObject) or _guid_eq(riid, IID_IActivateHandler):
                    ppv[0] = this
                    ref_cnt[0] += 1
                    return 0
                ppv[0] = 0
                return -2147467262  # E_NOINTERFACE

            def _addref(this):
                ref_cnt[0] += 1
                return ref_cnt[0]

            def _release(this):
                ref_cnt[0] -= 1
                return ref_cnt[0]

            def _completed(this, op):
                done_evt.set()
                return 0

            # Keep strong references to callbacks & vtable for duration of activation
            qi_cb = QI_FUNC(_qi)
            ar_cb = ADDREF_FUNC(_addref)
            rel_cb = RELEASE_FUNC(_release)
            comp_cb = COMPLETED_FUNC(_completed)
            vtbl = _HandlerVTable(qi_cb, ar_cb, rel_cb, comp_cb)
            handler = _HandlerObj(ctypes.pointer(vtbl))

            params = AUDIOCLIENT_ACTIVATION_PARAMS(
                AUDIOCLIENT_ACTIVATION_TYPE_PROCESS_LOOPBACK,
                AUDIOCLIENT_PROCESS_LOOPBACK_PARAMS(
                    self.target_pid,
                    PROCESS_LOOPBACK_MODE_INCLUDE_TARGET_PROCESS_TREE,
                ),
            )
            pv = PROPVARIANT_BLOB(
                VT_BLOB,
                0,
                0,
                0,
                BLOB(ctypes.sizeof(params), ctypes.addressof(params)),
            )

            hr = mmdevapi.ActivateAudioInterfaceAsync(
                r"VAD\Process_Loopback",
                ctypes.byref(IID_IAudioClient),
                ctypes.byref(pv),
                ctypes.byref(handler),
                ctypes.byref(async_op),
            )
            if hr != 0:
                raise RuntimeError(f"ActivateAudioInterfaceAsync failed (hr={hex(hr & 0xffffffff)})")

            if not done_evt.wait(5.0):
                raise RuntimeError("Timed out waiting for Process Loopback activation")

            op_vtbl = ctypes.cast(
                ctypes.cast(async_op, ctypes.POINTER(ctypes.c_void_p))[0],
                ctypes.POINTER(ctypes.c_void_p),
            )
            get_result = ctypes.WINFUNCTYPE(
                ctypes.c_long,
                ctypes.c_void_p,
                ctypes.POINTER(ctypes.c_long),
                ctypes.POINTER(ctypes.c_void_p),
            )(op_vtbl[3])

            act_hr = ctypes.c_long()
            hr = get_result(async_op, ctypes.byref(act_hr), ctypes.byref(audio_client))
            if hr != 0 or act_hr.value != 0 or not audio_client.value:
                raise RuntimeError(
                    f"Process Loopback activate result failed (hr={hex(hr & 0xffffffff)}, act_hr={hex(act_hr.value & 0xffffffff)})"
                )

            ac_vtbl = ctypes.cast(
                ctypes.cast(audio_client, ctypes.POINTER(ctypes.c_void_p))[0],
                ctypes.POINTER(ctypes.c_void_p),
            )
            init_fn = ctypes.WINFUNCTYPE(
                ctypes.c_long,
                ctypes.c_void_p,
                ctypes.c_int,
                wt.DWORD,
                ctypes.c_longlong,
                ctypes.c_longlong,
                ctypes.POINTER(WAVEFORMATEX),
                ctypes.c_void_p,
            )(ac_vtbl[3])
            start_fn = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p)(ac_vtbl[10])
            stop_fn = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p)(ac_vtbl[11])
            set_evt_fn = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, wt.HANDLE)(ac_vtbl[13])
            get_svc_fn = ctypes.WINFUNCTYPE(
                ctypes.c_long,
                ctypes.c_void_p,
                ctypes.POINTER(GUID),
                ctypes.POINTER(ctypes.c_void_p),
            )(ac_vtbl[14])

            wfx = WAVEFORMATEX(
                wFormatTag=1,  # WAVE_FORMAT_PCM
                nChannels=1,
                nSamplesPerSec=TARGET_SAMPLE_RATE,
                nAvgBytesPerSec=TARGET_SAMPLE_RATE * 2,
                nBlockAlign=2,
                wBitsPerSample=16,
                cbSize=0,
            )
            flags = (
                AUDCLNT_STREAMFLAGS_LOOPBACK
                | AUDCLNT_STREAMFLAGS_EVENTCALLBACK
                | AUDCLNT_STREAMFLAGS_AUTOCONVERTPCM
                | AUDCLNT_STREAMFLAGS_SRC_DEFAULT_QUALITY
            )
            hr = init_fn(audio_client, AUDCLNT_SHAREMODE_SHARED, flags, 0, 0, ctypes.byref(wfx), None)
            if hr != 0:
                raise RuntimeError(f"IAudioClient::Initialize failed (hr={hex(hr & 0xffffffff)})")

            h_evt = kernel32.CreateEventW(None, False, False, None)
            hr = set_evt_fn(audio_client, h_evt)
            if hr != 0:
                raise RuntimeError(f"SetEventHandle failed (hr={hex(hr & 0xffffffff)})")

            hr = get_svc_fn(audio_client, ctypes.byref(IID_IAudioCaptureClient), ctypes.byref(cap_client))
            if hr != 0 or not cap_client.value:
                raise RuntimeError(f"GetService(IAudioCaptureClient) failed (hr={hex(hr & 0xffffffff)})")

            cc_vtbl = ctypes.cast(
                ctypes.cast(cap_client, ctypes.POINTER(ctypes.c_void_p))[0],
                ctypes.POINTER(ctypes.c_void_p),
            )
            get_buffer_fn = ctypes.WINFUNCTYPE(
                ctypes.c_long,
                ctypes.c_void_p,
                ctypes.POINTER(ctypes.c_void_p),
                ctypes.POINTER(wt.UINT),
                ctypes.POINTER(wt.DWORD),
                ctypes.POINTER(ctypes.c_uint64),
                ctypes.POINTER(ctypes.c_uint64),
            )(cc_vtbl[3])
            release_buffer_fn = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, wt.UINT)(cc_vtbl[4])
            get_next_pkt_fn = ctypes.WINFUNCTYPE(
                ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(wt.UINT)
            )(cc_vtbl[5])

            hr = start_fn(audio_client)
            if hr != 0:
                raise RuntimeError(f"IAudioClient::Start failed (hr={hex(hr & 0xffffffff)})")
            started = True

            speaking = False
            utterance_start = 0.0
            last_voice_time = 0.0
            pcm_accum = bytearray()
            chunk_bytes = int(TARGET_SAMPLE_RATE * 2 * 0.06)  # ~60ms chunks (1920 bytes)

            while not self._stop_event.is_set():
                wait_res = kernel32.WaitForSingleObject(h_evt, 80)
                now = time.monotonic()

                if wait_res == WAIT_OBJECT_0:
                    while not self._stop_event.is_set():
                        pkt_frames = wt.UINT(0)
                        if get_next_pkt_fn(cap_client, ctypes.byref(pkt_frames)) != 0 or pkt_frames.value == 0:
                            break

                        data_ptr = ctypes.c_void_p()
                        num_frames = wt.UINT(0)
                        buf_flags = wt.DWORD(0)
                        dev_pos = ctypes.c_uint64(0)
                        qpc_pos = ctypes.c_uint64(0)

                        hr_g = get_buffer_fn(
                            cap_client,
                            ctypes.byref(data_ptr),
                            ctypes.byref(num_frames),
                            ctypes.byref(buf_flags),
                            ctypes.byref(dev_pos),
                            ctypes.byref(qpc_pos),
                        )
                        if hr_g != 0:
                            break

                        try:
                            n_bytes = num_frames.value * 2  # 16-bit mono
                            if n_bytes > 0:
                                if (buf_flags.value & AUDCLNT_BUFFERFLAGS_SILENT) or not data_ptr.value:
                                    raw = b"\x00" * n_bytes
                                else:
                                    raw = ctypes.string_at(data_ptr.value, n_bytes)
                                pcm_accum.extend(raw)
                        finally:
                            release_buffer_fn(cap_client, num_frames.value)

                    while len(pcm_accum) >= chunk_bytes:
                        pcm16 = bytes(pcm_accum[:chunk_bytes])
                        del pcm_accum[:chunk_bytes]
                        rms = _calc_rms_int16(pcm16)
                        now = time.monotonic()

                        if rms >= self.silence_threshold:
                            if not speaking:
                                speaking = True
                                utterance_start = now
                            last_voice_time = now
                            self._put_item(pcm16)

                            if now - utterance_start >= self.max_utterance_sec:
                                speaking = False
                                self._put_item(None)
                        elif speaking:
                            if now - last_voice_time <= self.silence_hangover_sec:
                                self._put_item(pcm16)
                            else:
                                speaking = False
                                self._put_item(None)

                # Watchdog check on timeout / silence
                if speaking and (now - last_voice_time > self.silence_hangover_sec):
                    speaking = False
                    self._put_item(None)

            if started:
                stop_fn(audio_client)

        except Exception as exc:
            if self.on_error:
                self.on_error(f"Process Loopback error: {exc}")
        finally:
            _com_release(cap_client)
            _com_release(audio_client)
            _com_release(async_op)
            if h_evt:
                kernel32.CloseHandle(h_evt)
            if hr_co in (0, 1):
                ole32.CoUninitialize()
