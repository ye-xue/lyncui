"""Tooltip / Popover / Popconfirm 显隐动效：antd ``zoom-big-fast``（审计批次 1-D）。

接入 ``ui/overlay/_motion.py`` 的 ``OverlayMotion``：

- 入场：``opacity 0 → 1`` + ``scale 0.8 → 1``，0.1s（``duration_fast`` token），
  enter ``ease_out_circ``；退场反向，leave ``ease_in_out_circ``；
- 缩放原点 = 箭头尖端（绘制期变换，尖端贴住锚点）；
- 退场动画 settled 后才从宿主 release（期间保留收尾帧，不再参与命中）；
- 动效关闭（``reduced`` / ``off`` / 无窗口）直接跳终值并同步 release；
- 重复 show 只更新位置，不重启动画；
- 动画帧只 request_repaint（禁止 request_layout），分层渲染稳定帧只含条目层。
"""

from unittest.mock import MagicMock

import pytest

from lyncui.core.animation import AnimationFrame
from lyncui.theme import theme_manager
from lyncui.ui import Container, Popconfirm, Popover, Tooltip, Window
from lyncui.ui.motion import motion_duration, reset_motion_state, set_motion_tier
from lyncui.ui.overlay._motion import VISIBLE_POSE
from tests.ui._layered import BASE_LAYER, make_layered_window


@pytest.fixture(autouse=True)
def _clean_motion():
    reset_motion_state()
    yield
    reset_motion_state()


def _make_window(headless_runner, child, *, width=400, height=300):
    win = Window(title="bubble-motion", width=width, height=height, child=child)
    runner = headless_runner(win)
    runner.pump_frame()
    return win, runner


def _make_tooltip(headless_runner):
    tooltip = Tooltip(title="提示文字", child=Container(width=80, height=24))
    win, runner = _make_window(headless_runner, tooltip)
    return win, runner, tooltip


def _settle(win):
    """立即收尾当前动画（等价退场动画自然播放到底）。"""
    win.animation_manager.finish_all()


def _advance(bubble, seconds):
    """确定性地推进气泡的 motion controller（不依赖墙钟帧间隔）。"""
    bubble._motion._ctrl.on_animation_frame(
        AnimationFrame(timestamp=0.0, delta_time=seconds)
    )


def _center(widget):
    ax, ay = widget.get_absolute_position()
    return int(ax + widget.width / 2), int(ay + widget.height / 2)


# ==================== Tooltip ====================


