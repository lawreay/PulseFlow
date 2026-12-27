"""Windows desktop input adapter for an explicitly selected text field."""

from __future__ import annotations

import ctypes
import os
import queue
from ctypes import wintypes
from dataclasses import dataclass
from threading import Lock, Timer
from typing import Any


class _Rect(ctypes.Structure):
    _fields_ = [
        ("left", ctypes.c_long),
        ("top", ctypes.c_long),
        ("right", ctypes.c_long),
        ("bottom", ctypes.c_long),
    ]


@dataclass(frozen=True, slots=True)
class CapturedTarget:
    """The selected input point and its owning top-level Windows window."""

    x: int
    y: int
    window_handle: int
    window_title: str
    window_bounds: tuple[int, int, int, int]


class WindowsDesktopInput:
    """Capture one deliberate mouse click and send text to that same window."""

    def __init__(self) -> None:
        self._captured: queue.Queue[CapturedTarget] = queue.Queue(maxsize=1)
        self._listener: Any = None
        self._lock = Lock()

    @staticmethod
    def _user32() -> Any:
        """Return user32 with pointer-sized HWND signatures configured."""
        user32 = ctypes.windll.user32
        signatures = {
            "GetForegroundWindow": ([], wintypes.HWND),
            "GetWindowTextLengthW": ([wintypes.HWND], ctypes.c_int),
            "GetWindowTextW": ([wintypes.HWND, wintypes.LPWSTR, ctypes.c_int], ctypes.c_int),
            "GetWindowRect": ([wintypes.HWND, ctypes.POINTER(_Rect)], wintypes.BOOL),
            "IsWindow": ([wintypes.HWND], wintypes.BOOL),
            "IsIconic": ([wintypes.HWND], wintypes.BOOL),
            "ShowWindow": ([wintypes.HWND, ctypes.c_int], wintypes.BOOL),
            "SetForegroundWindow": ([wintypes.HWND], wintypes.BOOL),
            "GetSystemMetrics": ([ctypes.c_int], ctypes.c_int),
            "GetWindowThreadProcessId": (
                [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)],
                wintypes.DWORD,
            ),
            "AttachThreadInput": (
                [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL],
                wintypes.BOOL,
            ),
            "BringWindowToTop": ([wintypes.HWND], wintypes.BOOL),
        }
        for name, (argtypes, restype) in signatures.items():
            try:
                function = getattr(user32, name)
                function.argtypes = argtypes
                function.restype = restype
            except (AttributeError, TypeError):
                # Simple test doubles do not expose ctypes function signature attributes.
                continue
        return user32

    @staticmethod
    def _activate_window(user32: Any, handle: int) -> None:
        """Activate a target across Windows foreground-thread restrictions.

        Attach the PulseFlow GUI thread to the current foreground and target
        input queues while requesting activation. Always detach afterwards.
        The caller still verifies the foreground HWND before sending anything.
        """
        kernel32 = ctypes.windll.kernel32
        current_thread = int(kernel32.GetCurrentThreadId())
        foreground = int(user32.GetForegroundWindow() or 0)
        foreground_thread = (
            int(user32.GetWindowThreadProcessId(foreground, None)) if foreground else 0
        )
        target_thread = int(user32.GetWindowThreadProcessId(handle, None))
        attached: list[int] = []
        for thread_id in dict.fromkeys((foreground_thread, target_thread)):
            if thread_id and thread_id != current_thread:
                if user32.AttachThreadInput(current_thread, thread_id, True):
                    attached.append(thread_id)
        try:
            user32.BringWindowToTop(handle)
            user32.SetForegroundWindow(handle)
        finally:
            for thread_id in reversed(attached):
                user32.AttachThreadInput(current_thread, thread_id, False)

    @staticmethod
    def _window_title(handle: int) -> str:
        user32 = WindowsDesktopInput._user32()
        length = user32.GetWindowTextLengthW(handle)
        buffer = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(handle, buffer, length + 1)
        return buffer.value or "(untitled window)"

    @staticmethod
    def _window_bounds(handle: int) -> tuple[int, int, int, int]:
        rect = _Rect()
        if not WindowsDesktopInput._user32().GetWindowRect(handle, ctypes.byref(rect)):
            raise RuntimeError("Could not read the target window bounds")
        return rect.left, rect.top, rect.right, rect.bottom

    def begin_capture(self) -> None:
        """Listen for the next left click outside PulseFlow."""
        if os.name != "nt":
            raise RuntimeError("Desktop input targeting is supported on Windows only")
        from pynput import mouse

        with self._lock:
            self._captured = queue.Queue(maxsize=1)

        def on_click(x: int, y: int, button: object, pressed: bool) -> bool | None:
            if not pressed or button is not mouse.Button.left:
                return None

            def capture_after_focus_changes() -> None:
                handle = int(self._user32().GetForegroundWindow() or 0)
                if not handle:
                    return
                try:
                    target = CapturedTarget(
                        int(x),
                        int(y),
                        handle,
                        self._window_title(handle) or "(untitled window)",
                        self._window_bounds(handle),
                    )
                    self._captured.put_nowait(target)
                except queue.Full:
                    pass

            Timer(0.15, capture_after_focus_changes).start()
            return False

        self._listener = mouse.Listener(on_click=on_click)
        self._listener.start()

    def poll_captured_target(self) -> CapturedTarget | None:
        """Return the captured target once, or None while capture is pending."""
        try:
            target = self._captured.get_nowait()
        except queue.Empty:
            return None
        self.cancel_capture()
        return target

    def cancel_capture(self) -> None:
        """Stop the global mouse listener if one is running."""
        listener = self._listener
        self._listener = None
        if listener is not None:
            listener.stop()

    def send_text(self, target: CapturedTarget, text: str) -> None:
        """Activate the captured window, click its input point, paste, and submit."""
        if not text.strip():
            raise ValueError("Cannot send an empty message")

        user32 = self._user32()
        if not user32.IsWindow(target.window_handle):
            raise RuntimeError("The captured target window is no longer available")
        if self._window_bounds(target.window_handle) != target.window_bounds:
            raise RuntimeError("The target window moved or resized. Capture the input box again.")

        import pyautogui
        import pyperclip

        # PulseFlow may cover the captured point after it is restored from target capture.
        # Foreground the captured app before clicking. Never paste unless Windows confirms
        # that the intended window is active.
        if user32.IsIconic(target.window_handle):
            user32.ShowWindow(target.window_handle, 9)  # SW_RESTORE only when minimised
        self._activate_window(user32, target.window_handle)
        pyautogui.sleep(0.15)

        active_handle = int(user32.GetForegroundWindow() or 0)
        if (
            active_handle != target.window_handle
            or self._window_title(active_handle) != target.window_title
            or self._window_bounds(active_handle) != target.window_bounds
        ):
            raise RuntimeError(
                "Could not activate the captured application. "
                "Bring the target window to the foreground and capture the input box again."
            )

        # PyAutoGUI is not reliable for points on secondary monitors on Windows.
        # Fail closed rather than risk pasting into a different focused control.
        screen_width = user32.GetSystemMetrics(0)  # SM_CXSCREEN
        screen_height = user32.GetSystemMetrics(1)  # SM_CYSCREEN
        if not (0 <= target.x < screen_width and 0 <= target.y < screen_height):
            raise RuntimeError(
                "The selected input is on a secondary monitor. "
                "For safety, PulseFlow currently supports targets on the primary monitor only."
            )

        pyautogui.click(target.x, target.y)
        active_handle = int(user32.GetForegroundWindow() or 0)
        if (
            active_handle != target.window_handle
            or self._window_title(active_handle) != target.window_title
            or self._window_bounds(active_handle) != target.window_bounds
        ):
            raise RuntimeError(
                "The captured application is no longer the active target. "
                "Capture the input box again."
            )

        pyperclip.copy(text)
        pyautogui.hotkey("ctrl", "v")
        pyautogui.press("enter")
