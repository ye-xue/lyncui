"""Console 焦点接入回归（审计 F-CON-02）。

覆盖：
- 焦点注册从 ``__init__``（``get_root_window()`` 恒 None 的死代码）迁移到
  ``on_mount`` / ``on_unmount``：挂载后在 FocusManager 注册集合中，卸载后移除；
- 聚焦时绘制统一焦点环（外侧 2px 描边）；
- 鼠标按下请求焦点（选中文本路径），焦点环随焦点态出现。
"""

from lyncui.platform.headless import HeadlessRunner
from lyncui.theme import theme_manager
from lyncui.ui import Window
from lyncui.ui._focus_ring import FOCUS_RING_SPREAD
from lyncui.ui.feedback.console import Console
from tests.ui._focus_ring_helpers import ring_calls


def _mount(width=420, height=240):
    console = Console()
    window = Window(title="t", width=width, height=height, children=[console])
    runner = HeadlessRunner(window)
    runner.setup()
    runner.pump_frame()
    return console, window, runner


def _ring_calls(ctx):
    """本次绘制中的统一焦点环（统一 helper：alpha == FOCUS_RING_ALPHA 的描边）。"""
    return ring_calls(ctx.calls)


class TestConsoleFocusRegistration:
    def test_registers_on_mount_and_unregisters_on_teardown(self):
        console, window, runner = _mount()
        try:
            assert console in window.focus_manager._focusable_components
            assert console in window.focus_manager.focus_order()
            assert console.paint_bounds() == (
                -FOCUS_RING_SPREAD,
                -FOCUS_RING_SPREAD,
                console.width + FOCUS_RING_SPREAD * 2,
                console.height + FOCUS_RING_SPREAD * 2,
            )
        finally:
            runner.teardown()
        assert console not in window.focus_manager._focusable_components

    def test_mouse_press_requests_focus(self):
        console, window, runner = _mount()
        try:
            assert window.focus_manager.get_focused() is None
            runner.click(120, 80)
            assert window.focus_manager.get_focused() is console
        finally:
            runner.teardown()


class TestConsoleFocusRing:
    def test_paints_ring_only_when_focused(self):
        console, window, runner = _mount()
        try:
            ctx = runner.pump_frame()
            assert _ring_calls(ctx) == []

            window.focus_manager.request_focus(console)
            ctx = runner.pump_frame()
            rings = _ring_calls(ctx)
            assert len(rings) == 1
            rect = rings[0]["rect"]
            # 描边路径外扩 spread/2；外边界仍是 -spread
            assert rect.x == -FOCUS_RING_SPREAD / 2
            assert rect.y == -FOCUS_RING_SPREAD / 2
            assert rect.width == console.width + FOCUS_RING_SPREAD
            assert rect.height == console.height + FOCUS_RING_SPREAD

            theme = theme_manager.current_theme
            assert any(
                call.get("method") == "draw_rectangle"
                and call.get("border") == theme.primary
                and call.get("border_width") == 1.0
                and call.get("fill") is None
                for call in ctx.calls
            )

            window.focus_manager.clear_focus()
            ctx = runner.pump_frame()
            assert _ring_calls(ctx) == []
        finally:
            runner.teardown()
