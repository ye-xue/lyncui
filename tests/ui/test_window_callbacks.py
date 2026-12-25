"""测试 Window 新增的平台层事件回调接线（Phase 3）

覆盖：
- __init__ 接受 9 个新回调参数（默认 None）
- 回调属性可读取、可后赋值
- handle_event 在收到对应事件时调用回调（参数签名正确）
- DPI_CHANGED 触发自动重布局（标记 _needs_layout/_force_remeasure）
- WINDOW_DESTROY 经 _on_destroy 内部清理后触发 on_window_destroy（仅一次）
"""

from typing import List

from lyncui.core.events import (
    DpiChangedEvent,
    DpiChangedInputEvent,
    DropFilesEvent,
    DropFilesInputEvent,
    Event,
    EventType,
    MonitorChangedEvent,
    MonitorChangedInputEvent,
    WindowEvent,
    WindowInputEvent,
)
from lyncui.ui import Window

# ==================== 测试用具体事件类 ====================


class _SimpleEvent(Event):
    """无 payload 的具体事件（用于测试 APP_FOREGROUND 等无数据事件）

    Event 为 ABC（抽象方法 get_data）；直接 Event(EventType.X) 会抛 TypeError，
    因此需要具体子类。
    """

    def __init__(self, event_type: EventType, source=None):
        super().__init__(event_type, source)

    def get_data(self):
        return None


def _make_simple_event(event_type: EventType) -> _SimpleEvent:
    return _SimpleEvent(event_type)


# ==================== 构造参数与默认值 ====================


NEW_CALLBACK_ATTRS = [
    "on_drop_files",
    "on_dpi_changed",
    "on_monitor_changed",
    "on_app_foreground",
    "on_app_background",
    "on_window_focus",
    "on_window_blur",
    "on_window_move",
    "on_window_destroy",
]


def test_window_accepts_all_new_callback_params():
    """所有 9 个新回调都应作为构造参数被接受"""
    win = Window(
        title="Test",
        width=400,
        height=300,
        on_drop_files=lambda *a: None,
        on_dpi_changed=lambda *a: None,
        on_monitor_changed=lambda *a: None,
        on_app_foreground=lambda: None,
        on_app_background=lambda: None,
        on_window_focus=lambda: None,
        on_window_blur=lambda: None,
        on_window_move=lambda *a: None,
        on_window_destroy=lambda: None,
    )
    assert win is not None


def test_window_new_callbacks_default_none():
    """未传入时所有新回调应为 None"""
    win = Window(title="Test", width=400, height=300)
    for attr in NEW_CALLBACK_ATTRS:
        assert getattr(win, attr) is None, f"{attr} should default to None"


def test_window_callbacks_assignable_after_construction():
    """回调可在构造后赋值"""
    win = Window(title="Test", width=400, height=300)
    received = []
    win.on_app_foreground = lambda: received.append("fg")
    assert win.on_app_foreground is not None
    win.on_app_foreground()
    assert received == ["fg"]


def test_window_constructor_on_resize_still_works():
    """原有 on_resize 参数不应被破坏"""
    win = Window(on_resize=lambda *a: None)
    assert win.on_resize is not None


# ==================== handle_event 分发 ====================


def _make_window_no_hwnd(monkeypatch):
    """构造一个无 hwnd 的 Window，并阻止 request_repaint 调用 Win32 API"""
    win = Window(title="Test", width=400, height=300)
    # request_repaint 在无 hwnd 时通常仅设标志；保险起见替换为 no-op
    monkeypatch.setattr(win, "request_repaint", lambda: None, raising=False)
    return win


def test_handle_event_drop_files_invokes_callback(monkeypatch):
    received: List[tuple] = []

    win = _make_window_no_hwnd(monkeypatch)
    win.on_drop_files = lambda files, x, y: received.append((files, x, y))

    data = DropFilesEvent(files=[r"C:\a.txt", r"D:\b.png"], x=42, y=88)
    ev = DropFilesInputEvent(EventType.DROP_FILES, data)
    win.handle_event(ev)

    assert received == [([r"C:\a.txt", r"D:\b.png"], 42, 88)]
    assert ev.is_stopped is True


