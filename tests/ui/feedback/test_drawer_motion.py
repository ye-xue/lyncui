"""Drawer 滑入/滑出动效（审计批次 2 P1，§2.3 遗留项）。

覆盖：
- 时长 token 化：``duration_slow`` 在动画启动期动态读取（不再硬编码 0.3 秒），
  保留 ``_AnimatedOverlayBase`` 的 antd enter / leave 曲线；
- 绘制期滑入偏移与命中同源：``find_component_at`` / 关闭按钮 / 遮罩判定做严格
  逆变换，``paint_bounds`` 保守外扩，``_allows_subtree_culling=False``；
- 动效关闭 / 无 animation_manager 直接跳终值并触发 ``after_open_change``；
- 动画帧只 request_repaint，不 request_layout；
- 分层渲染下动画稳定帧只重绘 Drawer 条目层，无整窗布局。
"""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from lyncui.core.animation import AnimationFrame, Curves
from lyncui.theme import theme_manager
from lyncui.ui import BoxConstraints, Drawer, Text, Window
from lyncui.ui.motion import reset_motion_state, set_motion_tier

from .._layered import BASE_LAYER


class _MockRoot:
    _is_window = True

    def __init__(self):
        self.animation_manager = MagicMock()
        self.timer_manager = MagicMock()
        self.focus_manager = MagicMock()
        self.wm = MagicMock()
        self.hwnd = None

    def __bool__(self):
        return True


class _FakeEvent:
    """最小 Event 桩：Drawer 关闭 / 遮罩判定只需要坐标与 handled 语义。"""

    def __init__(self, local_x: float, local_y: float):
        self.mouse = SimpleNamespace(x=local_x, y=local_y)
        self.local_x = local_x
        self.local_y = local_y
        self.is_handled = False
        self.stopped = False

    def stop_propagation(self):
        self.stopped = True


@pytest.fixture(autouse=True)
def _reset_motion():
    reset_motion_state()
    yield
    reset_motion_state()


def _drive(ctrl, total: float, step: float = 1 / 60) -> None:
    elapsed = 0.0
    while elapsed < total and ctrl.is_animation_active():
        ctrl.on_animation_frame(AnimationFrame(timestamp=elapsed, delta_time=step))
        elapsed += step


def _layout_drawer(drawer, width=600, height=400):
    drawer.layout(BoxConstraints(0, width, 0, height))
    return drawer


class TestDurationToken:
    def test_uses_theme_duration_token(self):
        root = _MockRoot()
        drawer = Drawer(title="t")
        drawer.parent = root
        drawer.show()
        assert drawer._anim_ctrl.duration == pytest.approx(theme_manager.current_theme.duration_slow)

    def test_duration_read_dynamically_on_start(self):
        """主题切换后新动画使用新时长（启动期读取，非构造器/类属性快照）。"""
        root = _MockRoot()
        drawer = Drawer(title="t")
        drawer.parent = root
        theme = theme_manager.current_theme
        original = theme.duration_slow
        theme.duration_slow = 0.42
        try:
            drawer.show()
            assert drawer._anim_ctrl.duration == pytest.approx(0.42)
        finally:
            theme.duration_slow = original

    def test_no_hardcoded_seconds_in_class(self):
        assert Drawer._anim_duration is None
        assert Drawer._anim_duration_token == "slow"

    def test_enter_and_leave_use_css_ease(self):
        root = _MockRoot()
        drawer = Drawer(title="t")
        drawer.parent = root
        drawer.show()
        # antd Drawer 面板 `transition: all` → CSS ease（非 easeOutCirc）
        assert drawer._anim_curved._curve is Curves.ease
        _drive(drawer._anim_ctrl, drawer._anim_ctrl.duration + 0.01)
        drawer.hide()
        assert drawer._anim_curved._curve is Curves.ease


