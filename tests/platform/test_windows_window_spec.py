"""WindowsWindow 创建期 WindowSpec 样式应用与首帧后显示测试（不创建真实 HWND）。"""

import sys
from types import SimpleNamespace

import pytest

from tiny_gui.platform.window import WindowSpec

pytestmark = pytest.mark.skipif(
    sys.platform != "win32",
    reason="Windows-specific platform tests",
)


def test_initial_window_styles_matrix():
    from tiny_gui.platform.windows import window as win_mod

    for title_bar in (True, False):
        for frame in (True, False):
            style, ex_style = win_mod._initial_window_styles(title_bar, frame)
            assert bool(style & win_mod.WS_CAPTION)
            assert bool(style & win_mod.WS_THICKFRAME) is frame
            assert bool(ex_style & win_mod.WS_EX_APPWINDOW) is (not title_bar)


def test_windows_window_creation_applies_spec_at_create_window(monkeypatch):
    from tiny_gui.platform.windows import window as win_mod
    from tiny_gui.platform.windows.threading_support import current_thread_id

    create_call = {}
    chrome_calls = []

    class _FakeManager:
        _class_names = {"PythonGUIWindow"}
        _dpi_scale = 1.0

        def __init__(self):
            self.registered = None
            self.proc = object()

        def register_window_class(self, name, icon_path=None):
            self._class_names.add(name)

        def _create_window_proc(self):
            return self.proc

        def _register_window(self, hwnd, window):
            self.registered = (hwnd, window)

    manager = _FakeManager()

    def fake_create_window_ex(*args):
        create_call["args"] = args
        return 4242

    monkeypatch.setattr(win_mod, "_get_window_manager", lambda: manager)
    monkeypatch.setattr(win_mod, "ensure_app_user_model_id", lambda: None)
    monkeypatch.setattr(
        win_mod,
        "user32",
        SimpleNamespace(
            GetDC=lambda hwnd: 1,
            ReleaseDC=lambda hwnd, hdc: 1,
            CreateWindowExW=fake_create_window_ex,
        ),
    )
    monkeypatch.setattr(
        win_mod,
        "gdi32",
        SimpleNamespace(GetDeviceCaps=lambda hdc, index: 144),
    )
    monkeypatch.setattr(
        win_mod,
        "kernel32",
        SimpleNamespace(GetModuleHandleW=lambda name: 77),
    )
    monkeypatch.setattr(
        win_mod.WindowsWindow,
        "_apply_chrome_styles",
        lambda self: chrome_calls.append((self._frameless, self._frame_visible)),
    )
    monkeypatch.setattr(win_mod.WindowsWindow, "_install_drop_reject_target", lambda self: None)

    spec = WindowSpec(
        title="Spec",
        width=300,
        height=200,
        x=40,
        y=50,
        title_bar=False,
        frame=False,
        corner_radius=12,
    )
    window = win_mod.WindowsWindow(spec=spec)

    (
        ex_style,
        class_name,
        title,
        style,
        x,
        y,
        physical_width,
        physical_height,
        parent,
        menu,
        instance,
        param,
    ) = create_call["args"]
    assert class_name == "PythonGUIWindow"
    assert title == "Spec"
    assert ex_style & win_mod.WS_EX_APPWINDOW
    assert style & win_mod.WS_CAPTION
    assert not (style & win_mod.WS_THICKFRAME)
    assert (x, y) == (60, 75)  # 40/50 逻辑像素 × 1.5 DPI
    assert (physical_width, physical_height) == (450, 300)
    assert parent is None and menu is None and param is None
    assert instance == 77
    assert window._hwnd == 4242
    assert window._ui_thread_id == current_thread_id()
    assert window._title_bar_visible is False
    assert window._frameless is True
    assert window._frame_visible is False
    assert window._corner_radius == 12.0
    assert window._appwindow_added is True
    assert manager.registered == (4242, window)
    # 非标准装饰在注册后触发一次框架重算 / 圆角应用
    assert chrome_calls == [(True, False)]


