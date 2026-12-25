"""多窗口运行时上下文测试

- ``get_active_window`` / ``set_active_window``：MRU 活动窗口（应用级命令用）
- ``get_current_app`` / ``set_current_app``：当前 App
- 组件归属由树解析，未挂载组件不再回退到 active window
"""

from lyncui import App, Text, Window
from lyncui.core import (
    get_active_window,
    get_current_app,
    set_active_window,
    set_current_app,
)


def test_default_runtime_context_is_none():
    assert get_active_window() is None
    assert get_current_app() is None


def test_window_without_app_sets_active_window_for_background_compat():
    win = Window(title="T", width=100, height=100)
    assert get_active_window() is win
    win.close()
    assert get_active_window() is None


def test_unmounted_component_does_not_use_active_window():
    Window(title="active", width=100, height=100)
    inner = Text(text="hi")

    assert inner.get_root_window() is None


def test_mounted_component_resolves_window_from_tree():
    win = Window(title="T", width=100, height=100)
    child = Text(text="hi")
    win.add_child(child)

    assert child.get_root_window() is win


def test_app_context_round_trip():
    app = App()
    try:
        assert get_current_app() is app
    finally:
        app.shutdown()
    assert get_current_app() is None


def test_active_window_can_be_cleared_explicitly():
    win = Window(title="T", width=100, height=100)
    set_active_window(win)
    assert get_active_window() is win
    set_active_window(None)
    assert get_active_window() is None
    set_current_app(None)