class TestSlideHitSync:
    def _prepared(self, placement="right", size=378):
        drawer = Drawer(title="T", child=Text("BODY"), placement=placement, size=size)
        drawer.show()  # 无窗口：直接跳变终值
        _layout_drawer(drawer)
        drawer._anim_tween = SimpleNamespace(value=0.5)  # type: ignore[assignment]
        return drawer

    def test_find_component_at_inverse_transform(self):
        drawer = self._prepared("right")
        child = drawer.child
        assert child is not None
        anim_dx = 378 * 0.5
        visual_point = (child.offset_x + anim_dx + 2.0, child.offset_y + 2.0)
        assert drawer.find_component_at(*visual_point) is child

        # 布局坐标点（未加滑入偏移）在视觉上属于遮罩区域，不应命中子树
        layout_point = (child.offset_x + 2.0, child.offset_y + 2.0)
        assert drawer.find_component_at(*layout_point) is drawer

    def test_close_button_hit_follows_slide(self):
        drawer = self._prepared("right")
        x, y, size = drawer._close_button_rect()
        anim_dx = 378 * 0.5
        assert drawer._hit_close(x + anim_dx + size / 2, y + size / 2) is True
        assert drawer._hit_close(x + size / 2, y + size / 2) is False

    def test_mask_click_uses_visual_panel_position(self):
        drawer = self._prepared("right")
        # 布局面板左缘 222；半程滑入后面板视觉左缘 411。
        # x=300 视觉上是遮罩（旧实现按布局坐标会漏判为面板内部）。
        event = _FakeEvent(300, 200)
        drawer._handle_mouse_down(event)
        assert drawer._visible is False

    def test_paint_bounds_extends_for_slide(self):
        from lyncui.ui.feedback._shadow import shadow_group_bounds

        drawer = self._prepared("right")
        offset = float(theme_manager.current_theme.shadow_secondary_offset_y)
        sx, sy, sw, sh = shadow_group_bounds(
            drawer.width, drawer.height, offset_x=-offset, offset_y=0.0
        )
        left, top, width, height = drawer.paint_bounds()
        assert (left, top) == pytest.approx((sx, sy))
        assert width == pytest.approx(sw + 378 * 0.5)
        assert height == pytest.approx(sh)

        left_drawer = self._prepared("left")
        lsx, lsy, lsw, lsh = shadow_group_bounds(
            left_drawer.width, left_drawer.height, offset_x=offset, offset_y=0.0
        )
        left, top, width, height = left_drawer.paint_bounds()
        assert left == pytest.approx(lsx - 378 * 0.5)
        assert top == pytest.approx(lsy)
        assert width == pytest.approx(lsw + 378 * 0.5)
        assert height == pytest.approx(lsh)

        bottom_drawer = self._prepared("bottom", size=120)
        bsx, bsy, bsw, bsh = shadow_group_bounds(
            bottom_drawer.width, bottom_drawer.height, offset_x=0.0, offset_y=-offset
        )
        _left, top, _width, height = bottom_drawer.paint_bounds()
        assert top == pytest.approx(bsy)
        assert height == pytest.approx(bsh + 120 * 0.5)

    def test_subtree_culling_disabled(self):
        assert Drawer._allows_subtree_culling is False

    def test_render_applies_translate_and_mask_progress(self):
        drawer = self._prepared("right")
        ctx = MagicMock()
        drawer.render(ctx)
        ctx.save.assert_called()
        translate_calls = [c.args for c in ctx.translate.call_args_list]
        assert (378 * 0.5, 0.0) in translate_calls
        ctx.restore.assert_called()
        first_rect_call = ctx.draw_rectangle.call_args_list[0]
        mask_color = first_rect_call.kwargs["fill_color"]
        expected_alpha = int(theme_manager.current_theme.bg_mask.a * 0.5)
        assert mask_color.a == expected_alpha


class TestMotionFallback:
    def test_motion_off_jumps_and_settles(self):
        settled = []
        root = _MockRoot()
        drawer = Drawer(title="t", after_open_change=lambda value: settled.append(value))
        drawer.parent = root
        set_motion_tier("off")
        drawer.show()
        assert drawer._anim_tween.value == pytest.approx(1.0)
        assert drawer._anim_ctrl.is_animation_active() is False
        assert drawer.visible is True
        assert settled == [True]
        root.animation_manager.register.assert_not_called()

        drawer.hide()
        assert drawer._anim_tween.value == pytest.approx(0.0)
        assert drawer.visible is False
        assert settled == [True, False]

    def test_no_window_jumps_and_settles(self):
        settled = []
        drawer = Drawer(title="t", after_open_change=lambda value: settled.append(value))
        drawer.show()
        assert drawer._anim_tween.value == pytest.approx(1.0)
        drawer.hide()
        assert drawer._anim_tween.value == pytest.approx(0.0)
        assert settled == [True, False]

    def test_settle_callback_fires_after_natural_animation(self):
        settled = []
        root = _MockRoot()
        drawer = Drawer(title="t", after_open_change=lambda value: settled.append(value))
        drawer.parent = root
        drawer.show()
        _drive(drawer._anim_ctrl, drawer._anim_ctrl.duration + 0.01)
        assert settled == [True]
        drawer.hide()
        _drive(drawer._anim_ctrl, drawer._anim_ctrl.duration + 0.01)
        assert settled == [True, False]


class TestAnimationFrames:
    def test_animation_frames_only_repaint(self, headless_runner):
        drawer = Drawer(title="T", child=Text("BODY"), open=True)
        win = Window(title="drawer", width=600, height=400, child=drawer)
        runner = headless_runner(win)
        runner.pump_frame()

        drawer.hide()
        assert drawer._anim_ctrl.is_animation_active() is True
        assert win._needs_layout is True  # hide() 的一次性布局请求

        drawer.request_repaint = MagicMock(wraps=drawer.request_repaint)
        drawer.request_layout = MagicMock()
        for _ in range(5):
            win.animation_manager._process_frame(1 / 60)
        assert drawer.request_repaint.call_count >= 5
        assert not drawer.request_layout.called


class TestLayeredFrames:
    def test_animation_frames_only_repaint_drawer_layer(self, layered_window):
        drawer = Drawer(title="T", child=Text("BODY"), size=200)
        win, runner, renderer = layered_window(children=[], width=600, height=400)
        win.show_overlay(drawer, layer="modal")
        runner.pump_frame()  # 采用 + 首帧布局（结构性变化允许整窗）

        renderer.reset_recording()
        for _ in range(3):
            win.animation_manager._process_frame(1 / 60)
            runner.pump_frame()
        assert renderer.frames, "动画帧必须驱动重绘"
        for frame in renderer.frames:
            assert BASE_LAYER not in frame
            assert frame in ([], [drawer])
        assert any(frame == [drawer] for frame in renderer.frames)
        assert renderer.all_dirty_calls == 0
        assert win._needs_layout is False

        # 退场：首帧布局请求消化后，稳定动画帧同样只重绘条目层
        drawer.hide()
        runner.pump_frame()
        renderer.reset_recording()
        for _ in range(3):
            win.animation_manager._process_frame(1 / 60)
            runner.pump_frame()
        for frame in renderer.frames:
            assert BASE_LAYER not in frame
            assert frame in ([], [drawer])
        assert renderer.all_dirty_calls == 0
        assert win._needs_layout is False
