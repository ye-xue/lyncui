"""AnchoredPanel slide-up 显隐动效（审计 §2.2 / §3.4 / §4.2 批次 1-C）。

覆盖：
- 入场注册动画帧，pose 逐帧变化（opacity / scale / dy 收敛到静止 pose）；
- 退场先播动画，``OverlayMotion`` 收尾（settled）后才 ``host.release``；
- 动效关闭 / 无窗口时同步跳终值并立即 release（无动画降级路径）；
- 绘制期 pose 与命中同源（``find_component_at`` 逆变换）、子树剔除关闭、
  ``paint_bounds`` 外扩；
- 动画帧只 ``request_repaint``，绝不 ``request_layout``（AGENTS §8.7）。
"""

import pytest

from lyncui.ui import Container, Window
from lyncui.ui.motion import reset_motion_state, set_motion_tier
from lyncui.ui.overlay._motion import VISIBLE_POSE
from lyncui.ui.overlay.anchored_panel import AnchoredPanel

FRAME = 1.0 / 60.0


@pytest.fixture(autouse=True)
def _clean_motion():
    reset_motion_state()
    yield
    reset_motion_state()


class _DemoPanel(AnchoredPanel):
    """最小锚定面板：120×80 的内容矩形，用于 pose / 命中断言。"""

    WIDTH = 120.0
    HEIGHT = 80.0

    def __init__(self, owner: Container):
        super().__init__(owner, anchor=owner, gap=4.0)
        self.content = Container(width=self.WIDTH, height=self.HEIGHT)
        self.add_child(self.content)

    def layout(self, constraints):
        width, height = self.WIDTH, self.HEIGHT
        self.width, self.height = constraints.constrain(width, height)
        self.content.layout(constraints)
        self.content.set_bounds_internal(0, 0, self.width, self.height)
        return (self.width, self.height)


def _make(headless_runner):
    owner = Container(width=100, height=32)
    win = Window(title="anchored-panel-motion", width=400, height=300, child=owner)
    runner = headless_runner(win)
    runner.pump_frame()
    panel = _DemoPanel(owner)
    return win, runner, owner, panel


def _advance(win, seconds: float) -> None:
    """按 60fps 确定性推进动画（不绘制）。"""
    manager = win.animation_manager
    for _ in range(max(1, int(round(seconds / FRAME)))):
        manager._process_frame(FRAME)


def _open_settled(win, runner, panel) -> None:
    panel.open_panel()
    runner.pump_frame()
    _advance(win, 0.3)
    runner.pump_frame()


def _pose_forward(panel, x: float, y: float):
    """把布局局部坐标按面板当前 pose 正向映射为视觉坐标（与 render 同源）。

    render 变换序列：``translate(dx, dy) → 以 (width/2, 0) 为原点 scale``，
    即 ``p' = S(p + d)``——平移在缩放之前，因此位移量同样被缩放。
    """
    pose = panel._pose
    cx = panel.width / 2.0
    return (
        cx + (x + pose.dx - cx) * pose.scale,
        (y + pose.dy) * pose.scale,
    )


