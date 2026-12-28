"""Windows desktop input adapter for an explicitly selected text field."""

from __future__ import annotations

import ctypes
import os
import queue
import time
from ctypes import wintypes
from dataclasses import dataclass
from threading import Lock, Timer
from typing import Any


class _Point(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


class _Rect(ctypes.Structure):
    _fields_ = [
        ("left", ctypes.c_long),
        ("top", ctypes.c_long),
        ("right", ctypes.c_long),
        ("bottom", ctypes.c_long),
    ]


@dataclass(frozen=True, slots=True)
class UIAutomationTarget:
    """Stable semantic details for a captured editable Windows control."""

    automation_id: str
    control_type: str
    class_name: str
    name: str


@dataclass(frozen=True, slots=True)
class CapturedTarget:
    """The selected input point and its owning top-level Windows window."""

    x: int
    y: int
    window_handle: int
    window_title: str
    window_bounds: tuple[int, int, int, int]
    process_id: int = 0
    ui_automation: UIAutomationTarget | None = None


class WindowsDesktopInput:
    """Capture one deliberate mouse click and send text to that same window."""

    INPUT_SETTLE_SECONDS = 0.05
    ACTIVATION_ATTEMPTS = 3
    ACTIVATION_TIMEOUT_SECONDS = 0.75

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
            "GetClientRect": ([wintypes.HWND, ctypes.POINTER(_Rect)], wintypes.BOOL),
            "ClientToScreen": ([wintypes.HWND, ctypes.POINTER(_Point)], wintypes.BOOL),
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
            "SetWindowPos": (
                [
                    wintypes.HWND,
                    wintypes.HWND,
                    ctypes.c_int,
                    ctypes.c_int,
                    ctypes.c_int,
                    ctypes.c_int,
                    wintypes.UINT,
                ],
                wintypes.BOOL,
            ),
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
            # HWND_TOP + SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW. Raise the
            # target above PulseFlow without making it permanently topmost.
            user32.SetWindowPos(handle, 0, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0040)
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
        """Return the client area's screen-space bounds, excluding title bars and borders."""
        user32 = WindowsDesktopInput._user32()
        rect = _Rect()
        if not user32.GetClientRect(handle, ctypes.byref(rect)):
            raise RuntimeError("Could not read the target client area")
        top_left = _Point(rect.left, rect.top)
        bottom_right = _Point(rect.right, rect.bottom)
        if not user32.ClientToScreen(handle, ctypes.byref(top_left)) or not user32.ClientToScreen(
            handle, ctypes.byref(bottom_right)
        ):
            raise RuntimeError("Could not map the target client area to screen coordinates")
        return top_left.x, top_left.y, bottom_right.x, bottom_right.y

    @staticmethod
    def _capture_uia_target(handle: int, x: int, y: int) -> UIAutomationTarget | None:
        """Capture semantic control details when the target exposes UI Automation.

        Not every application exposes useful Windows UI Automation details. A
        missing or inaccessible UIA target is therefore non-fatal and retains
        the existing verified foreground-send path.
        """
        try:
            from pywinauto import Desktop

            control = Desktop(backend="uia").from_point(x, y)
            if int(control.top_level_parent().handle) != handle:
                return None
            info = control.element_info
            return UIAutomationTarget(
                str(info.automation_id or ""),
                str(info.control_type or ""),
                str(info.class_name or ""),
                str(info.name or ""),
            )
        except Exception:
            return None

    @staticmethod
    def _uia_target_is_available(handle: int, target: UIAutomationTarget | None) -> bool:
        """Return whether the captured semantic control still resolves in its window."""
        if target is None:
            return False
        try:
            from pywinauto import Desktop

            criteria = {"control_type": target.control_type} if target.control_type else {}
            controls = Desktop(backend="uia").window(handle=handle).descendants(**criteria)
            matches = [
                control
                for control in controls
                if (
                    not target.automation_id
                    or str(control.element_info.automation_id or "") == target.automation_id
                )
                and (
                    not target.class_name
                    or str(control.element_info.class_name or "") == target.class_name
                )
                and (not target.name or str(control.element_info.name or "") == target.name)
            ]
            return len(matches) == 1
        except Exception:
            return False

    def _activate_and_wait(self, user32: Any, handle: int) -> None:
        """Retry foreground activation before declaring the target unavailable."""
        for _ in range(self.ACTIVATION_ATTEMPTS):
            self._activate_window(user32, handle)
            deadline = time.monotonic() + self.ACTIVATION_TIMEOUT_SECONDS
            while time.monotonic() < deadline:
                if int(user32.GetForegroundWindow() or 0) == handle:
                    return
                time.sleep(0.05)
        raise RuntimeError(
            "Could not bring the target above PulseFlow. "
            "PulseFlow has paused safely; return to the target and resume the session."
        )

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
                    process_id = wintypes.DWORD()
                    self._user32().GetWindowThreadProcessId(handle, ctypes.byref(process_id))
                    # Never accept PulseFlow itself as a target.
                    if process_id.value == os.getpid():
                        return
                    target = CapturedTarget(
                        int(x),
                        int(y),
                        handle,
                        self._window_title(handle) or "(untitled window)",
                        self._window_bounds(handle),
                        int(process_id.value),
                        self._capture_uia_target(handle, int(x), int(y)),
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
        """Restore and activate a captured window, then map its saved point to current bounds."""
        if not text.strip():
            raise ValueError("Cannot send an empty message")

        user32 = self._user32()
        handle = target.window_handle
        if not user32.IsWindow(handle):
            raise RuntimeError("The captured target window is no longer available")

        if target.process_id:
            process_id = wintypes.DWORD()
            user32.GetWindowThreadProcessId(handle, ctypes.byref(process_id))
            if int(process_id.value) != target.process_id or target.process_id == os.getpid():
                raise RuntimeError("The captured target is no longer the same external application")

        import pyautogui
        import pyperclip

        # PyAutoGUI pauses for 100 ms after every automation call by default.
        # PulseFlow has a known, verified sequence, so use one explicit 50 ms
        # settle after the click instead of three implicit pauses per send.
        pyautogui.PAUSE = 0

        # Restore before reading geometry: minimized-window bounds are not useful
        # for mapping the previously captured input point.
        if user32.IsIconic(handle):
            user32.ShowWindow(handle, 9)  # SW_RESTORE
            restore_deadline = time.monotonic() + 2.0
            while user32.IsIconic(handle) and time.monotonic() < restore_deadline:
                time.sleep(0.05)
            if user32.IsIconic(handle):
                raise RuntimeError("Could not restore the minimised target window")

        # Check the control semantically where UI Automation is available.
        # It is advisory for now: generic Windows UIA has no safe universal
        # equivalent of a site's or application's "send" action. The
        # foreground fallback below is still required to submit reliably.
        self._uia_target_is_available(handle, target.ui_automation)

        # Explicitly raise the target above PulseFlow and wait for activation.
        self._activate_and_wait(user32, handle)

        active_handle = int(user32.GetForegroundWindow() or 0)
        if active_handle != handle:
            raise RuntimeError(
                "The captured application is no longer the active target. "
                "Capture the input box again."
            )

        # Preserve the captured point's relative position when a window moves
        # or resizes instead of clicking its stale screen coordinates.
        old_left, old_top, old_right, old_bottom = target.window_bounds
        new_left, new_top, new_right, new_bottom = self._window_bounds(handle)
        old_width = old_right - old_left
        old_height = old_bottom - old_top
        new_width = new_right - new_left
        new_height = new_bottom - new_top
        if min(old_width, old_height, new_width, new_height) <= 0:
            raise RuntimeError("The target window has invalid dimensions. Capture it again.")

        relative_x = (target.x - old_left) / old_width
        relative_y = (target.y - old_top) / old_height
        # Windows client rectangles are half-open: right and bottom identify
        # the first pixel outside the client area. Keep the saved point in
        # that same range and clamp rounded mapped coordinates to it.
        if not (0.0 <= relative_x < 1.0 and 0.0 <= relative_y < 1.0):
            raise RuntimeError("The captured input point is outside its target window")
        current_x = min(new_right - 1, max(new_left, round(new_left + relative_x * new_width)))
        current_y = min(new_bottom - 1, max(new_top, round(new_top + relative_y * new_height)))

        # PyAutoGUI is not reliable for points on secondary monitors on Windows.
        # Fail closed rather than risk pasting into a different focused control.
        screen_width = user32.GetSystemMetrics(0)  # SM_CXSCREEN
        screen_height = user32.GetSystemMetrics(1)  # SM_CYSCREEN
        if not (0 <= current_x < screen_width and 0 <= current_y < screen_height):
            raise RuntimeError(
                "The selected input is outside the primary monitor. "
                "For safety, PulseFlow currently supports targets on the primary monitor only."
            )

        pyautogui.click(current_x, current_y)
        pyautogui.sleep(self.INPUT_SETTLE_SECONDS)
        active_handle = int(user32.GetForegroundWindow() or 0)
        if active_handle != handle:
            raise RuntimeError(
                "The captured application is no longer the active target. "
                "Capture the input box again."
            )

        pyperclip.copy(text)
        pyautogui.hotkey("ctrl", "v")
        pyautogui.press("enter")
