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
from audio_levels import PcmConverter, SpeechGate, pcm_rms_peak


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
    # True when WASAPI reports an ACTIVE audio session for this process
    # (or a descendant): it is actually playing sound right now, so it
    # beats a same-brand sibling with no session (v1.5.4).
    has_audio_session: bool = False

    @property
    def display_label(self) -> str:
        title = self.window_title.strip()
        if len(title) > 42:
            title = title[:39] + "..."
        mark = " 🔊" if self.has_audio_session else ""
        if title:
            return f"{self.exe_name} — {title} (PID {self.pid}){mark}"
        return f"{self.exe_name} (PID {self.pid}){mark}"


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


# ---------------------------------------------------------- audio sessions
# Which PIDs are actually playing audio right now (IAudioSessionManager2
# on the default render endpoint). Best-effort: any COM failure returns
# an empty set and enumeration behaves as before.
_CLSID_MMDeviceEnumerator = "{BCDE0395-E52F-467C-8E3D-C4579291692E}"
_IID_IMMDeviceEnumerator = "{A95664D2-9614-4F35-A746-DE8DB63617E6}"
_IID_IAudioSessionManager2 = "{77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F}"
_IID_IAudioSessionControl2 = "{BFB7FF88-7239-4FC9-8FA2-07C950BE9C6D}"
# vtable indices
# IMMDeviceEnumerator: GetDefaultAudioEndpoint=4
# IMMDevice: Activate=3
# IAudioSessionManager2: GetSessionEnumerator=5
# IAudioSessionEnumerator: GetCount=3, GetSession=4
# IAudioSessionControl: GetState=3 ; Control2: GetProcessId=14
_AUDIO_SESSION_STATE_ACTIVE = 1


ole32.CoCreateInstance.argtypes = [
    ctypes.POINTER(GUID),
    ctypes.c_void_p,
    wt.DWORD,
    ctypes.POINTER(GUID),
    ctypes.POINTER(ctypes.c_void_p),
]
ole32.CoCreateInstance.restype = ctypes.c_long


def _com_method(ptr, index, restype, argtypes):
    vtbl = ctypes.cast(
        ctypes.cast(ptr, ctypes.POINTER(ctypes.c_void_p))[0],
        ctypes.POINTER(ctypes.c_void_p))
    return ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)(vtbl[index])