class TestPanelEnter:
    def test_open_registers_animation_and_pose_changes_per_frame(self, headless_runner):
        win, runner, _owner, panel = _make(headless_runner)
        panel.open_panel()
        runner.pump_frame()

        assert panel.is_animating is True
        assert win.animation_manager.has_active_animations() is True
        # 入场起点 = hidden pose（slide-up：透明 + 0.8 缩放 + 下移 8px）；
        # 首帧 pump 已推进一个极小 delta，故使用上界断言
        first = panel._pose
        assert first.opacity < 0.05
        assert first.scale <= 0.81
        assert first.dy > 7.0

        poses = [first]
        for _ in range(5):
            win.animation_manager._process_frame(FRAME)
            poses.append(panel._pose)

        # 逐帧单调向静止 pose 收敛，且每帧都有实际变化
        for before, after in zip(poses, poses[1:]):
            assert after.opacity >= before.opacity
            assert after.scale >= before.scale
            assert after.dy <= before.dy
        assert poses[-1].opacity > poses[0].opacity
        assert poses[-1].scale > poses[0].scale
        assert poses[-1].dy < poses[0].dy

        _advance(win, 0.3)
        assert panel.is_animating is False
        assert panel._pose == VISIBLE_POSE
        assert win.overlay_host.contains(panel) is True

    def test_enter_frames_repaint_but_never_request_layout(self, headless_runner):
        win, runner, _owner, panel = _make(headless_runner)
        panel.open_panel()
        runner.pump_frame()

        layout_calls = []
        repaint_calls = []
        win.request_layout_from = lambda comp: layout_calls.append(comp)  # type: ignore[method-assign]
        win.request_repaint_from = lambda comp: repaint_calls.append(comp)  # type: ignore[method-assign]
        try:
            for _ in range(5):
                win.animation_manager._process_frame(FRAME)
        finally:
            del win.request_layout_from
            del win.request_repaint_from

        assert layout_calls == [], "动画帧不得 request_layout（AGENTS §8.7）"
        assert repaint_calls, "动画帧必须逐帧 request_repaint（AGENTS §8.5）"

    def test_render_applies_pose_opacity_scale_translate(self, headless_runner):
        win, runner, _owner, panel = _make(headless_runner)
        panel.open_panel()
        runner.pump_frame()
        # 推进到中途（约 1/3 时长），此时 pose 明显区别于静止态
        win.animation_manager._process_frame(0.07)
        pose = panel._pose
        assert 0.0 < pose.opacity < 1.0
        assert 0.8 < pose.scale < 1.0

        context = runner.pump_frame()
        # pump 的 TRANSIENT 阶段会先推进一个微小 delta，绘制实际使用的 pose 以
        # 绘制时刻为准（render 读取的正是该值）
        painted_pose = panel._pose
        opacity_calls = context.find_calls("set_opacity")
        scale_calls = context.find_calls("scale")
        translate_calls = context.find_calls("translate")

        assert any(call["opacity"] == pytest.approx(painted_pose.opacity) for call in opacity_calls)
        assert any(call["sx"] == pytest.approx(painted_pose.scale) for call in scale_calls)
        assert any(call["dy"] == pytest.approx(painted_pose.dy) for call in translate_calls)


class TestPanelExit:
    def test_close_animates_then_releases_only_after_settled(self, headless_runner):
        win, runner, _owner, panel = _make(headless_runner)
        _open_settled(win, runner, panel)
        host = win.overlay_host
        assert host.contains(panel) is True

        panel.close()
        # 退场已启动：仍在宿主层内（收尾帧渲染 + 事件拦截）
        assert host.contains(panel) is True
        assert panel.visible is True
        assert panel.is_animating is True

        frames = 0
        while host.contains(panel) and frames < 60:
            win.animation_manager._process_frame(FRAME)
            frames += 1
            if host.contains(panel):
                # 退场未完成前绝不释放
                assert panel.is_animating is True
        assert frames >= 3, "0.2s 退场至少需要数帧，release 不得同步发生"
        assert host.contains(panel) is False
        assert panel.is_animating is False
        assert panel.visible is False
        assert panel._pose == panel.hidden_pose

    def test_reopen_during_leave_reverses_from_current_pose(self, headless_runner):
        win, runner, _owner, panel = _make(headless_runner)
        _open_settled(win, runner, panel)

        panel.close()
        for _ in range(2):
            win.animation_manager._process_frame(FRAME)
        mid = panel._pose
        assert 0.0 < mid.opacity < 1.0

        panel.open_panel()
        assert panel.is_animating is True
        assert panel._pose.opacity == pytest.approx(mid.opacity)
        _advance(win, 0.3)
        assert win.overlay_host.contains(panel) is True
        assert panel._pose == VISIBLE_POSE


class TestPanelDegrade:
    def test_motion_off_snaps_and_releases_synchronously(self, headless_runner):
        win, runner, _owner, panel = _make(headless_runner)
        set_motion_tier("off")

        panel.open_panel()
        assert panel.is_animating is False
        assert panel._pose == VISIBLE_POSE
        assert win.overlay_host.contains(panel) is True
        assert win.animation_manager.has_active_animations() is False

        panel.close()
        assert panel.is_animating is False
        assert win.overlay_host.contains(panel) is False
        assert panel.visible is False
        assert panel._pose == panel.hidden_pose

    def test_no_window_snaps_without_adopt(self):
        owner = Container(width=100, height=32)
        panel = _DemoPanel(owner)  # owner 未挂载 → 无根窗口

        panel.open_panel()
        assert panel.is_animating is False
        assert panel._pose == VISIBLE_POSE  # 同步跳显示终值
        assert owner.get_root_window() is None

        panel.close()
        assert panel.is_animating is False
        assert panel._pose == panel.hidden_pose  # 同步跳隐藏终值，且不抛错
        panel.dispose_panel()