def test_handle_event_drop_files_no_callback_does_not_raise(monkeypatch):
    win = _make_window_no_hwnd(monkeypatch)
    ev = DropFilesInputEvent(EventType.DROP_FILES, DropFilesEvent(["a"], 1, 2))
    # 不应抛异常
    win.handle_event(ev)
    assert ev.is_stopped is True


def test_handle_event_dpi_changed_invokes_callback_and_marks_relayout(monkeypatch):
    received: List[tuple] = []

    win = _make_window_no_hwnd(monkeypatch)
    win.on_dpi_changed = lambda old, new, scale: received.append((old, new, scale))

    # 清掉重布局标志
    win._needs_layout = False
    win._force_remeasure = False

    data = DpiChangedEvent(old_dpi=96, new_dpi=192, scale=2.0)
    ev = DpiChangedInputEvent(EventType.DPI_CHANGED, data)
    win.handle_event(ev)

    assert received == [(96, 192, 2.0)]
    # 自动重布局标记应被设置
    assert win._needs_layout is True
    assert win._force_remeasure is True
    assert ev.is_stopped is True


def test_handle_event_monitor_changed_invokes_callback(monkeypatch):
    received: List[tuple] = []

    win = _make_window_no_hwnd(monkeypatch)
    win.on_monitor_changed = lambda handle, reason: received.append((handle, reason))

    handle = 0x1234
    data = MonitorChangedEvent(monitor_handle=handle, reason="window_moved")
    ev = MonitorChangedInputEvent(EventType.MONITOR_CHANGED, data)
    win.handle_event(ev)

    assert received == [(handle, "window_moved")]
    assert ev.is_stopped is True


def test_handle_event_app_foreground_invokes_callback(monkeypatch):
    called: List[str] = []
    win = _make_window_no_hwnd(monkeypatch)
    win.on_app_foreground = lambda: called.append("fg")

    ev = _make_simple_event(EventType.APP_FOREGROUND)
    win.handle_event(ev)
    assert called == ["fg"]
    assert ev.is_stopped is True


def test_handle_event_app_background_invokes_callback(monkeypatch):
    called: List[str] = []
    win = _make_window_no_hwnd(monkeypatch)
    win.on_app_background = lambda: called.append("bg")

    ev = _make_simple_event(EventType.APP_BACKGROUND)
    win.handle_event(ev)
    assert called == ["bg"]


def test_handle_event_window_focus_invokes_callback(monkeypatch):
    called: List[None] = []
    win = _make_window_no_hwnd(monkeypatch)
    win.on_window_focus = lambda: called.append(None)

    ev = _make_simple_event(EventType.WINDOW_FOCUS)
    win.handle_event(ev)
    assert len(called) == 1


def test_handle_event_window_blur_invokes_callback(monkeypatch):
    called: List[None] = []
    win = _make_window_no_hwnd(monkeypatch)
    win.on_window_blur = lambda: called.append(None)

    ev = _make_simple_event(EventType.WINDOW_BLUR)
    win.handle_event(ev)
    assert len(called) == 1


def test_handle_event_window_move_invokes_callback(monkeypatch):
    received: List[tuple] = []
    win = _make_window_no_hwnd(monkeypatch)
    win.on_window_move = lambda x, y: received.append((x, y))

    data = WindowEvent(x=100, y=200)
    ev = WindowInputEvent(EventType.WINDOW_MOVE, data)
    win.handle_event(ev)
    assert received == [(100, 200)]
    assert ev.is_stopped is True


def test_handle_event_window_destroy_runs_cleanup_before_callback(monkeypatch):
    """WINDOW_DESTROY 先做内部清理，再触发 on_window_destroy（仅一次）"""
    order: List[str] = []

    win = _make_window_no_hwnd(monkeypatch)
    win._dispose_window_resources = lambda: order.append("internal")
    win.on_window_destroy = lambda: order.append("user")

    ev = WindowInputEvent(EventType.WINDOW_DESTROY, WindowEvent())
    win.handle_event(ev)

    assert order == ["internal", "user"]

    # 平台销毁与 close() 双路径共用一次性守卫
    win._fire_window_destroy_callback()
    assert order == ["internal", "user"]


# ==================== 回调签名契约 ====================


