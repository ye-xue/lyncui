from unittest.mock import MagicMock

import pytest

from lyncui.ui import BoxConstraints, Carousel, Text


class _MockRoot:
    _is_window = True

    def __init__(self):
        self.animation_manager = MagicMock()
        self.timer_manager = MagicMock()
        self.focus_manager = MagicMock()
        self.wm = MagicMock()
        self.hwnd = 12345

    def request_repaint_from(self, component):
        pass

    def request_layout_from(self, component):
        pass

    def __bool__(self):
        return True


class TestCarousel:
    def test_default(self):
        c = Carousel()
        assert c.autoplay is False
        assert c.interval == 3.0
        assert c.arrows is False
        assert c.dots is True
        assert c.current_index == 0

    def test_with_items(self):
        items = [Text(text=f"页面{i}") for i in range(3)]
        c = Carousel(children=items)
        assert c.current_index == 0

    def test_autoplay_false(self):
        c = Carousel(autoplay=False)
        assert c.autoplay is False

    def test_interval(self):
        c = Carousel(interval=5.0)
        assert c.interval == 5.0

    def test_autoplay_uses_timer_not_frame_loop(self):
        root = _MockRoot()
        items = [Text(text="1"), Text(text="2")]
        c = Carousel(children=items, autoplay=True, interval=2.0)
        c.parent = root
        c.mount()
        root.timer_manager.set_interval.assert_called()
        args, _ = root.timer_manager.set_interval.call_args
        assert args[1] == 2000  # 秒 → 毫秒只在 timer 边界转换
        # 自动轮播由 timer_manager 驱动（不是 16ms 伪帧循环）：mount 阶段不注册任何
        # 动画；切换动画的 controller 只在该定时点触发后注册（新行为）。
        root.animation_manager.register.assert_not_called()
        root.timer_manager.set_interval.assert_called_once()

        c._on_autoplay_tick()
        root.animation_manager.register.assert_any_call(c._switch_ctrl)
        root.timer_manager.set_interval.assert_called_once()

    def test_dot_bars_and_arrow_metrics(self):
        items = [Text(text=f"page{i}") for i in range(3)]
        c = Carousel(children=items, arrows=True)
        c.layout(BoxConstraints.tight(300, 120))
        rects = c._indicator_rects()
        assert len(rects) == 3
        # antd：激活 24×3、未激活 16×3，gap 4
        assert (rects[0].width, rects[0].height) == (24, 3)
        assert (rects[1].width, rects[1].height) == (16, 3)
        assert rects[1].x - (rects[0].x + rects[0].width) == pytest.approx(4)
        left, right = c._arrow_rects()
        assert left.width == right.width == 16
        assert c._arrow_left.width == 16

    def test_autoplay_tick_advances(self):
        items = [Text(text="1"), Text(text="2")]
        c = Carousel(children=items, autoplay=True)
        assert c.current_index == 0
        c._on_autoplay_tick()
        assert c.current_index == 1
        c._on_autoplay_tick()
        assert c.current_index == 0  # 循环

    def test_unmount_kills_timer(self):
        root = _MockRoot()
        items = [Text(text="1"), Text(text="2")]
        c = Carousel(children=items, autoplay=True)
        c.parent = root
        c.mount()
        c.unmount()
        root.timer_manager.kill_timer.assert_called()

    def test_no_arrows(self):
        c = Carousel(arrows=False)
        assert c.arrows is False

    def test_no_indicators(self):
        c = Carousel(dots=False)
        assert c.dots is False

    def test_layout(self):
        items = [Text(text=f"页面{i}") for i in range(3)]
        c = Carousel(children=items)
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = c.layout(constraints)
        assert w > 0
        assert h > 0

    def test_layout_empty(self):
        c = Carousel()
        constraints = BoxConstraints(0, 500, 0, 500)
        w, h = c.layout(constraints)
        assert w >= 0
        assert h >= 0

    def test_go_to(self):
        items = [Text(text=f"页面{i}") for i in range(3)]
        c = Carousel(children=items)
        c.go_to(2)
        assert c.current_index == 2

    def test_go_to_wraps(self):
        items = [Text(text=f"页面{i}") for i in range(3)]
        c = Carousel(children=items)
        c.go_to(10)
        assert c.current_index == 10 % 3

    def test_after_change_only_on_actual_change(self):
        calls = []
        items = [Text(text=f"页面{i}") for i in range(3)]
        c = Carousel(children=items, after_change=calls.append)
        c.go_to(0)
        assert calls == []
        c.go_to(1)
        assert calls == [1]

    def test_construct_with_active_window_does_not_start_timer(self):
        root = _MockRoot()

        items = [Text(text="1"), Text(text="2")]
        c = Carousel(children=items, autoplay=True, interval=2.0)

        assert c.autoplay is True
        assert c.interval == 2.0
        root.timer_manager.set_interval.assert_not_called()

        c.parent = root
        c.mount()
        root.timer_manager.set_interval.assert_called_once()

        c.unmount()
        root.timer_manager.kill_timer.assert_called_once()
