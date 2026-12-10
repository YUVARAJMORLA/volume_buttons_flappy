"""Windows wired-earphone & media key listener for Pygame.

Captures Volume Up, Volume Down, and Media Play/Pause (middle button)
events via a Windows low-level keyboard hook (WH_KEYBOARD_LL) on a
dedicated background thread with a Win32 message pump.

When the game window is in the foreground and interception is enabled,
the volume/media keys are consumed so they control the game without
changing the OS volume or triggering background media players.
"""

from __future__ import annotations

import queue
import sys
import threading
from dataclasses import dataclass
from typing import Optional

# Logical actions emitted by the listener
ACTION_UP = "up"
ACTION_DOWN = "down"
ACTION_PAUSE = "pause"


@dataclass(frozen=True)
class MediaKeyEvent:
    """Represents a logical control event from a media/earphone button."""

    action: str
    source: str


class MediaKeyListener:
    """Listens for wired earphone Volume Up, Volume Down, and Middle (Play/Pause) buttons."""

    def __init__(self, intercept_when_focused: bool = True) -> None:
        self.intercept_when_focused = intercept_when_focused
        self._events: queue.Queue[MediaKeyEvent] = queue.Queue()
        self._hwnd: Optional[int] = None
        self._thread: Optional[threading.Thread] = None
        self._thread_id: Optional[int] = None
        self._stop_event = threading.Event()
        self._hook_handle = None
        self._hook_proc_ref = None  # Keep ctypes callback alive
        self._pressed_vks: set[int] = set()

    def set_game_hwnd(self, hwnd: Optional[int]) -> None:
        """Set the Win32 HWND of the Pygame window so we only intercept when focused."""
        self._hwnd = hwnd

    def start(self) -> bool:
        """Start the background hook thread. Returns True if active on Windows."""
        if sys.platform != "win32":
            return False
        if self._thread is not None and self._thread.is_alive():
            return True

        self._stop_event.clear()
        ready_event = threading.Event()
        started_ok = [False]

        def _run() -> None:
            import ctypes
            from ctypes import wintypes

            user32 = ctypes.WinDLL("user32", use_last_error=True)
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

            WH_KEYBOARD_LL = 13
            WM_KEYDOWN = 0x0100
            WM_KEYUP = 0x0101
            WM_SYSKEYDOWN = 0x0104
            WM_SYSKEYUP = 0x0105
            WM_QUIT = 0x0012

            VK_VOLUME_MUTE = 0xAD
            VK_VOLUME_DOWN = 0xAE
            VK_VOLUME_UP = 0xAF
            VK_MEDIA_NEXT_TRACK = 0xB0
            VK_MEDIA_PREV_TRACK = 0xB1
            VK_MEDIA_STOP = 0xB2
            VK_MEDIA_PLAY_PAUSE = 0xB3

            # Some headsets send headset hook or launch media keys; map primary ones
            VK_TO_ACTION = {
                VK_VOLUME_UP: (ACTION_UP, "Vol +"),
                VK_VOLUME_DOWN: (ACTION_DOWN, "Vol -"),
                VK_MEDIA_PLAY_PAUSE: (ACTION_PAUSE, "Middle Btn"),
                VK_MEDIA_STOP: (ACTION_PAUSE, "Stop Btn"),
            }

            LRESULT = ctypes.c_longlong if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_long

            class KBDLLHOOKSTRUCT(ctypes.Structure):
                _fields_ = [
                    ("vkCode", wintypes.DWORD),
                    ("scanCode", wintypes.DWORD),
                    ("flags", wintypes.DWORD),
                    ("time", wintypes.DWORD),
                    ("dwExtraInfo", ctypes.c_size_t),
                ]

            HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)

            user32.SetWindowsHookExW.argtypes = [
                ctypes.c_int,
                HOOKPROC,
                wintypes.HINSTANCE,
                wintypes.DWORD,
            ]
            user32.SetWindowsHookExW.restype = wintypes.HHOOK

            user32.CallNextHookEx.argtypes = [
                wintypes.HHOOK,
                ctypes.c_int,
                wintypes.WPARAM,
                wintypes.LPARAM,
            ]
            user32.CallNextHookEx.restype = LRESULT

            user32.UnhookWindowsHookEx.argtypes = [wintypes.HHOOK]
            user32.UnhookWindowsHookEx.restype = wintypes.BOOL

            user32.GetForegroundWindow.argtypes = []
            user32.GetForegroundWindow.restype = wintypes.HWND

            user32.GetMessageW.argtypes = [
                ctypes.POINTER(wintypes.MSG),
                wintypes.HWND,
                wintypes.UINT,
                wintypes.UINT,
            ]
            user32.GetMessageW.restype = wintypes.BOOL

            user32.PostThreadMessageW.argtypes = [
                wintypes.DWORD,
                wintypes.UINT,
                wintypes.WPARAM,
                wintypes.LPARAM,
            ]
            user32.PostThreadMessageW.restype = wintypes.BOOL

            kernel32.GetCurrentThreadId.argtypes = []
            kernel32.GetCurrentThreadId.restype = wintypes.DWORD

            def _is_game_focused() -> bool:
                if self._hwnd is None:
                    return True
                fg = user32.GetForegroundWindow()
                return fg == self._hwnd

            def _ll_keyboard_proc(nCode: int, wParam: int, lParam: int) -> int:
                if nCode >= 0 and lParam:
                    kb = ctypes.cast(lParam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                    vk = int(kb.vkCode)
                    if vk in VK_TO_ACTION:
                        focused = _is_game_focused()
                        if wParam in (WM_KEYDOWN, WM_SYSKEYDOWN):
                            if focused:
                                action, source = VK_TO_ACTION[vk]
                                # Prevent key-repeat from toggling pause rapidly
                                if action == ACTION_PAUSE:
                                    if vk not in self._pressed_vks:
                                        self._events.put(MediaKeyEvent(action=action, source=source))
                                else:
                                    # Allow single press (and controlled repeat if held)
                                    if vk not in self._pressed_vks:
                                        self._events.put(MediaKeyEvent(action=action, source=source))
                                self._pressed_vks.add(vk)
                                if self.intercept_when_focused:
                                    return 1
                        elif wParam in (WM_KEYUP, WM_SYSKEYUP):
                            self._pressed_vks.discard(vk)
                            if focused and self.intercept_when_focused:
                                return 1
                return user32.CallNextHookEx(self._hook_handle, nCode, wParam, lParam)

            self._thread_id = int(kernel32.GetCurrentThreadId())
            self._hook_proc_ref = HOOKPROC(_ll_keyboard_proc)
            self._hook_handle = user32.SetWindowsHookExW(
                WH_KEYBOARD_LL,
                self._hook_proc_ref,
                None,
                0,
            )

            if not self._hook_handle:
                ready_event.set()
                return

            started_ok[0] = True
            ready_event.set()

            msg = wintypes.MSG()
            while not self._stop_event.is_set():
                ret = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if ret <= 0:  # 0 = WM_QUIT, -1 = error
                    break
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))

            if self._hook_handle:
                user32.UnhookWindowsHookEx(self._hook_handle)
                self._hook_handle = None

        self._thread = threading.Thread(target=_run, name="MediaKeyHookThread", daemon=True)
        self._thread.start()
        ready_event.wait(timeout=2.0)
        return started_ok[0]

    def poll(self) -> list[MediaKeyEvent]:
        """Drain and return all pending MediaKeyEvent items."""
        items: list[MediaKeyEvent] = []
        while True:
            try:
                items.append(self._events.get_nowait())
            except queue.Empty:
                break
        return items

    def stop(self) -> None:
        """Unhook and stop the background message loop."""
        self._stop_event.set()
        if sys.platform == "win32" and self._thread_id is not None:
            try:
                import ctypes

                user32 = ctypes.WinDLL("user32", use_last_error=True)
                WM_QUIT = 0x0012
                user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
            except Exception:
                pass
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=1.0)
        self._thread = None
        self._thread_id = None