def _audio_session_states() -> tuple[set[int], set[int]]:
    """Return (active_pids, all_session_pids) across ALL active render endpoints.

    Enumerating every active render endpoint (instead of only eConsole default)
    ensures sessions routed to Speakers while Headphones are plugged in (or
    vice versa) are still detected. Best-effort: returns (set(), set()) on
    any COM failure.
    """
    active_pids: set[int] = set()
    all_pids: set[int] = set()
    hr_co = ole32.CoInitializeEx(None, COINIT_MULTITHREADED)
    ptrs: list[ctypes.c_void_p] = []
    try:
        enumerator = ctypes.c_void_p()
        hr = ole32.CoCreateInstance(
            ctypes.byref(GUID.from_str(_CLSID_MMDeviceEnumerator)), None, 23,
            ctypes.byref(GUID.from_str(_IID_IMMDeviceEnumerator)),
            ctypes.byref(enumerator))
        if hr != 0 or not enumerator.value:
            return active_pids, all_pids
        ptrs.append(enumerator)

        # IMMDeviceEnumerator::EnumAudioEndpoints = vtable[3](eRender=0, DEVICE_STATE_ACTIVE=1)
        enum_eps = _com_method(
            enumerator, 3, ctypes.c_long,
            [ctypes.c_int, wt.DWORD, ctypes.POINTER(ctypes.c_void_p)])
        coll = ctypes.c_void_p()
        if enum_eps(enumerator, 0, 1, ctypes.byref(coll)) != 0 or not coll.value:
            return active_pids, all_pids
        ptrs.append(coll)

        ep_count = wt.UINT(0)
        get_ep_count = _com_method(
            coll, 3, ctypes.c_long, [ctypes.POINTER(wt.UINT)])
        if get_ep_count(coll, ctypes.byref(ep_count)) != 0:
            return active_pids, all_pids
        get_ep_item = _com_method(
            coll, 4, ctypes.c_long,
            [wt.UINT, ctypes.POINTER(ctypes.c_void_p)])

        iid_mgr2 = GUID.from_str(_IID_IAudioSessionManager2)
        iid_ctrl2 = GUID.from_str(_IID_IAudioSessionControl2)

        for ep_idx in range(ep_count.value):
            device = ctypes.c_void_p()
            if get_ep_item(coll, ep_idx, ctypes.byref(device)) != 0 or not device.value:
                continue
            ptrs.append(device)
            manager = ctypes.c_void_p()
            activate = _com_method(
                device, 3, ctypes.c_long,
                [ctypes.POINTER(GUID), wt.DWORD, ctypes.c_void_p,
                 ctypes.POINTER(ctypes.c_void_p)])
            if activate(device, ctypes.byref(iid_mgr2), 23, None,
                        ctypes.byref(manager)) != 0 or not manager.value:
                continue
            ptrs.append(manager)
            session_enum = ctypes.c_void_p()
            get_enum = _com_method(
                manager, 5, ctypes.c_long, [ctypes.POINTER(ctypes.c_void_p)])
            if get_enum(manager, ctypes.byref(session_enum)) != 0 \
                    or not session_enum.value:
                continue
            ptrs.append(session_enum)
            count = ctypes.c_int(0)
            get_count = _com_method(
                session_enum, 3, ctypes.c_long, [ctypes.POINTER(ctypes.c_int)])
            if get_count(session_enum, ctypes.byref(count)) != 0:
                continue
            get_session = _com_method(
                session_enum, 4, ctypes.c_long,
                [ctypes.c_int, ctypes.POINTER(ctypes.c_void_p)])
            for i in range(count.value):
                control = ctypes.c_void_p()
                if get_session(session_enum, i, ctypes.byref(control)) != 0 \
                        or not control.value:
                    continue
                ptrs.append(control)
                state = ctypes.c_int(0)
                get_state = _com_method(
                    control, 3, ctypes.c_long, [ctypes.POINTER(ctypes.c_int)])
                if get_state(control, ctypes.byref(state)) != 0:
                    continue
                if state.value not in (0, _AUDIO_SESSION_STATE_ACTIVE):
                    continue  # skip Expired (2)
                control2 = ctypes.c_void_p()
                qi = _com_method(
                    control, 0, ctypes.c_long,
                    [ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p)])
                if qi(control, ctypes.byref(iid_ctrl2),
                      ctypes.byref(control2)) != 0 or not control2.value:
                    continue
                ptrs.append(control2)
                pid = wt.DWORD(0)
                get_pid = _com_method(
                    control2, 14, ctypes.c_long, [ctypes.POINTER(wt.DWORD)])
                if get_pid(control2, ctypes.byref(pid)) == 0 and pid.value:
                    p_int = int(pid.value)
                    all_pids.add(p_int)
                    if state.value == _AUDIO_SESSION_STATE_ACTIVE:
                        active_pids.add(p_int)
    except Exception:
        pass
    finally:
        for ptr in reversed(ptrs):
            _com_release(ptr)
        if hr_co in (0, 1):
            ole32.CoUninitialize()
    return active_pids, all_pids


def audio_session_pids() -> set[int]:
    """PIDs with an ACTIVE render audio session; empty on any failure."""
    active_pids, _ = _audio_session_states()
    return active_pids


def _descendant_depths(
    root_pid: int, procs: dict[int, tuple[int, str]]
) -> dict[int, int]:
    """Return {pid: depth} for root_pid (depth 0) and all descendants."""
    children: dict[int, list[int]] = {}
    for pid, (parent, _exe) in procs.items():
        children.setdefault(parent, []).append(pid)
    depths: dict[int, int] = {root_pid: 0}
    queue_bfs: list[int] = [root_pid]
    while queue_bfs:
        cur = queue_bfs.pop(0)
        d = depths[cur]
        for ch in children.get(cur, ()):
            if ch not in depths:
                depths[ch] = d + 1
                queue_bfs.append(ch)
    return depths