class TestTooltipMotion:
    def test_show_registers_enter_animation_from_zoom_big_fast(self, headless_runner):
        win, runner, tooltip = _make_tooltip(headless_runner)
        tooltip.show(200, 150)

        bubble = tooltip._overlay
        assert bubble is not None
        motion = bubble._motion
        # 注册即活跃（不依赖墙钟帧间隔）
        assert motion.is_open is True
        assert motion.is_animating is True
        assert win.animation_manager.has_active_animations() is True
        # 时长走 motion token：fast = 0.1s（不硬编码）
        assert bubble.BUBBLE_MOTION_DURATION == "fast"
        assert motion._ctrl.duration == pytest.approx(
            theme_manager.current_theme.duration_fast
        )
        assert motion._ctrl.duration == pytest.approx(motion_duration("fast"))
        runner.pump_frame()

    def test_enter_pose_fades_and_zooms_from_0_8(self, headless_runner):
        win, runner, tooltip = _make_tooltip(headless_runner)
        tooltip.show(200, 150)
        bubble = tooltip._overlay
        _advance(bubble, bubble._motion._ctrl.duration * 0.5)

        pose = bubble._motion.pose
        assert 0.0 < pose.opacity < 1.0
        assert 0.8 <= pose.scale < 1.0
        runner.pump_frame()

        _settle(win)
        runner.pump_frame()
        assert bubble._motion.pose == VISIBLE_POSE
        assert bubble._motion.progress == pytest.approx(1.0)
        assert bubble._motion.is_animating is False
        assert win.overlay_host.contains(bubble) is True
        assert bubble.visible is True

    def test_entrance_interrupted_by_hide_continues_from_current_pose(
        self, headless_runner
    ):
        _win, runner, tooltip = _make_tooltip(headless_runner)
        tooltip.show(200, 150)
        bubble = tooltip._overlay
        _advance(bubble, bubble._motion._ctrl.duration * 0.5)
        mid = bubble._motion.progress
        assert 0.0 < mid < 1.0

        tooltip.hide()
        # 可中断反向：从当前进度向下续播，不跳回 1 / 0
        _advance(bubble, bubble._motion._ctrl.duration * 0.1)
        assert 0.0 < bubble._motion.progress < mid
        runner.pump_frame()

    def test_hide_keeps_entry_until_exit_settles(self, headless_runner):
        win, runner, tooltip = _make_tooltip(headless_runner)
        tooltip.show(200, 150)
        runner.pump_frame()
        _settle(win)
        runner.pump_frame()
        bubble = tooltip._overlay

        tooltip.hide()
        # 退场动画期间：仍可见（收尾帧渲染）、条目仍在栈内，尚未 release
        assert tooltip._visible_tooltip is False
        assert bubble.is_closing is True
        assert bubble.visible is True
        assert win.overlay_host.contains(bubble) is True
        assert bubble._motion.is_animating is True
        runner.pump_frame()

        _settle(win)
        runner.pump_frame()
        assert bubble.visible is False
        assert win.overlay_host.contains(bubble) is False
        assert win.overlays == ()

    @pytest.mark.parametrize("tier", ["reduced", "off"])
    def test_motion_disabled_snaps_and_releases_synchronously(
        self, headless_runner, tier
    ):
        win, runner, tooltip = _make_tooltip(headless_runner)
        set_motion_tier(tier)

        tooltip.show(200, 150)
        runner.pump_frame()
        bubble = tooltip._overlay
        # 无动画环境：直接落终值，不注册动画帧
        assert bubble._motion.progress == pytest.approx(1.0)
        assert bubble._motion.pose == VISIBLE_POSE
        assert bubble._motion.is_animating is False
        assert win.animation_manager.has_active_animations() is False

        tooltip.hide()
        # 同步跳终值 + 同步 release（无需任何帧）
        assert bubble.visible is False
        assert win.overlay_host.contains(bubble) is False

    def test_repeated_show_updates_position_without_restarting(self, headless_runner):
        _win, runner, tooltip = _make_tooltip(headless_runner)
        tooltip.show(200, 150)
        bubble = tooltip._overlay
        motion = bubble._motion
        assert motion.is_animating is True
        before = motion.progress

        # 重复 show：只更新箭头目标，不重启入场动画（进度不回到 0）
        tooltip.show(120, 120)
        assert motion.is_animating is True
        assert motion.progress == pytest.approx(before)
        assert motion.is_open is True
        assert tooltip._arrow_target_x == 120

        runner.pump_frame()
        tip_x, tip_y = bubble._arrow_tip_local()
        ax, ay = bubble.get_absolute_position()
        assert ax + tip_x == pytest.approx(120, abs=1.5)
        assert ay + tip_y == pytest.approx(120, abs=1.5)

    def test_repeated_show_when_fully_open_is_noop(self, headless_runner):
        win, runner, tooltip = _make_tooltip(headless_runner)
        tooltip.show(200, 150)
        runner.pump_frame()
        _settle(win)
        runner.pump_frame()
        bubble = tooltip._overlay
        assert bubble._motion.is_animating is False

        tooltip.show(120, 120)
        assert bubble._motion.is_animating is False
        assert bubble._motion.pose == VISIBLE_POSE
        assert tooltip._arrow_target_x == 120

    def test_unmount_disposes_motion(self, headless_runner):
        win, runner, tooltip = _make_tooltip(headless_runner)
        tooltip.show(100, 100)
        bubble = tooltip._overlay
        assert bubble._motion._ctrl in win.animation_manager._animatables

        runner.pump_frame()
        win.remove_child(tooltip)
        runner.pump_frame()
        assert bubble._motion._ctrl not in win.animation_manager._animatables
        assert bubble._motion.is_animating is False

    def test_render_scales_about_arrow_tip_and_fades(self, headless_runner):
        win, runner, tooltip = _make_tooltip(headless_runner)
        tooltip.show(200, 150)
        runner.pump_frame()  # 先完成气泡布局，箭头尖端坐标才有效
        bubble = tooltip._overlay
        _advance(bubble, bubble._motion._ctrl.duration * 0.5)
        tip_x, tip_y = bubble._arrow_tip_local()

        runner.pump_frame()
        ctx = runner.context
        pose = bubble._motion.pose
        assert 0.8 <= pose.scale < 1.0
        assert pose.opacity < 1.0

        scale_calls = ctx.find_calls("scale")
        assert scale_calls, "动画期必须以箭头尖端为原点缩放绘制"
        assert scale_calls[-1]["sx"] == pytest.approx(pose.scale)
        assert scale_calls[-1]["sy"] == pytest.approx(pose.scale)

        translates = [(c["dx"], c["dy"]) for c in ctx.find_calls("translate")]
        assert any(
            dx == pytest.approx(tip_x) and dy == pytest.approx(tip_y)
            for dx, dy in translates
        ), "缩放原点必须是变换前的箭头尖端坐标"
        assert any(
            dx == pytest.approx(-tip_x) and dy == pytest.approx(-tip_y)
            for dx, dy in translates
        )

        opacities = [c["opacity"] for c in ctx.find_calls("set_opacity")]
        assert any(value < 1.0 for value in opacities), "入场必须做 fade"

        # 对子树施加绘制期变换 → 禁止子树剔除
        assert bubble._allows_subtree_culling is False

    def test_paint_bounds_conservative_during_scaled_pose(self, headless_runner):
        _win, runner, tooltip = _make_tooltip(headless_runner)
        tooltip.show(200, 150)
        runner.pump_frame()
        bubble = tooltip._overlay
        _advance(bubble, bubble._motion._ctrl.duration * 0.5)
        pose = bubble._motion.pose
        tip_x, tip_y = bubble._arrow_tip_local()
        left, top, width, height = bubble.paint_bounds()

        for px, py in (
            (0.0, 0.0),
            (bubble.width, 0.0),
            (0.0, bubble.height),
            (bubble.width, bubble.height),
        ):
            sx = tip_x + pose.scale * (px - tip_x)
            sy = tip_y + pose.scale * (py - tip_y)
            assert left <= sx <= left + width
            assert top <= sy <= top + height

    def test_steady_state_render_has_no_transform(self, headless_runner):
        win, runner, tooltip = _make_tooltip(headless_runner)
        tooltip.show(200, 150)
        runner.pump_frame()
        _settle(win)
        runner.pump_frame()

        runner.pump_frame()
        ctx = runner.context
        assert ctx.find_calls("scale") == []
        assert ctx.find_calls("set_opacity") == []

    def test_animation_frames_do_not_request_layout(self, headless_runner, monkeypatch):
        win, runner, tooltip = _make_tooltip(headless_runner)
        tooltip.show(200, 150)
        bubble = tooltip._overlay
        assert bubble._motion.is_animating is True

        layout_calls = []
        monkeypatch.setattr(bubble, "request_layout", lambda: layout_calls.append(True))

        # 直接驱动动画帧（0.05s < 0.1s），不经过墙钟；帧内不得触发 request_layout
        for _ in range(3):
            win.animation_manager._process_frame(1 / 60)

        assert bubble._motion.is_animating is True
        assert layout_calls == [], "动画帧禁止 request_layout（AGENTS §8.7）"
        runner.pump_frame()