class TestPoseHitTestConsistency:
    def test_open_panel_hit_test_maps_visual_position(self, headless_runner):
        win, runner, _owner, panel = _make(headless_runner)
        panel.open_panel()
        runner.pump_frame()
        win.animation_manager._process_frame(0.07)
        pose = panel._pose
        assert pose.scale != 1.0 and pose.dy != 0.0

        # 视觉坐标（经 pose 正向映射）命中面板内容
        visual_x, visual_y = _pose_forward(panel, panel.width / 2, panel.height / 2)
        assert panel.find_component_at(visual_x, visual_y) is not None

        # 布局矩形的右下角此时在视觉上并不在面板内（缩放 + 下移）：
        # 命中必须按视觉位置（逆变换后落在布局矩形外 → 不可命中），
        # 与 render 的绘制变换严格同源（AGENTS §18 红线）。
        layout_corner = (panel.width - 1.0, panel.height - 1.0)
        assert panel.find_component_at(*layout_corner) is None

    def test_hit_inverse_order_with_scale_and_translate(self, headless_runner):
        """scale 与 dy 同时存在时逆变换必须「先逆缩放、再逆平移」。

        render 的平移在缩放之前（``p' = S(p + d)``），逆变换顺序不可交换：
        先减平移会让缩放放大平移量的偏差（dy=8、scale=0.8 时约 2px）。
        取顶部边缘附近的点足以暴露顺序错误（错误顺序逆变换后 y<0 丢失命中）。
        """
        win, runner, _owner, panel = _make(headless_runner)
        panel.open_panel()
        runner.pump_frame()
        win.animation_manager._process_frame(0.07)
        pose = panel._pose
        assert pose.scale != 1.0 and pose.dy != 0.0

        logical_x, logical_y = panel.width / 2.0, 1.0
        visual_x, visual_y = _pose_forward(panel, logical_x, logical_y)
        assert panel.find_component_at(visual_x, visual_y) is not None

    def test_settled_panel_hit_test_matches_layout(self, headless_runner):
        win, runner, _owner, panel = _make(headless_runner)
        _open_settled(win, runner, panel)
        assert panel._pose == VISIBLE_POSE
        assert panel.find_component_at(panel.width / 2, panel.height / 2) is not None
        assert panel.find_component_at(panel.width + 5, panel.height / 2) is None

    def test_subtree_culling_disabled_and_paint_bounds_expanded(self, headless_runner):
        _win, _runner, _owner, panel = _make(headless_runner)
        assert panel._allows_subtree_culling is False
        # 布局尺寸尚未测量时边界安全；测量后至少覆盖布局矩形
        panel.width, panel.height = 120.0, 80.0
        bounds = panel.paint_bounds()
        assert bounds[0] <= 0.0 and bounds[1] <= 0.0
        assert bounds[0] + bounds[2] >= panel.width
        assert bounds[1] + bounds[3] >= panel.height


class TestOwnerLifecycle:
    def test_dispose_panel_is_terminal_and_stops_motion(self, headless_runner):
        win, runner, _owner, panel = _make(headless_runner)
        _open_settled(win, runner, panel)
        panel.dispose_panel()
        assert win.overlay_host.contains(panel) is False
        assert win.animation_manager.has_active_animations() is False
        # 已销毁的面板再次 open 抛 RuntimeError（宿主终态语义不变）
        with pytest.raises(RuntimeError):
            panel.open_panel()

    def test_owner_unmount_disposes_motion(self, headless_runner):
        win, runner, owner, panel = _make(headless_runner)
        _open_settled(win, runner, panel)
        win.remove_child(owner)
        runner.pump_frame()
        assert win.overlay_host.contains(panel) is False
        assert panel._motion is None
        assert win.animation_manager.has_active_animations() is False