def resolve_process_loopback_pid(
    root_pid: int,
    procs: dict[int, tuple[int, str]] | None = None,
    active_pids: set[int] | None = None,
    all_session_pids: set[int] | None = None,
) -> int:
    """Resolve the best target PID for Windows Process Loopback.

    Windows ``PROCESS_LOOPBACK_MODE_INCLUDE_TARGET_PROCESS_TREE`` only
    captures Depth 0 (the target PID) and Depth 1 (its direct children);
    Depth >= 2 (grandchildren) silently yields all-zero audio buffers with
    no error! WebView2 apps (Muse.Root.exe, WhatsApp.Root.exe, ms-teams.exe,
    LINE WebView) spawn ``msedgewebview2.exe`` (Depth 1) ->
    ``msedgewebview2.exe --utility-sub-type=audio.mojom.AudioService``
    (Depth 2). Targeting the direct parent of that Depth >= 2 audio process
    (e.g. the WebView2 browser root) places the AudioService at Depth 1 so
    Process Loopback captures it AND survives AudioService restarts.
    """
    if procs is None:
        procs = _snapshot_processes()
    if root_pid not in procs:
        return root_pid
    if active_pids is None or all_session_pids is None:
        act, all_s = _audio_session_states()
        if active_pids is None:
            active_pids = act
        if all_session_pids is None:
            all_session_pids = all_s

    depths = _descendant_depths(root_pid, procs)

    def _cover_pid(audio_pid: int) -> int:
        # Prefer direct parent inside root_pid's tree so audio_pid is at
        # Depth 1 (also covers future AudioService respawns under it).
        parent_pid = procs.get(audio_pid, (0, ""))[0]
        if parent_pid in depths and parent_pid != root_pid:
            return parent_pid
        return audio_pid

    # 1. Active audio session inside tree: if at depth >= 2, move target down.
    active_in_tree = [p for p in active_pids if p in depths]
    if active_in_tree:
        deep_active = [p for p in active_in_tree if depths[p] >= 2]
        if deep_active:
            deep_active.sort(key=lambda p: depths[p], reverse=True)
            return _cover_pid(deep_active[0])
        return root_pid

    # 2. Existing (even Inactive) audio session at depth >= 2 (e.g. Muse/Teams/WhatsApp WebView2 AudioService).
    deep_sessions = [p for p in all_session_pids if p in depths and depths[p] >= 2]
    if deep_sessions:
        deep_sessions.sort(key=lambda p: depths[p], reverse=True)
        return _cover_pid(deep_sessions[0])

    # 3. Freshly launched WebView2 app whose AudioService hasn't spawned yet:
    #    target the direct msedgewebview2.exe child if root_pid itself has no session.
    if root_pid not in all_session_pids:
        wv_children = [
            p for p, d in depths.items()
            if d == 1 and procs.get(p, (0, ""))[1].lower() == "msedgewebview2.exe"
        ]
        if len(wv_children) == 1:
            return wv_children[0]

    return root_pid


