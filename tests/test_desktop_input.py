from __future__ import annotations

import sys
from types import ModuleType, SimpleNamespace

import pytest

import pulseflow.adapters.desktop_input as desktop_input
from pulseflow.adapters.desktop_input import CapturedTarget, UIAutomationTarget, WindowsDesktopInput


class FakeUser32:
    def __init__(self, *, activation_succeeds: bool = True, is_minimized: bool = False) -> None:
        self.foreground = 10
        self.activation_succeeds = activation_succeeds
        self.is_minimized = is_minimized
        self.calls: list[tuple[object, ...]] = []

    def GetSystemMetrics(self, index: int) -> int:
        return {0: 1200, 1: 800}[index]

    def IsWindow(self, handle: int) -> bool:
        return handle == 42

    def IsIconic(self, _handle: int) -> bool:
        return self.is_minimized

    def ShowWindow(self, handle: int, command: int) -> int:
        self.calls.append(("show", handle, command))
        self.is_minimized = False
        return 1

    def SetForegroundWindow(self, handle: int) -> int:
        self.calls.append(("activate", handle))
        if self.activation_succeeds:
            self.foreground = handle
            return 1
        return 0

    def GetForegroundWindow(self) -> int:
        return self.foreground

    def GetWindowThreadProcessId(self, handle: int, _process_id) -> int:
        return {10: 2, 42: 3}.get(handle, 0)

    def AttachThreadInput(self, source: int, target: int, attach: bool) -> bool:
        self.calls.append(("attach", source, target, attach))
        return True

    def BringWindowToTop(self, handle: int) -> bool:
        self.calls.append(("bring-to-top", handle))
        return True

    def SetWindowPos(
        self, handle: int, _after: int, _x: int, _y: int, _width: int, _height: int, flags: int
    ) -> bool:
        self.calls.append(("set-window-pos", handle, flags))
        return True


def install_input_stubs(monkeypatch, user32: FakeUser32, calls: list) -> None:
    monkeypatch.setattr(
        desktop_input.ctypes,
        "windll",
        SimpleNamespace(
            user32=user32,
            kernel32=SimpleNamespace(GetCurrentThreadId=lambda: 1),
        ),
        raising=False,
    )
    monkeypatch.setattr(
        WindowsDesktopInput,
        "_window_title",
        staticmethod(lambda _handle: "Target browser"),
    )
    monkeypatch.setattr(
        WindowsDesktopInput,
        "_window_bounds",
        staticmethod(lambda _handle: (0, 0, 1200, 800)),
    )

    pyautogui = ModuleType("pyautogui")
    pyautogui.sleep = lambda seconds: calls.append(("sleep", seconds))
    pyautogui.click = lambda x, y: calls.append(("click", x, y))
    pyautogui.hotkey = lambda *keys: calls.append(("hotkey", *keys))
    pyautogui.press = lambda key: calls.append(("press", key))
    pyperclip = ModuleType("pyperclip")
    pyperclip.copy = lambda value: calls.append(("copy", value))
    monkeypatch.setitem(sys.modules, "pyautogui", pyautogui)
    monkeypatch.setitem(sys.modules, "pyperclip", pyperclip)


def target() -> CapturedTarget:
    return CapturedTarget(500, 700, 42, "Target browser", (0, 0, 1200, 800))


def test_send_activates_target_before_clicking_and_pasting(monkeypatch) -> None:
    calls: list[tuple[object, ...]] = []
    user32 = FakeUser32()
    install_input_stubs(monkeypatch, user32, calls)

    WindowsDesktopInput().send_text(target(), "Hello 👋")

    assert calls == [
        ("click", 500, 700),
        ("sleep", 0.05),
        ("copy", "Hello 👋"),
        ("hotkey", "ctrl", "v"),
        ("press", "enter"),
    ]
    assert sys.modules["pyautogui"].PAUSE == 0
    assert user32.calls == [
        ("attach", 1, 2, True),
        ("attach", 1, 3, True),
        ("set-window-pos", 42, 67),
        ("bring-to-top", 42),
        ("activate", 42),
        ("attach", 1, 3, False),
        ("attach", 1, 2, False),
    ]


def test_send_attaches_input_queues_when_switching_from_another_target(monkeypatch) -> None:
    calls: list[tuple[object, ...]] = []
    user32 = FakeUser32()
    user32.foreground = 99
    original = user32.GetWindowThreadProcessId

    def thread_for_window(handle: int, process_id) -> int:
        return {99: 8, 42: 9}.get(handle, original(handle, process_id))

    user32.GetWindowThreadProcessId = thread_for_window
    install_input_stubs(monkeypatch, user32, calls)

    WindowsDesktopInput().send_text(target(), "Second target")

    assert ("attach", 1, 8, True) in user32.calls
    assert ("attach", 1, 9, True) in user32.calls
    assert ("attach", 1, 9, False) in user32.calls
    assert ("attach", 1, 8, False) in user32.calls