class TestTooltipLayeredMotionFrames:
    def test_animation_frames_repaint_only_bubble_layer(self, headless_runner):
        tooltip = Tooltip(title="提示文字", child=Container(width=80, height=24))
        win, runner, renderer = make_layered_window(
            headless_runner, children=[tooltip], width=400, height=300
        )
        runner.pump_frame()

        tooltip.show(200, 150)
        bubble = tooltip._overlay
        assert bubble is not None and bubble._motion.is_animating is True

        runner.pump_frame()  # 首帧：采用条目 + 布局（结构性变化允许整窗）
        if bubble._motion.is_animating:
            renderer.reset_recording()
            for _ in range(2):
                win.animation_manager._process_frame(1 / 60)
            runner.pump_frame()

            assert renderer.frames, "动画帧必须驱动重绘"
            for frame in renderer.frames:
                assert BASE_LAYER not in frame, "动画稳定帧不得重绘内容层"
                assert frame in ([], [bubble])
            assert any(frame == [bubble] for frame in renderer.frames)
            assert renderer.all_dirty_calls == 0


# ==================== Popover ====================


class TestPopoverMotion:
    def _make(self, headless_runner, changes):
        popover = Popover(
            title="标题",
            content="内容",
            child=Container(width=80, height=24),
            trigger="click",
            on_open_change=changes.append,
        )
        win, runner = _make_window(headless_runner, popover)
        return win, runner, popover

    def test_open_change_false_fires_after_exit_settles(self, headless_runner):
        changes = []
        win, runner, popover = self._make(headless_runner, changes)
        popover.open = True
        bubble = popover._overlay
        assert changes == [True]
        assert bubble._motion.is_animating is True
        runner.pump_frame()

        popover.open = False
        # 退场动画未结束：尚未 release、关闭回调不触发
        assert changes == [True]
        assert bubble.is_closing is True
        assert win.overlay_host.contains(bubble) is True
        runner.pump_frame()

        _settle(win)
        runner.pump_frame()
        assert changes == [True, False]
        assert win.overlay_host.contains(bubble) is False
        assert bubble.visible is False

    def test_reopen_during_exit_interrupts(self, headless_runner):
        changes = []
        win, runner, popover = self._make(headless_runner, changes)
        popover.open = True
        runner.pump_frame()
        bubble = popover._overlay

        popover.open = False
        runner.pump_frame()
        assert bubble.is_closing is True

        popover.open = True
        runner.pump_frame()
        assert bubble.is_closing is False
        assert bubble._motion.is_open is True
        assert win.overlay_host.contains(bubble) is True
        assert bubble.visible is True

    @pytest.mark.parametrize("tier", ["reduced", "off"])
    def test_motion_disabled_closes_synchronously(self, headless_runner, tier):
        changes = []
        win, runner, popover = self._make(headless_runner, changes)
        set_motion_tier(tier)

        popover.open = True
        runner.pump_frame()
        bubble = popover._overlay
        assert bubble._motion.is_animating is False
        assert win.animation_manager.has_active_animations() is False

        popover.open = False
        # 同步跳终值 + 同步 release + 同步关闭回调
        assert changes == [True, False]
        assert win.overlay_host.contains(bubble) is False
        assert bubble.visible is False