def list_audio_target_apps() -> list[TargetApp]:
    """Enumerate reasonable audio-capable Windows applications (meeting apps, browsers, media players, or currently playing apps) with root PIDs."""
    procs = _snapshot_processes()
    my_pid = os.getpid()
    seen_roots: dict[int, TargetApp] = {}

    # Known browsers, meeting/communications apps, and media players.
    known_apps: dict[str, str] = {
        "brave.exe": "Brave Browser",
        "chrome.exe": "Google Chrome",
        "msedge.exe": "Microsoft Edge",
        "firefox.exe": "Mozilla Firefox",
        "opera.exe": "Opera Browser",
        "vivaldi.exe": "Vivaldi Browser",
        "arc.exe": "Arc Browser",
        "zoom.exe": "Zoom",
        "ms-teams.exe": "Microsoft Teams",
        "teams.exe": "Microsoft Teams",
        "discord.exe": "Discord",
        "slack.exe": "Slack",
        "skype.exe": "Skype",
        "webex.exe": "Webex",
        "ciscocollabhost.exe": "Webex",
        "line.exe": "LINE",
        "whatsapp.root.exe": "WhatsApp",
        "whatsapp.exe": "WhatsApp",
        "telegram.exe": "Telegram",
        "muse.root.exe": "Muse",
        "muse.exe": "Muse",
        "weixin.exe": "WeChat",
        "wechat.exe": "WeChat",
        "signal.exe": "Signal",
        "spotify.exe": "Spotify",
        "vlc.exe": "VLC Media Player",
        "potplayermini64.exe": "PotPlayer",
        "potplayermini.exe": "PotPlayer",
        "mpv.exe": "mpv",
        "foobar2000.exe": "foobar2000",
        "itunes.exe": "iTunes",
        "applemusic.exe": "Apple Music",
    }

    # Internal / helper / non-audio processes to never list directly.
    never_show_exes = {
        "explorer.exe",
        "textinputhost.exe",
        "applicationframehost.exe",
        "systemsettings.exe",
        "shellexperiencehost.exe",
        "searchhost.exe",
        "startmenuexperiencehost.exe",
        "nvidia overlay.exe",
        "msedgewebview2.exe",
        "linemediaplayer.exe",
        "outlook.exe",
        "olk.exe",
        "antigravity.exe",
        "cua-driver.exe",
        "code.exe",
        "cursor.exe",
        "notepad.exe",
        "windowsterminal.exe",
        "powershell.exe",
        "cmd.exe",
        "taskmgr.exe",
    }

    def _known_label(exe_name: str) -> str | None:
        low = exe_name.lower()
        if low in known_apps:
            return known_apps[low]
        if low.endswith(".root.exe"):
            return known_apps.get(low[:-len(".root.exe")] + ".exe")
        return None

    # Query active audio sessions first so we can include any app that is
    # actively playing audio right now, while keeping irrelevant idle apps
    # (Outlook, IDE, editors, system helpers) out of the dropdown.
    try:
        session_pids = audio_session_pids()
    except Exception:
        session_pids = set()

    children: dict[int, list[int]] = {}
    for pid, (parent, _exe) in procs.items():
        children.setdefault(parent, []).append(pid)

    def _tree_has_session(root: int) -> bool:
        if not session_pids:
            return False
        stack, seen = [root], set()
        while stack:
            cur = stack.pop()
            if cur in session_pids:
                return True
            if cur in seen:
                continue
            seen.add(cur)
            stack.extend(children.get(cur, []))
        return False

    visible_titles: dict[int, str] = {}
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
        if not exe_name or exe_name.lower() in never_show_exes:
            return True

        # Keep first visible window title per root PID.
        if root_pid not in visible_titles:
            visible_titles[root_pid] = title

        # Include only if it's a known audio/meeting/browser/media app OR currently playing sound.
        if _known_label(exe_name) is not None or _tree_has_session(root_pid):
            if root_pid not in seen_roots:
                seen_roots[root_pid] = TargetApp(
                    pid=root_pid,
                    exe_name=exe_name,
                    window_title=title,
                    has_audio_session=_tree_has_session(root_pid),
                )
        return True

    user32.EnumWindows(WNDENUMPROC(_enum_cb), 0)

    # Also include running known browsers, meeting apps, and media players even if minimized to tray.
    for pid, (_, exe_name) in procs.items():
        label = _known_label(exe_name)
        if label is not None and pid != my_pid:
            root_pid, root_exe = _find_root_pid(pid, procs)
            if root_pid not in seen_roots:
                seen_roots[root_pid] = TargetApp(
                    pid=root_pid,
                    exe_name=root_exe,
                    window_title=visible_titles.get(root_pid, label),
                    has_audio_session=_tree_has_session(root_pid),
                )

    # Sort call apps first (Muse before browsers, matching auto mode),
    # then browsers, then media players; actively playing apps float up.
    priority_names = (
        "muse.root.exe",
        "muse.exe",
        "line.exe",
        "whatsapp.root.exe",
        "whatsapp.exe",
        "telegram.exe",
        "zoom.exe",
        "ms-teams.exe",
        "teams.exe",
        "discord.exe",
        "slack.exe",
        "chrome.exe",
        "brave.exe",
        "msedge.exe",
        "firefox.exe",
    )

    def _sort_key(app: TargetApp):
        low = app.exe_name.lower()
        if low in priority_names:
            prio = priority_names.index(low)
        elif low.endswith(".root.exe"):
            plain = low[:-len(".root.exe")] + ".exe"
            prio = priority_names.index(plain) if plain in priority_names else 99
        else:
            prio = 99
        return (0 if app.has_audio_session else 1, prio, low, app.window_title.lower())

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
        max_utterance_sec: float = 4.5,
        on_error: Callable[[str], None] | None = None,
        raw_tap: Callable[[bytes], None] | None = None,
        on_silence_warning: Callable[[], None] | None = None,
        on_level: Callable[[float, int, str], None] | None = None,
    ) -> None:
        self.raw_tap = raw_tap
        self.on_level = on_level
        # Diagnostics (v1.5.4): visible in the mini-window status line
        # so "is any signal arriving?" is answerable at a glance.
        self.last_rms = 0.0
        self.frames_received = 0
        self.silent_packets = 0
        self.format_desc = ""
        self.target_pid = target_pid
        self.effective_pid = target_pid
        self.target_app_name = target_app_name or f"PID {target_pid}"
        self.silence_threshold = silence_threshold
        self.silence_hangover_sec = silence_hangover_sec
        self.max_utterance_sec = max_utterance_sec
        self.on_error = on_error
        self.on_silence_warning = on_silence_warning
        # Pre-volume capture: works while Windows output is muted.
        self.capture_mode = "process"
        self.volume_independent = True
        self._gate = SpeechGate(
            silence_hangover_sec=silence_hangover_sec,
            max_utterance_sec=max_utterance_sec,
            on_silence_warning=on_silence_warning,
        )

        self.audio_queue: queue.Queue[bytes | None] = queue.Queue(maxsize=150)
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self.active_device_name: str = (
            f"App: {self.target_app_name} [Process loopback · mute-proof]")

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

    def _activate(self, pid: int | None = None):
        """ActivateAudioInterfaceAsync for the resolved target process tree.

        Mode is INCLUDE_TARGET_PROCESS_TREE (0). Because Windows only
        includes Depth 0 and Depth 1 (direct children) and silently zeros
        Depth >= 2 (grandchildren like WebView2 AudioService), callers pass
        ``self.effective_pid`` from ``resolve_process_loopback_pid``.
        """
        capture_pid = self.effective_pid if pid is None else pid
        async_op = ctypes.c_void_p()
        audio_client = ctypes.c_void_p()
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
                capture_pid,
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

        _com_release(async_op)
        return audio_client

    def _open_capture_pipeline(self, capture_pid: int, h_evt: wt.HANDLE):
        """Activate + negotiate format + start IAudioCaptureClient for capture_pid."""
        self.effective_pid = capture_pid
        audio_client = self._activate(capture_pid)

        def _bind_ac(ac):
            vtbl = ctypes.cast(
                ctypes.cast(ac, ctypes.POINTER(ctypes.c_void_p))[0],
                ctypes.POINTER(ctypes.c_void_p),
            )
            return (
                ctypes.WINFUNCTYPE(
                    ctypes.c_long, ctypes.c_void_p, ctypes.c_int, wt.DWORD,
                    ctypes.c_longlong, ctypes.c_longlong,
                    ctypes.POINTER(WAVEFORMATEX), ctypes.c_void_p,
                )(vtbl[3]),
                ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p)(vtbl[10]),
                ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p)(vtbl[11]),
                ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, wt.HANDLE)(vtbl[13]),
                ctypes.WINFUNCTYPE(
                    ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(GUID),
                    ctypes.POINTER(ctypes.c_void_p),
                )(vtbl[14]),
            )

        init_fn, start_fn, stop_fn, set_evt_fn, get_svc_fn = _bind_ac(audio_client)

        candidates = [
            (48000, 2, 32, True, False),
            (48000, 2, 16, False, False),
            (44100, 2, 16, False, False),
            (TARGET_SAMPLE_RATE, 1, 16, False, True),
        ]
        converter = None
        init_errors = []
        for idx, (rate, channels, bits, is_float, autoconvert) in enumerate(candidates):
            block = channels * (bits // 8)
            wfx = WAVEFORMATEX(
                wFormatTag=3 if is_float else 1,
                nChannels=channels,
                nSamplesPerSec=rate,
                nAvgBytesPerSec=rate * block,
                nBlockAlign=block,
                wBitsPerSample=bits,
                cbSize=0,
            )
            flags = (AUDCLNT_STREAMFLAGS_LOOPBACK
                     | AUDCLNT_STREAMFLAGS_EVENTCALLBACK)
            if autoconvert:
                flags |= (AUDCLNT_STREAMFLAGS_AUTOCONVERTPCM
                          | AUDCLNT_STREAMFLAGS_SRC_DEFAULT_QUALITY)
            hr = init_fn(audio_client, AUDCLNT_SHAREMODE_SHARED,
                         flags, 0, 0, ctypes.byref(wfx), None)
            if hr == 0:
                converter = PcmConverter(rate, channels, bits, is_float,
                                         TARGET_SAMPLE_RATE)
                self.format_desc = (
                    f"{rate}Hz {channels}ch "
                    f"{'float32' if is_float else f'pcm{bits}'}")
                pid_tag = (
                    f"PID {self.target_pid}->{capture_pid}"
                    if capture_pid != self.target_pid
                    else f"PID {self.target_pid}"
                )
                self.active_device_name = (
                    f"App: {self.target_app_name} ({pid_tag})"
                    f" [Process loopback · mute-proof · {self.format_desc}]")
                break
            init_errors.append(
                f"{rate}Hz/{channels}ch/{bits}b hr={hex(hr & 0xffffffff)}")
            _com_release(audio_client)
            audio_client = ctypes.c_void_p()
            if idx + 1 < len(candidates):
                audio_client = self._activate(capture_pid)
                init_fn, start_fn, stop_fn, set_evt_fn, get_svc_fn = _bind_ac(audio_client)

        if converter is None:
            raise RuntimeError(
                "IAudioClient::Initialize failed for all formats: "
                + "; ".join(init_errors))

        hr = set_evt_fn(audio_client, h_evt)
        if hr != 0:
            _com_release(audio_client)
            raise RuntimeError(f"SetEventHandle failed (hr={hex(hr & 0xffffffff)})")

        cap_client = ctypes.c_void_p()
        hr = get_svc_fn(audio_client, ctypes.byref(IID_IAudioCaptureClient), ctypes.byref(cap_client))
        if hr != 0 or not cap_client.value:
            _com_release(audio_client)
            raise RuntimeError(f"GetService(IAudioCaptureClient) failed (hr={hex(hr & 0xffffffff)})")

        cc_vtbl = ctypes.cast(
            ctypes.cast(cap_client, ctypes.POINTER(ctypes.c_void_p))[0],
            ctypes.POINTER(ctypes.c_void_p),
        )
        get_buffer_fn = ctypes.WINFUNCTYPE(
            ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p),
            ctypes.POINTER(wt.UINT), ctypes.POINTER(wt.DWORD),
            ctypes.POINTER(ctypes.c_uint64), ctypes.POINTER(ctypes.c_uint64),
        )(cc_vtbl[3])
        release_buffer_fn = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, wt.UINT)(cc_vtbl[4])
        get_next_pkt_fn = ctypes.WINFUNCTYPE(
            ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(wt.UINT)
        )(cc_vtbl[5])

        hr = start_fn(audio_client)
        if hr != 0:
            _com_release(cap_client)
            _com_release(audio_client)
            raise RuntimeError(f"IAudioClient::Start failed (hr={hex(hr & 0xffffffff)})")

        return (
            audio_client, cap_client, stop_fn,
            get_buffer_fn, release_buffer_fn, get_next_pkt_fn, converter,
        )

    def _run(self) -> None:
        hr_co = ole32.CoInitializeEx(None, COINIT_MULTITHREADED)
        audio_client = ctypes.c_void_p()
        cap_client = ctypes.c_void_p()
        stop_fn = None
        h_evt = None
        started = False

        try:
            h_evt = kernel32.CreateEventW(None, False, False, None)
            initial_pid = resolve_process_loopback_pid(self.target_pid)
            (
                audio_client, cap_client, stop_fn,
                get_buffer_fn, release_buffer_fn, get_next_pkt_fn, converter,
            ) = self._open_capture_pipeline(initial_pid, h_evt)
            started = True

            pcm_accum = bytearray()
            last_level_at = 0.0
            last_retarget_at = time.monotonic()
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
                            n_bytes = num_frames.value * converter.frame_bytes
                            if n_bytes > 0:
                                self.frames_received += num_frames.value
                                if (buf_flags.value & AUDCLNT_BUFFERFLAGS_SILENT) or not data_ptr.value:
                                    self.silent_packets += 1
                                    raw = b"\x00" * n_bytes
                                else:
                                    raw = ctypes.string_at(data_ptr.value, n_bytes)
                                pcm_accum.extend(converter.convert(raw))
                        finally:
                            release_buffer_fn(cap_client, num_frames.value)

                    while len(pcm_accum) >= chunk_bytes:
                        pcm16 = bytes(pcm_accum[:chunk_bytes])
                        del pcm_accum[:chunk_bytes]
                        self.last_rms, _peak = pcm_rms_peak(pcm16)
                        items, raw = self._gate.process(pcm16)
                        if self.raw_tap:
                            self.raw_tap(raw)
                        for item in items:
                            self._put_item(item)

                # Dynamic retargeting: if silent, check whether an ACTIVE audio
                # session spawned inside target_pid's descendant tree outside
                # effective_pid's Depth 0..1 reach (e.g. WebView2 AudioService).
                if self.last_rms < 0.0002 and now - last_retarget_at >= 1.5:
                    last_retarget_at = now
                    try:
                        procs = _snapshot_processes()
                        active_pids, all_s = _audio_session_states()
                        depths = _descendant_depths(self.target_pid, procs)
                        active_in_tree = [p for p in active_pids if p in depths]
                        if active_in_tree:
                            covered = any(
                                p == self.effective_pid
                                or procs.get(p, (0, ""))[0] == self.effective_pid
                                for p in active_in_tree
                            )
                            if not covered:
                                new_pid = resolve_process_loopback_pid(
                                    self.target_pid, procs, active_pids, all_s
                                )
                                if new_pid != self.effective_pid:
                                    if started and stop_fn is not None:
                                        stop_fn(audio_client)
                                    _com_release(cap_client)
                                    _com_release(audio_client)
                                    cap_client = ctypes.c_void_p()
                                    audio_client = ctypes.c_void_p()
                                    started = False
                                    pcm_accum.clear()
                                    (
                                        audio_client, cap_client, stop_fn,
                                        get_buffer_fn, release_buffer_fn,
                                        get_next_pkt_fn, converter,
                                    ) = self._open_capture_pipeline(new_pid, h_evt)
                                    started = True
                    except Exception:
                        pass

                # Watchdog: turn-end + long-silence warning even when
                # the target app sends no frames at all.
                for item in self._gate.poll(now):
                    self._put_item(item)
                if self.on_level and now - last_level_at >= 0.25:
                    last_level_at = now
                    try:
                        self.on_level(self.last_rms, self.effective_pid,
                                      self.format_desc)
                    except Exception:
                        pass
                    # Decay so a stopped stream reads as no signal.
                    self.last_rms *= 0.5

            if started and stop_fn is not None:
                stop_fn(audio_client)

        except Exception as exc:
            if self.on_error:
                self.on_error(f"Process Loopback error: {exc}")
        finally:
            _com_release(cap_client)
            _com_release(audio_client)
            if h_evt:
                kernel32.CloseHandle(h_evt)
            if hr_co in (0, 1):
                ole32.CoUninitialize()
