"""Tooltip / Popover 组件化（O4.2）

- 气泡按 ``layer="tooltip"`` / ``"popover"`` 采用到宿主命名层，不再手工入栈；
- ``open`` 声明式属性（True/False）驱动 adopt/release；
- 锚点跟随 / 翻转夹取 / 外点关闭 / 箭头方向行为不回退。
"""

from lyncui.core.events import EventType
from lyncui.ui import Popover, Text, Tooltip, Window


def _make_window(headless_runner):
    win = Window(title="tip-pop", width=400, height=300, child=Text("trigger"))
    runner = headless_runner(win)
    runner.pump_frame()
    return win, runner


def _settle(win):
    """立即收尾显隐动画：zoom-big-fast 退场 settled 后才从宿主 release。"""
    win.animation_manager.finish_all()


class TestTooltipComponent:
    def test_open_uses_tooltip_layer(self, headless_runner):
        win, runner = _make_window(headless_runner)
        tooltip = Tooltip(title="提示")
        win.add_child(tooltip)
        runner.pump_frame()

        tooltip.open = True
        runner.pump_frame()

        bubble = tooltip._overlay
        assert bubble is not None
        layer = win.overlay_host.layer_for(bubble)
        assert layer is not None and layer.name == "tooltip"
        assert bubble.logical_parent is tooltip
        assert win.overlay_host.contains(bubble) is True

    def test_close_releases_entry_but_keeps_bubble(self, headless_runner):
        win, runner = _make_window(headless_runner)
        tooltip = Tooltip(title="提示")
        win.add_child(tooltip)
        tooltip.show(100, 100)
        runner.pump_frame()
        bubble = tooltip._overlay
        layer = win.overlay_host.layer_for(bubble)

        tooltip.open = False
        runner.pump_frame()
        # 退场动画 settled 后才 release
        _settle(win)
        runner.pump_frame()

        assert tooltip.open is False
        assert win.overlay_host.contains(bubble) is False
        assert win.overlay_host.layer_for(bubble) is layer  # 复用保留层
        assert bubble.visible is False

    def test_reopen_reuses_bubble(self, headless_runner):
        win, runner = _make_window(headless_runner)
        tooltip = Tooltip(title="提示")
        win.add_child(tooltip)
        tooltip.show(80, 80)
        runner.pump_frame()
        bubble = tooltip._overlay

        tooltip.hide()
        tooltip.show(160, 120)
        runner.pump_frame()

        assert tooltip._overlay is bubble
        assert bubble.visible is True
        assert win.overlay_host.layer_for(bubble).name == "tooltip"

    def test_unmount_disposes_bubble(self, headless_runner):
        win, runner = _make_window(headless_runner)
        tooltip = Tooltip(title="提示")
        win.add_child(tooltip)
        tooltip.show(100, 100)
        runner.pump_frame()
        bubble = tooltip._overlay

        win.remove_child(tooltip)
        runner.pump_frame()

        assert win.overlay_host.layer_for(bubble) is None


class TestPopoverComponent:
    def test_open_uses_popover_layer(self, headless_runner):
        win, runner = _make_window(headless_runner)
        popover = Popover(title="标题", content="内容", child=Text("trigger"))
        win.add_child(popover)
        runner.pump_frame()

        popover.open = True
        runner.pump_frame()

        bubble = popover._overlay
        assert bubble is not None
        layer = win.overlay_host.layer_for(bubble)
        assert layer is not None and layer.name == "popover"
        assert win.overlay_host._get_entry(bubble).dismiss_on_outside_click is True

    def test_outside_click_still_dismisses(self, headless_runner):
        win, runner = _make_window(headless_runner)
        popover = Popover(title="标题", content="内容", child=Text("trigger"))
        win.add_child(popover)
        popover.open = True
        runner.pump_frame()
        bubble = popover._overlay

        runner.dispatch_mouse(EventType.MOUSE_DOWN, 350, 250)
        runner.pump_frame()

        assert popover.open is False
        # 退场动画 settled 后才 release
        _settle(win)
        runner.pump_frame()
        assert bubble.visible is False
        assert win.overlay_host.contains(bubble) is False

    def test_trigger_click_toggles_popover(self, headless_runner):
        """锚点属于“内部”：点击触发器由组件自身切换，而不是被浮层消费。"""
        win, runner = _make_window(headless_runner)
        popover = Popover(title="标题", content="内容", child=Text("trigger"), trigger="click")
        win.add_child(popover)
        popover.open = True
        runner.pump_frame()

        runner.dispatch_mouse(EventType.MOUSE_CLICK, 5, 5)  # 触发器内
        runner.pump_frame()
        assert popover.open is False

        runner.dispatch_mouse(EventType.MOUSE_CLICK, 5, 5)
        runner.pump_frame()
        assert popover.open is True

    def test_unmount_disposes_bubble(self, headless_runner):
        win, runner = _make_window(headless_runner)
        popover = Popover(title="标题", content="内容", child=Text("trigger"))
        win.add_child(popover)
        popover.open = True
        runner.pump_frame()
        bubble = popover._overlay

        win.remove_child(popover)
        runner.pump_frame()

        assert win.overlay_host.layer_for(bubble) is None