# ==================== Popconfirm ====================


class TestPopconfirmMotion:
    def _make(self, headless_runner, changes):
        popconfirm = Popconfirm(
            title="确认删除？",
            child=Container(width=80, height=24),
            on_open_change=changes.append,
        )
        win, runner = _make_window(headless_runner, popconfirm)
        return win, runner, popconfirm

    def test_click_open_registers_animation(self, headless_runner):
        changes = []
        win, runner, popconfirm = self._make(headless_runner, changes)
        runner.click(*_center(popconfirm))

        bubble = popconfirm._bubble
        assert bubble is not None
        assert changes == [True]
        assert bubble._motion.is_animating is True
        assert win.animation_manager.has_active_animations() is True
        runner.pump_frame()
        assert 0.0 <= bubble._motion.pose.opacity < 1.0

    def test_close_callback_and_release_after_exit_settles(self, headless_runner):
        changes = []
        win, runner, popconfirm = self._make(headless_runner, changes)
        runner.click(*_center(popconfirm))
        runner.pump_frame()
        bubble = popconfirm._bubble
        assert changes == [True]

        cancel = bubble._cancel_button
        runner.click(*_center(cancel))
        runner.pump_frame()

        # 逻辑已关闭，但退场动画期间仍保留条目、关闭回调延后
        assert popconfirm.open is False
        assert changes == [True]
        assert win.overlay_host.contains(bubble) is True
        assert bubble.is_closing is True
        # 退场期不参与命中（点击穿透到下层）
        assert bubble.find_component_at(5.0, 5.0) is None

        _settle(win)
        runner.pump_frame()
        assert changes == [True, False]
        assert win.overlay_host.contains(bubble) is False
        assert bubble.visible is False

    @pytest.mark.parametrize("tier", ["reduced", "off"])
    def test_motion_disabled_closes_synchronously(self, headless_runner, tier):
        changes = []
        win, runner, popconfirm = self._make(headless_runner, changes)
        set_motion_tier(tier)

        runner.click(*_center(popconfirm))
        runner.pump_frame()
        bubble = popconfirm._bubble
        assert bubble._motion.is_animating is False
        assert win.animation_manager.has_active_animations() is False
        assert changes == [True]

        runner.click(*_center(popconfirm))
        # 同步跳终值 + 同步 release + 同步关闭回调
        assert popconfirm.open is False
        assert changes == [True, False]
        assert win.overlay_host.contains(bubble) is False


# ==================== 无窗口 / 未挂载降级 ====================


class TestNoWindowFallback:
    def test_tooltip_hide_without_window_has_no_overlay(self):
        tooltip = Tooltip(title="提示")
        tooltip.show()
        assert tooltip._visible_tooltip is True
        tooltip.hide()
        assert tooltip._visible_tooltip is False
        assert tooltip._overlay is None

    def test_direct_bubble_motion_without_manager_snaps(self):
        """无 animation_manager（未挂载 owner）时 OverlayMotion 直接跳终值。"""
        from lyncui.ui.feedback._anchored_bubble import _AnchoredBubbleBase

        owner = MagicMock()
        owner.placement = "top"
        owner.ARROW_SIZE = 6
        owner._make_placement.return_value = MagicMock()
        bubble = _AnchoredBubbleBase(owner)
        assert bubble._motion.set_open(True) is False
        assert bubble._motion.progress == pytest.approx(1.0)
        assert bubble._motion.is_animating is False
