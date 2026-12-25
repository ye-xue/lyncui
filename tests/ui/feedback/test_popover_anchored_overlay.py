"""Popover 锚定浮层回归（T2.4）：定位 / 翻转 / 外点关闭 / 尺寸更新。"""

from lyncui.core.events import EventType
from lyncui.ui import Container, Padding, Popover, Window


def _make(headless_runner, popover, *, width=400, height=300, x=0, y=0):
    holder = Padding(padding=(x, y, 0, 0), child=popover)
    window = Window(title="popover", width=width, height=height, children=[holder])
    runner = headless_runner(window)
    runner.pump_frame()
    return window, runner


def _settle(window):
    """立即收尾显隐动画：zoom-big-fast 退场 settled 后才从宿主 release。"""
    window.animation_manager.finish_all()


class TestPopoverAnchoredOverlay:
    def test_bottom_placement_centers_below_anchor(self, headless_runner):
        popover = Popover(title="标题", content="内容", child=Container(width=80, height=24), placement="bottom")
        window, runner = _make(headless_runner, popover, x=160, y=100)
        host_x, host_y = popover.get_absolute_position()

        popover._show_popover()
        runner.pump_frame()
        bubble = popover._overlay

        assert bubble is not None and bubble.visible is True
        assert (
            abs(bubble.offset_y - (host_y + popover.height + popover.BUBBLE_GAP)) < 1e-6
        )
        assert (
            abs((bubble.offset_x + bubble.width / 2) - (host_x + popover.width / 2)) < 1e-6
        )
        assert bubble.width > 0  # 默认内容驱动（不再固定 200）
        assert bubble.height > 0
        # 浮层矩形 = 气泡矩形（不再铺满窗口）
        assert bubble.width < window.width

    def test_custom_width_respected(self, headless_runner):
        popover = Popover(content="内容", width=120, child=Container(width=80, height=24))
        window, runner = _make(headless_runner, popover, x=100, y=100)
        popover._show_popover()
        runner.pump_frame()

        assert popover._overlay.width == 120

    def test_flip_when_no_space_below(self, headless_runner):
        popover = Popover(content="内容", child=Container(width=80, height=24))
        window, runner = _make(headless_runner, popover, width=400, height=120, x=100, y=90)
        host_y = popover.get_absolute_position()[1]

        popover._show_popover()
        runner.pump_frame()
        bubble = popover._overlay
        layer = window.overlay_host.layer_for(bubble)

        assert bubble.offset_y + bubble.height <= host_y
        assert layer.resolved_side.value == "top"

    def test_resize_repositions_bubble(self, headless_runner):
        popover = Popover(content="内容", child=Container(width=80, height=24))
        window, runner = _make(headless_runner, popover, x=280, y=100)
        popover._show_popover()
        runner.pump_frame()
        bubble = popover._overlay
        before_x = bubble.offset_x

        runner.resize(200, 300)
        runner.pump_frame()

        assert bubble.offset_x != before_x
        assert bubble.offset_x >= popover.VIEWPORT_MARGIN
        assert bubble.offset_x + bubble.width <= 200 - popover.VIEWPORT_MARGIN + 1e-6

    def test_outside_click_closes_popover(self, headless_runner):
        popover = Popover(content="内容", child=Container(width=80, height=24), trigger="click")
        window, runner = _make(headless_runner, popover, x=20, y=20)
        popover._show_popover()
        runner.pump_frame()
        bubble = popover._overlay
        assert bubble is not None and popover.popover_visible is True

        runner.dispatch_mouse(EventType.MOUSE_DOWN, 380, 280)
        runner.pump_frame()

        assert popover.popover_visible is False
        # 退场动画 settled 后才 release（期间保留收尾帧）
        _settle(window)
        runner.pump_frame()
        assert bubble.visible is False

    def test_click_inside_bubble_does_not_close(self, headless_runner):
        popover = Popover(content="内容", child=Container(width=80, height=24), trigger="click")
        window, runner = _make(headless_runner, popover, x=20, y=20)
        popover._show_popover()
        runner.pump_frame()
        bubble = popover._overlay

        runner.dispatch_mouse(
            EventType.MOUSE_DOWN,
            int(bubble.offset_x + bubble.width / 2),
            int(bubble.offset_y + bubble.height / 2),
        )
        runner.pump_frame()

        assert popover.popover_visible is True

    def test_click_trigger_toggles(self, headless_runner):
        popover = Popover(content="内容", child=Container(width=80, height=24), trigger="click")
        window, runner = _make(headless_runner, popover, x=20, y=20)
        host_x, host_y = popover.get_absolute_position()

        runner.click(int(host_x + 5), int(host_y + 5))
        runner.pump_frame()
        assert popover.popover_visible is True

        # 点击触发器时面板外点关闭先消费事件（与旧全屏浮层行为一致：一次关闭）
        runner.click(int(host_x + 5), int(host_y + 5))
        runner.pump_frame()
        assert popover.popover_visible is False

    def test_hover_trigger_shows_and_hides(self, headless_runner):
        popover = Popover(
            content="内容",
            trigger="hover",
            child=Container(width=80, height=24),
        )
        window, runner = _make(headless_runner, popover, x=20, y=20)
        host_x, host_y = popover.get_absolute_position()

        runner.move_mouse(int(host_x + 5), int(host_y + 5))
        runner.pump_frame()
        assert popover.popover_visible is True

        runner.move_mouse(395, 295)
        runner.pump_frame()
        assert popover.popover_visible is False

    def test_content_update_while_visible_grows_bubble(self, headless_runner):
        popover = Popover(content="短", child=Container(width=80, height=24))
        window, runner = _make(headless_runner, popover, x=100, y=20)
        popover._show_popover()
        runner.pump_frame()
        bubble = popover._overlay
        old_width = bubble.width

        popover.content = "更新后的内容明显更长，需要换行展示更多文字信息"
        runner.pump_frame()

        # max-content：内容变长时先横向增长（超过窗口宽度才换行）
        assert bubble.width > old_width
        assert bubble.offset_y == popover.get_absolute_position()[1] + popover.height + popover.BUBBLE_GAP

    def test_bubble_is_not_interactive(self, headless_runner):
        content = Container(width=400, height=300)
        popover = Popover(content="内容")
        window = Window(title="pop", width=400, height=300, children=[content, popover])
        runner = headless_runner(window)
        runner.pump_frame()

        popover._show_popover()
        runner.pump_frame()
        bubble = popover._overlay
        assert bubble is not None

        cx = int(bubble.offset_x + bubble.width / 2)
        cy = int(bubble.offset_y + bubble.height / 2)
        assert window.find_component_at(cx, cy) is content

    def test_position_change_while_visible_reanchors(self, headless_runner):
        popover = Popover(content="内容", child=Container(width=80, height=24), placement="bottom")
        window, runner = _make(headless_runner, popover, x=100, y=100)
        host_x, host_y = popover.get_absolute_position()

        popover._show_popover()
        runner.pump_frame()
        bubble = popover._overlay
        assert bubble.offset_y > host_y

        popover.placement = "top"
        runner.pump_frame()

        assert bubble.offset_y + bubble.height <= host_y
        layer = window.overlay_host.layer_for(bubble)
        assert layer.resolved_side.value == "top"