def test_send_accepts_a_target_whose_window_title_has_changed(monkeypatch) -> None:
    calls: list[tuple[object, ...]] = []
    user32 = FakeUser32()
    install_input_stubs(monkeypatch, user32, calls)
    monkeypatch.setattr(
        WindowsDesktopInput,
        "_window_title",
        staticmethod(lambda _handle: "Target browser — updated title"),
    )

    WindowsDesktopInput().send_text(target(), "Hello")

    assert ("press", "enter") in calls


def test_send_checks_captured_uia_target_when_available(monkeypatch) -> None:
    calls: list[tuple[object, ...]] = []
    user32 = FakeUser32()
    install_input_stubs(monkeypatch, user32, calls)
    semantic_target = UIAutomationTarget("reply", "Edit", "Chrome_RenderWidgetHostHWND", "")
    available: list[tuple[int, UIAutomationTarget | None]] = []
    monkeypatch.setattr(
        WindowsDesktopInput,
        "_uia_target_is_available",
        staticmethod(lambda handle, value: available.append((handle, value)) or True),
    )

    WindowsDesktopInput().send_text(
        CapturedTarget(500, 700, 42, "Target browser", (0, 0, 1200, 800), 0, semantic_target),
        "Hello",
    )

    assert available == [(42, semantic_target)]


def test_send_aborts_without_clicking_if_target_cannot_be_activated(monkeypatch) -> None:
    calls: list[tuple[object, ...]] = []
    user32 = FakeUser32(activation_succeeds=False)
    install_input_stubs(monkeypatch, user32, calls)

    with pytest.raises(RuntimeError, match="Could not bring the target above PulseFlow"):
        WindowsDesktopInput().send_text(target(), "Hello")

    assert not any(call[0] in {"click", "copy", "hotkey", "press"} for call in calls)


def test_capture_stores_window_bounds_and_normalizes_empty_title(monkeypatch) -> None:
    captured: dict[str, object] = {}

    class FakeListener:
        def __init__(self, *, on_click) -> None:
            captured["callback"] = on_click

        def start(self) -> None:
            pass

        def stop(self) -> None:
            pass

    class ImmediateTimer:
        def __init__(self, _delay, callback) -> None:
            self.callback = callback

        def start(self) -> None:
            self.callback()

    fake_mouse = SimpleNamespace(
        Button=SimpleNamespace(left="left"),
        Listener=FakeListener,
    )
    monkeypatch.setitem(sys.modules, "pynput", SimpleNamespace(mouse=fake_mouse))
    monkeypatch.setattr(desktop_input.os, "name", "nt")
    monkeypatch.setattr(desktop_input, "Timer", ImmediateTimer)
    monkeypatch.setattr(
        desktop_input.ctypes,
        "windll",
        SimpleNamespace(
            user32=SimpleNamespace(
                GetForegroundWindow=lambda: 42,
                GetWindowThreadProcessId=lambda _handle, _pid: 1,
            ),
        ),
        raising=False,
    )
    monkeypatch.setattr(WindowsDesktopInput, "_window_title", staticmethod(lambda _h: ""))
    monkeypatch.setattr(
        WindowsDesktopInput,
        "_window_bounds",
        staticmethod(lambda _h: (1, 2, 900, 700)),
    )
    monkeypatch.setattr(
        WindowsDesktopInput,
        "_capture_uia_target",
        staticmethod(lambda _handle, _x, _y: None),
    )

    adapter = WindowsDesktopInput()
    adapter.begin_capture()
    callback = captured["callback"]
    assert callback(500, 650, "left", True) is False

    result = adapter.poll_captured_target()

    assert result == CapturedTarget(
        500,
        650,
        42,
        "(untitled window)",
        (1, 2, 900, 700),
    )


