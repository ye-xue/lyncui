"""Carousel 切换动画（审计批次 2，P1）。

覆盖：
- layout 阶段排好全部 items；切换只做绘制期平移 + clip（约 0.5s，react-slick speed）；
- 动画帧只 request_repaint / 绝不 request_layout（AGENTS §8.7）；
- 动效关闭 / 无 animation_manager 直接落终值且保留 after_change 回调；
- 分层渲染帧只含 BASE_LAYER、mark_all_layers_dirty 不增加；
- 命中跟随当前项（绘制期平移不改变命中矩形）。
"""

from typing import List
from unittest.mock import MagicMock

import pytest

from lyncui.platform.headless.context import HeadlessGraphicsContext
from lyncui.ui import BoxConstraints, Carousel, Text, Window
from lyncui.ui.motion import reset_motion_state, set_motion_tier
from tests.ui._layered import BASE_LAYER, make_layered_window


class _MockRoot:
    _is_window = True

    def __init__(self):
        self.animation_manager = MagicMock()
        self.timer_manager = MagicMock()
        self.hwnd = None

    def __bool__(self):
        return True


@pytest.fixture(autouse=True)
def _reset_motion():
    reset_motion_state()
    yield
    reset_motion_state()


def _render(carousel) -> HeadlessGraphicsContext:
    ctx = HeadlessGraphicsContext()
    carousel.render(ctx)
    return ctx


def _translates(ctx: HeadlessGraphicsContext) -> List[dict]:
    return ctx.find_calls("translate")


def _mount(headless_runner, items=None):
    items = items or [Text(text="A"), Text(text="B"), Text(text="C")]
    carousel = Carousel(children=items)
    win = Window(title="t", width=400, height=300, children=[carousel])
    runner = headless_runner(win)
    runner.pump_frame()
    return carousel, win, runner


class TestSwitchAnimation:
    def test_go_to_registers_controller_and_interpolates(self, headless_runner):
        carousel, win, _runner = _mount(headless_runner)
        carousel.go_to(1)
        assert carousel._switch_active is True
        assert carousel._switch_ctrl.is_animation_active() is True
        assert carousel._switch_direction == 1
        assert win.animation_manager.has_active_animations() is True

        win.animation_manager._process_frame(1 / 60)
        win.animation_manager._process_frame(1 / 60)
        assert 0.0 < carousel._switch_progress() < 1.0

        ctx = _render(carousel)
        width = carousel.width
        dxs = [call["dx"] for call in _translates(ctx)]
        assert any(dx < 0 for dx in dxs)  # 出场项左移
        assert any(dx > 0 for dx in dxs)  # 入场项自右侧滑入
        assert all(abs(dx) <= width + 1 for dx in dxs)

    def test_switch_finishes_to_current_item_only(self, headless_runner):
        carousel, win, _runner = _mount(headless_runner)
        carousel.go_to(1)
        for _ in range(40):
            win.animation_manager._process_frame(1 / 60)
        assert carousel._switch_active is False
        ctx = _render(carousel)
        assert ctx.texts() == ["B"]

    def test_emit_after_change_and_current_index_immediately(self, headless_runner):
        changes: List[int] = []
        carousel = Carousel(
            children=[Text(text="A"), Text(text="B")], after_change=changes.append
        )
        win = Window(title="t", width=400, height=300, children=[carousel])
        runner = headless_runner(win)
        runner.pump_frame()
        carousel.go_to(1)
        assert carousel.current_index == 1
        assert changes == [1]
        for _ in range(40):
            win.animation_manager._process_frame(1 / 60)
        assert changes == [1]  # 动画完成不重复回调

    def test_no_manager_snaps_without_register(self):
        changes: List[int] = []
        carousel = Carousel(children=[Text(text="A"), Text(text="B")], after_change=changes.append)
        carousel.layout(BoxConstraints.tight(300, 200))
        carousel.go_to(1)
        assert carousel._switch_active is False
        assert carousel.current_index == 1
        assert changes == [1]
        ctx = _render(carousel)
        assert ctx.texts() == ["B"]

    def test_motion_off_snaps_and_keeps_callback(self):
        changes: List[int] = []
        root = _MockRoot()
        carousel = Carousel(children=[Text(text="A"), Text(text="B")], after_change=changes.append)
        carousel.parent = root
        carousel.layout(BoxConstraints.tight(300, 200))
        set_motion_tier("off")
        carousel.go_to(1)
        assert carousel._switch_active is False
        assert carousel.current_index == 1
        assert changes == [1]
        root.animation_manager.register.assert_not_called()

    def test_animation_frames_never_request_layout(self, headless_runner):
        carousel, win, _runner = _mount(headless_runner)
        carousel.request_layout = MagicMock()
        carousel.go_to(1)
        request_repaint = carousel.request_repaint
        repaints: List[int] = []
        carousel.request_repaint = lambda: (repaints.append(1), request_repaint())[1]
        for _ in range(10):
            win.animation_manager._process_frame(1 / 60)
        assert repaints
        assert not carousel.request_layout.called

    def test_shortest_direction(self):
        items = [Text(text=str(i)) for i in range(5)]
        carousel = Carousel(children=items)
        carousel.layout(BoxConstraints.tight(300, 200))
        carousel.go_to(3)  # 0→3：前进 3 / 后退 2 → 后退
        assert carousel._switch_direction == -1
        carousel.go_to(4)  # 3→4：前进 1 → 前进
        assert carousel._switch_direction == 1


class TestLayoutAndHitTest:
    def test_layout_lays_out_all_items(self):
        items = [Text(text=str(i)) for i in range(3)]
        carousel = Carousel(children=items)
        carousel.layout(BoxConstraints.tight(320, 180))
        for item in items:
            assert item.width == pytest.approx(320)
            assert item.height == pytest.approx(180)
            assert item.offset_x == pytest.approx(0)
            assert item.offset_y == pytest.approx(0)

    def test_hit_follows_current_item_during_animation(self, headless_runner):
        carousel, _win, _runner = _mount(headless_runner)
        outgoing, incoming = carousel.items[0], carousel.items[1]
        carousel.go_to(1)
        assert carousel._switch_active is True
        hit = carousel.find_component_at(10, 10)
        assert hit is incoming
        assert hit is not outgoing

    def test_unmount_stops_switch_animation(self, headless_runner):
        carousel, win, _runner = _mount(headless_runner)
        carousel.go_to(1)
        assert win.animation_manager.has_active_animations() is True
        carousel.unmount()
        assert carousel._switch_active is False
        assert carousel._switch_ctrl.is_animation_active() is False
        assert win.animation_manager.has_active_animations() is False


class TestLayeredSwitchFrames:
    def test_switch_animation_repaints_base_layer_only(self, headless_runner):
        carousel = Carousel(children=[Text(text="A"), Text(text="B")])
        win, runner, renderer = make_layered_window(
            headless_runner, child=carousel, width=400, height=300
        )
        runner.pump_frame()
        carousel.go_to(1)
        runner.pump_frame()
        assert carousel._switch_active is True

        renderer.reset_recording()
        for _ in range(2):
            win.animation_manager._process_frame(1 / 60)
        runner.pump_frame()
        assert renderer.frames
        for frame in renderer.frames:
            assert frame in ([], [BASE_LAYER])
        assert renderer.all_dirty_calls == 0