def test_drop_files_callback_signature(monkeypatch):
    """on_drop_files 回调签名：(files: List[str], x: int, y: int)"""
    captured = {}

    win = _make_window_no_hwnd(monkeypatch)
    win.on_drop_files = lambda files, x, y: captured.update(files=files, x=x, y=y)

    ev = DropFilesInputEvent(EventType.DROP_FILES, DropFilesEvent(["a"], 1, 2))
    win.handle_event(ev)

    assert captured == {"files": ["a"], "x": 1, "y": 2}


def test_dpi_changed_callback_signature(monkeypatch):
    """on_dpi_changed 回调签名：(old_dpi: int, new_dpi: int, scale: float)"""
    captured = {}

    win = _make_window_no_hwnd(monkeypatch)
    win.on_dpi_changed = lambda old_dpi, new_dpi, scale: captured.update(
        old=old_dpi, new=new_dpi, scale=scale
    )

    ev = DpiChangedInputEvent(EventType.DPI_CHANGED, DpiChangedEvent(96, 192, 2.0))
    win.handle_event(ev)

    assert captured == {"old": 96, "new": 192, "scale": 2.0}


def test_monitor_changed_callback_signature(monkeypatch):
    """on_monitor_changed 回调签名：(monitor_handle, reason: str)"""
    captured = {}

    win = _make_window_no_hwnd(monkeypatch)
    win.on_monitor_changed = lambda monitor_handle, reason: captured.update(
        handle=monitor_handle, reason=reason
    )

    ev = MonitorChangedInputEvent(EventType.MONITOR_CHANGED, MonitorChangedEvent(0xAB, "display_change"))
    win.handle_event(ev)

    assert captured == {"handle": 0xAB, "reason": "display_change"}


def test_window_move_callback_signature(monkeypatch):
    """on_window_move 回调签名：(x: int, y: int)"""
    captured = {}

    win = _make_window_no_hwnd(monkeypatch)
    win.on_window_move = lambda x, y: captured.update(x=x, y=y)

    ev = WindowInputEvent(EventType.WINDOW_MOVE, WindowEvent(x=5, y=10))
    win.handle_event(ev)

    assert captured == {"x": 5, "y": 10}


# ==================== 阻断与不破坏现有事件流 ====================


def test_window_close_still_works_without_callbacks(monkeypatch):
    """新增回调分支不应阻断现有 WINDOW_CLOSE 流程"""
    win = _make_window_no_hwnd(monkeypatch)
    # close() 会调用 wm.close 等；用 monkeypatch 替换 close 避免实际 Win32 调用
    closed = []
    monkeypatch.setattr(win, "close", lambda: closed.append(True), raising=False)

    ev = _make_simple_event(EventType.WINDOW_CLOSE)
    win.handle_event(ev)
    assert closed == [True]


def test_no_callback_does_not_raise_for_any_new_event(monkeypatch):
    """对未注册回调的新事件类型，handle_event 应静默处理（不抛异常）"""
    win = _make_window_no_hwnd(monkeypatch)
    # _on_destroy 内部访问 self.wm 等（无 hwnd 时不可用）；本测试聚焦事件分发
    monkeypatch.setattr(win, "_on_destroy", lambda: None, raising=False)

    events = [
        DropFilesInputEvent(EventType.DROP_FILES, DropFilesEvent(["a"], 1, 2)),
        DpiChangedInputEvent(EventType.DPI_CHANGED, DpiChangedEvent(96, 192, 2.0)),
        MonitorChangedInputEvent(EventType.MONITOR_CHANGED, MonitorChangedEvent(0x1, "window_moved")),
        _make_simple_event(EventType.APP_FOREGROUND),
        _make_simple_event(EventType.APP_BACKGROUND),
        _make_simple_event(EventType.WINDOW_FOCUS),
        _make_simple_event(EventType.WINDOW_BLUR),
        WindowInputEvent(EventType.WINDOW_MOVE, WindowEvent(x=1, y=2)),
        WindowInputEvent(EventType.WINDOW_DESTROY, WindowEvent()),
    ]
    for ev in events:
        # 不应抛异常
        win.handle_event(ev)
        assert ev.is_stopped is True