def test_capture_records_available_uia_target(monkeypatch) -> None:
    captured: dict[str, object] = {}

    class FakeListener:
        def __init__(self, *, on_click) -> None:
            captured["callback"] = on_click

        def start(self) -> None:
            pass

        def stop(self) -> None:
            pass

    class ImmediateTimer:
        def __init__(self, _delay, callback) -> None:
            self.callback = callback

        def start(self) -> None:
            self.callback()

    fake_mouse = SimpleNamespace(Button=SimpleNamespace(left="left"), Listener=FakeListener)
    semantic_target = UIAutomationTarget("reply", "Edit", "Editor", "Comment")
    monkeypatch.setitem(sys.modules, "pynput", SimpleNamespace(mouse=fake_mouse))
    monkeypatch.setattr(desktop_input.os, "name", "nt")
    monkeypatch.setattr(desktop_input, "Timer", ImmediateTimer)
    monkeypatch.setattr(
        desktop_input.ctypes,
        "windll",
        SimpleNamespace(
            user32=SimpleNamespace(
                GetForegroundWindow=lambda: 42,
                GetWindowThreadProcessId=lambda _handle, _pid: 1,
            ),
        ),
        raising=False,
    )
    monkeypatch.setattr(WindowsDesktopInput, "_window_title", staticmethod(lambda _h: "Target"))
    monkeypatch.setattr(
        WindowsDesktopInput,
        "_window_bounds",
        staticmethod(lambda _h: (1, 2, 900, 700)),
    )
    monkeypatch.setattr(
        WindowsDesktopInput,
        "_capture_uia_target",
        staticmethod(lambda _handle, _x, _y: semantic_target),
    )

    adapter = WindowsDesktopInput()
    adapter.begin_capture()
    captured["callback"](500, 650, "left", True)

    assert adapter.poll_captured_target().ui_automation == semantic_target


def test_send_rejects_secondary_monitor_target_before_click(monkeypatch) -> None:
    calls: list[tuple[object, ...]] = []
    user32 = FakeUser32()
    install_input_stubs(monkeypatch, user32, calls)
    secondary_target = CapturedTarget(1500, 400, 42, "Target browser", (1200, 0, 2000, 800))
    monkeypatch.setattr(
        WindowsDesktopInput,
        "_window_bounds",
        staticmethod(lambda _handle: (1200, 0, 2000, 800)),
    )

    with pytest.raises(RuntimeError, match="outside the primary monitor"):
        WindowsDesktopInput().send_text(secondary_target, "Hello")

    assert not any(call[0] in {"click", "copy", "hotkey", "press"} for call in calls)


def test_send_recalculates_input_point_when_window_moves_and_resizes(monkeypatch) -> None:
    calls: list[tuple[object, ...]] = []
    user32 = FakeUser32()
    install_input_stubs(monkeypatch, user32, calls)
    monkeypatch.setattr(
        WindowsDesktopInput,
        "_window_bounds",
        staticmethod(lambda _handle: (100, 50, 1000, 650)),
    )

    WindowsDesktopInput().send_text(target(), "Hello")

    assert ("click", 475, 575) in calls


def test_send_keeps_remapped_point_inside_resized_client_area(monkeypatch) -> None:
    calls: list[tuple[object, ...]] = []
    user32 = FakeUser32()
    install_input_stubs(monkeypatch, user32, calls)
    narrow_target = CapturedTarget(2, 2, 42, "Target browser", (0, 0, 3, 3))
    monkeypatch.setattr(
        WindowsDesktopInput,
        "_window_bounds",
        staticmethod(lambda _handle: (500, 200, 501, 201)),
    )

    WindowsDesktopInput().send_text(narrow_target, "Hello")

    assert ("click", 500, 200) in calls


def test_minimized_target_is_restored_before_activation(monkeypatch) -> None:
    calls: list[tuple[object, ...]] = []
    user32 = FakeUser32(is_minimized=True)
    install_input_stubs(monkeypatch, user32, calls)

    WindowsDesktopInput().send_text(target(), "Hello")

    assert user32.calls[0] == ("show", 42, 9)
    assert ("bring-to-top", 42) in user32.calls
    assert ("activate", 42) in user32.calls


def test_window_bounds_uses_client_area_in_screen_coordinates(monkeypatch) -> None:
    class ClientAreaUser32:
        def GetClientRect(self, _handle: int, rect_pointer) -> bool:
            rect = desktop_input.ctypes.cast(
                rect_pointer, desktop_input.ctypes.POINTER(desktop_input._Rect)
            ).contents
            rect.left, rect.top, rect.right, rect.bottom = 0, 0, 900, 600
            return True

        def ClientToScreen(self, _handle: int, point_pointer) -> bool:
            point = desktop_input.ctypes.cast(
                point_pointer, desktop_input.ctypes.POINTER(desktop_input._Point)
            ).contents
            point.x += 120
            point.y += 80
            return True

    monkeypatch.setattr(
        WindowsDesktopInput,
        "_user32",
        staticmethod(lambda: ClientAreaUser32()),
    )

    assert WindowsDesktopInput._window_bounds(42) == (120, 80, 1020, 680)