def test_windows_window_creation_uses_client_area_and_scale_factor(monkeypatch):
    """WindowSpec 宽高是逻辑客户区：创建期扩展非客户区并叠加自定义缩放。"""
    from tiny_gui.platform.windows import window as win_mod

    create_call = {}

    class _FakeManager:
        _class_names = {"PythonGUIWindow"}
        _dpi_scale = 1.0

        def __init__(self):
            self.proc = object()

        def register_window_class(self, name, icon_path=None):
            self._class_names.add(name)

        def _create_window_proc(self):
            return self.proc

        def _register_window(self, hwnd, window):
            pass

    manager = _FakeManager()

    def fake_create_window_ex(*args):
        create_call["args"] = args
        return 5252

    def fake_adjust_for_dpi(rect_ref, style, has_menu, ex_style, dpi):
        rect = rect_ref._obj
        rect.left = 0
        rect.top = 0
        rect.right += 10
        rect.bottom += 40
        return 1

    monkeypatch.setattr(win_mod, "_get_window_manager", lambda: manager)
    monkeypatch.setattr(win_mod, "ensure_app_user_model_id", lambda: None)
    monkeypatch.setattr(
        win_mod,
        "user32",
        SimpleNamespace(
            GetDC=lambda hwnd: 1,
            ReleaseDC=lambda hwnd, hdc: 1,
            CreateWindowExW=fake_create_window_ex,
            AdjustWindowRectExForDpi=fake_adjust_for_dpi,
        ),
    )
    monkeypatch.setattr(
        win_mod,
        "gdi32",
        SimpleNamespace(GetDeviceCaps=lambda hdc, index: 144),
    )
    monkeypatch.setattr(
        win_mod,
        "kernel32",
        SimpleNamespace(GetModuleHandleW=lambda name: 77),
    )
    monkeypatch.setattr(win_mod.WindowsWindow, "_install_drop_reject_target", lambda self: None)

    spec = WindowSpec(
        title="Scaled",
        width=300,
        height=200,
        x=40,
        y=60,
        scale_factor=1.5,
    )
    window = win_mod.WindowsWindow(spec=spec)

    args = create_call["args"]
    create_x, create_y, physical_width, physical_height = args[4], args[5], args[6], args[7]
    # 系统 DPI 1.5 × 自定义 1.5 = 2.25：客户区 675×450，外框各加 10 / 40
    assert (create_x, create_y) == (90, 135)
    assert (physical_width, physical_height) == (685, 490)
    assert window._scale_factor == 1.5


def test_show_after_first_paint_paints_before_show(monkeypatch):
    from tiny_gui.platform.windows import window as win_mod
    from tiny_gui.platform.windows.threading_support import current_thread_id

    events = []

    class _Root:
        def on_paint_requested(self, hwnd):
            events.append(("paint", hwnd))

    window = object.__new__(win_mod.WindowsWindow)
    window._hwnd = 321
    window._ui_thread_id = current_thread_id()
    window._root_component = _Root()
    window._destroyed = False
    monkeypatch.setattr(
        win_mod,
        "user32",
        SimpleNamespace(
            ShowWindow=lambda hwnd, cmd: events.append(("show", hwnd, cmd)) or True
        ),
    )

    window.show_after_first_paint()

    assert events == [("paint", 321), ("show", 321, win_mod.SW_SHOW)]


def test_show_after_first_paint_without_root_just_shows(monkeypatch):
    from tiny_gui.platform.windows import window as win_mod
    from tiny_gui.platform.windows.threading_support import current_thread_id

    events = []
    window = object.__new__(win_mod.WindowsWindow)
    window._hwnd = 322
    window._ui_thread_id = current_thread_id()
    window._root_component = None
    window._destroyed = False
    monkeypatch.setattr(
        win_mod,
        "user32",
        SimpleNamespace(
            ShowWindow=lambda hwnd, cmd: events.append(("show", hwnd, cmd)) or True
        ),
    )

    window.show_after_first_paint()

    assert events == [("show", 322, win_mod.SW_SHOW)]
