"""路由切换过渡的行为、可访问性、生命周期与渲染纪律。

使用确定性动画帧（不睡等实时时钟）；时长始终来自 motion token。
"""

import math

import pytest

from tests.ui._layered import BASE_LAYER, LayeredHeadlessRenderer
from tiny_gui.core import RouteConfig, Router
from tiny_gui.core.events import EventType
from tiny_gui.core.graphics import Rect
from tiny_gui.ui import (
    BoxConstraints,
    Button,
    Column,
    Component,
    Container,
    Overlay,
    RouterView,
    RouteTransition,
    Text,
    Window,
)
from tiny_gui.ui.motion import motion_curve, motion_direction, motion_duration, reset_motion_state, set_motion_tier


@pytest.fixture(autouse=True)
def _motion_state():
    reset_motion_state()
    yield
    reset_motion_state()


class _Page(Component):
    """可自定义尺寸的页面探针，记录布局与绘制次数。"""

    def __init__(self, name="page", width=100.0, height=60.0, **kwargs):
        super().__init__(**kwargs)
        self.name = name
        self._w = width
        self._h = height
        self.layouts = 0
        self.renders = 0
        self.positioned = False
        self.paint_seen = []
        self.unmounted = 0

    def layout(self, constraints):
        self.layouts += 1
        self.width, self.height = constraints.constrain(self._w, self._h)
        return (self.width, self.height)

    def render(self, context):
        self.renders += 1
        self.paint_seen.append(self._live_context_snapshot(context))
        context.draw_rectangle(Rect(0.0, 0.0, self.width, self.height), fill_color=None)

    def _live_context_snapshot(self, context):
        # 探针记录真实绘制状态；在 D2D / 叠加 Opacity 中同样应为相乘后的效果。
        self.positioned = True
        return getattr(context, "opacity", None)

    def unmount(self):
        if getattr(self, "_is_mounted", False):
            self.unmounted += 1
        super().unmount()


def _setup(headless_runner, *, mode="fade", pages=None, width=240, height=160):
    """每页各自一个新的探针；路由表可通过 pages=[(path, class_or_factory), ...] 指定。"""
    router = Router(initial="/a")
    if pages is None:
        pages = [("/a", lambda: _Page("a")), ("/b", lambda: _Page("b"))]
    for item in pages:
        path, factory = item[0], item[1]
        cfg = item[2] if len(item) > 2 else {}
        router.add_route(path, factory, **cfg)
    view = RouterView(transition=mode)
    window = Window(child=view, router=router, width=width, height=height)
    runner = headless_runner(window)
    runner.pump_frame()
    return router, view, window, runner


def _step(window, runner, seconds=0.04):
    """推进管理器一帧并绘制一帧，返回当前渲染 context。"""
    window.animation_manager._process_frame(seconds)
    runner.pump_frame()
    return window.renderer.paint_context


def _settle(window, runner, limit=40, seconds=0.067):
    for _ in range(limit):
        if not window.animation_manager.has_active_animations():
            break
        _step(window, runner, seconds)
    else:
        raise AssertionError("transition did not settle")
    runner.pump_frame()


def test_transition_default_enum_normalization_and_runtime_setter():
    rv = RouterView()
    assert rv.transition is RouteTransition.NONE
    for raw, expected in [
        ("fade", RouteTransition.FADE),
        ("SLIDE-LEFT", RouteTransition.SLIDE_LEFT),
        ("slideRight", RouteTransition.SLIDE_RIGHT),
        ("slide_up", RouteTransition.SLIDE_UP),
        ("SlIdE-DoWn", RouteTransition.SLIDE_DOWN),
        ("none", RouteTransition.NONE),
        (RouteTransition.FADE, RouteTransition.FADE),
        (None, RouteTransition.NONE),
    ]:
        rv.transition = raw
        assert rv.transition is expected
    for bad in ("spin", 123):
        with pytest.raises(ValueError):
            rv.transition = bad
    assert rv.transition is RouteTransition.NONE
    assert set(RouteTransition) == {
        RouteTransition.NONE, RouteTransition.FADE, RouteTransition.SLIDE_LEFT,
        RouteTransition.SLIDE_RIGHT, RouteTransition.SLIDE_UP, RouteTransition.SLIDE_DOWN,
    }


def test_motion_direction_only_reverses_back_and_keeps_vertical_and_fade():
    for mode in ("slide_left", "slide_right", "slide_up", "slide_down", "fade", "none"):
        assert motion_direction(mode, "push") == mode
        assert motion_direction(mode, "replace") == mode
        assert motion_direction(mode, "initial") == mode
        assert motion_direction(mode, "") == mode
    assert motion_direction("slide_left", "back") == "slide_right"
    assert motion_direction("slide_right", "back") == "slide_left"
    assert motion_direction("slide_up", "back") == "slide_down"
    assert motion_direction("slide_down", "back") == "slide_up"
    assert motion_direction("fade", "back") == "fade"


def test_router_records_action_and_route_transition_config_across_factories():
    def page():
        return Text("page")
    r = Router(routes=[
        {"path": "/a", "component": page, "transition": "fade"},
        {"path": "/shell", "component": page, "transition": "slide_up", "children": [
            {"path": "x", "component": page, "transition": "slide_right"},
        ]},
        {"path": "/replace", "component": page},
    ], initial="/a")
    assert r.last_action == ""
    assert r.navigate_initial() and r.last_action == "initial"
    assert r.get_current_route().config.transition == "fade"
    assert r.push("/shell/x") and r.last_action == "push"
    assert [record.config.transition for record in r.get_matched_routes()] == ["slide_up", "slide_right"]
    assert r.replace("/replace") and r.last_action == "replace"
    assert r.back() and r.last_action == "back"
    assert r.get_current_route().path == "/a"
    cfg = RouteConfig("/own", page, transition="slide_down")
    r.add_route("/own", page, transition="slide_down")
    assert r._routes["/own"].transition == "slide_down"
    assert cfg.transition == "slide_down"
    # 守卫失败不改动作 / 路由；运行期重复注册同名路由沿用 Router 既有替换语义。
    r2 = Router(routes=[{"path": "/a", "component": page, "transition": "fade"},
                        {"path": "/b", "component": page, "before_enter": lambda a, b: False}], initial="/a")
    r2.navigate_initial()
    assert r2.last_action == "initial"
    assert not r2.push("/b") and r2.last_action == "initial"
    r2.add_route("/a", page, transition="slide_up")
    assert r2._routes["/a"].transition == "slide_up"


def test_default_none_replaces_immediately_without_animation_or_focus_regression(headless_runner):
    router, view, win, runner = _setup(headless_runner, mode=None)
    old = view.current_component
    assert old.name == "a" and view._transition_state is None
    assert view.transition is RouteTransition.NONE
    router.push("/b")
    assert view.current_component.name == "b"
    assert not old._is_mounted and old.unmounted == 1
    assert view._children == [view.current_component]
    assert win.animation_manager.get_active_count() == 0
    runner.pump_frame()
    assert win.renderer.paint_context.texts() == []  # 探针不绘文字，只绘单个矩形
    assert len(win.renderer.paint_context.rects()) >= 1


@pytest.mark.parametrize("action,old_vec,new_vec", [
    ("push", (-1.0, 0.0), (1.0, 0.0)),
    ("back", (1.0, 0.0), (-1.0, 0.0)),
])
def test_slide_left_reverses_on_back_and_uses_view_extent(headless_runner, action, old_vec, new_vec):
    router, view, win, runner = _setup(headless_runner, mode="slide_left")
    old = view.current_component
    if action == "back":
        router.push("/b")
        _settle(win, runner)
        old = view.current_component
        assert router.back()
    else:
        assert router.push("/b")
    state = view._transition_state
    assert state.mode is (RouteTransition.SLIDE_RIGHT if action == "back" else RouteTransition.SLIDE_LEFT)
    assert not state.started and state.old_presence is None
    # 导航后尚未 layout：旧页和当前新页都在真实子列表，但不提前注册动画。
    assert view._children == [old, view.current_component]
    assert old._inert and old._is_mounted and not view.current_component._inert
    assert win.animation_manager.get_active_count() == 0
    runner.pump_frame()
    state = view._transition_state
    assert state.started
    new = view.current_component
    assert (old.width, old.height) == (view.width, view.height)
    assert (new.width, new.height) == (view.width, view.height)
    assert state.old_presence.progress == pytest.approx(1.0)
    assert state.new_presence.progress == pytest.approx(0.0)
    # 启动帧尚未推进：旧页保持静止姿态（进度 1），新页位于入场起点（进度 0）。
    expected_new = (new_vec[0] * view.width, new_vec[1] * view.height)
    assert tuple(state.new_presence.pose[2:4]) == pytest.approx(expected_new)
    ctx = _step(win, runner, 0.04)
    assert old.paint_seen[-1] == 1.0 and new.paint_seen[-1] == 1.0
    # 推进后：旧页沿退出方向平移、新页从反侧向静止位置靠近，从未调换方向。
    old_dx, old_dy = state.old_presence.pose.dx, state.old_presence.pose.dy
    new_dx, new_dy = state.new_presence.pose.dx, state.new_presence.pose.dy
    assert old_dx * old_vec[0] + old_dy * old_vec[1] > 0.0
    assert 0.0 < new_dx * new_vec[0] + new_dy * new_vec[1] < abs(expected_new[0])
    translations = ctx.find_calls("translate")
    assert any(t["dx"] == pytest.approx(old_dx) and t["dy"] == pytest.approx(old_dy) for t in translations)
    assert any(t["dx"] == pytest.approx(new_dx) and t["dy"] == pytest.approx(new_dy) for t in translations)


def test_fade_opposing_opacity_on_live_context_and_restores_graphics_state(headless_runner):
    router, view, win, runner = _setup(headless_runner, mode="fade")
    old = view.current_component
    router.push("/b")
    runner.pump_frame()
    ctx = win.renderer.paint_context
    assert ctx.texts() == []
    test_mid_point = 0.04
    _step(win, runner, test_mid_point)
    state = view._transition_state
    assert state is not None
    op_old, op_new = state.old_presence.pose.opacity, state.new_presence.pose.opacity
    assert 0.0 < op_old < 1.0 and 0.0 < op_new < 1.0
    assert 0.0 < op_new < op_old < 1.0  # 首段：旧页从 1.0 淡出，新页从 0 同步淡入（新页在上）
    assert old.paint_seen[-1] == pytest.approx(op_old)
    assert state.new_component.paint_seen[-1] == pytest.approx(op_new)
    assert ctx.state_stack_depth == 0
    assert [c["opacity"] for c in ctx.find_calls("set_opacity")] == pytest.approx([op_old, op_new])


def test_fade_old_page_fades_out_while_new_page_fades_in_same_duration_overlay(headless_runner):
    """文档契约：旧页淡出、新页淡入同时进行，叠加绘制（新页在上），两端同一时长。"""
    router, view, win, runner = _setup(headless_runner, mode="fade")
    old = view.current_component
    assert router.push("/b")
    runner.pump_frame()
    state = view._transition_state
    assert state is not None and state.started
    new = state.new_component
    old_opacities, new_opacities = [state.old_presence.pose.opacity], [state.new_presence.pose.opacity]
    assert old_opacities == [1.0] and new_opacities == [0.0]
    assert state.old_presence.animation_controller.duration == pytest.approx(
        state.new_presence.animation_controller.duration
    )
    assert state.old_presence.animation_controller.duration == pytest.approx(motion_duration("base"))
    painted_pairs = []
    for _ in range(12):
        ctx = _step(win, runner, 0.02)
        current = view._transition_state
        if current is None:
            break
        pair = [c["opacity"] for c in ctx.find_calls("set_opacity")]
        assert len(pair) == 2  # 两端都在绘制：先旧页、后新页（新页在上）
        painted_pairs.append((pair[0], pair[1]))
        old_opacities.append(current.old_presence.pose.opacity)
        new_opacities.append(current.new_presence.pose.opacity)
        assert old.paint_seen[-1] == pytest.approx(pair[0])
        assert new.paint_seen[-1] == pytest.approx(pair[1])
    assert len(painted_pairs) >= 2
    # 旧页严格递减向 0，新页严格递增向 1；不是旧页静止不透明垫底。
    assert all(b <= a for a, b in zip(old_opacities, old_opacities[1:]))
    assert all(b >= a for a, b in zip(new_opacities, new_opacities[1:]))
    assert old_opacities[-1] < old_opacities[0] and new_opacities[-1] > new_opacities[0]
    mid_old, mid_new = painted_pairs[len(painted_pairs) // 2]
    assert 0.0 < mid_old < 1.0 and 0.0 < mid_new < 1.0
    _settle(win, runner)
    assert view._transition_state is None and view._children == [new]
    assert not old._is_mounted and new._is_mounted
    ctx = _step(win, runner)
    assert ctx.find_calls("set_opacity") == [] and new.paint_seen[-1] == 1.0


@pytest.mark.parametrize("mode", [RouteTransition.FADE, RouteTransition.SLIDE_LEFT, RouteTransition.SLIDE_UP])
def test_route_transition_drives_both_pages_with_same_theme_curve_and_complementary_phase(headless_runner, mode):
    """两端共享主题 easing_default，而不是旧的 leave / enter 两套缓动。"""
    router, view, win, runner = _setup(headless_runner, mode=mode, width=240, height=180)
    old = view.current_component
    assert router.push("/b")
    runner.pump_frame()
    state = view._transition_state
    assert state is not None and state.started
    new = state.new_component
    curve = motion_curve("default")
    horizontal = mode is RouteTransition.SLIDE_LEFT
    for seconds in (0.02, 0.03, 0.04):
        _step(win, runner, seconds)
        linear = state.new_presence.animation_controller.value
        assert 0.0 < linear < 1.0
        eased = curve.transform(linear)
        assert eased != pytest.approx(linear, abs=1e-4)
        assert state.new_presence.progress == pytest.approx(eased)
        assert state.old_presence.progress == pytest.approx(1.0 - eased)
        assert state.old_presence.animation_controller.value == pytest.approx(linear)
        if mode is RouteTransition.FADE:
            assert old.paint_seen[-1] + new.paint_seen[-1] == pytest.approx(1.0)
            assert state.old_presence.pose.opacity == pytest.approx(1.0 - eased)
            assert state.new_presence.pose.opacity == pytest.approx(eased)
        elif horizontal:
            # 前进滑动：旧页已离开的部分与新页尚空出的部分相等，两页在接缝处刚好相邻。
            assert new.paint_bounds() == (0.0, 0.0, view.width, view.height)
            assert old.width + state.old_presence.pose.dx == pytest.approx(state.new_presence.pose.dx)
            assert 0.0 < state.new_presence.pose.dx < view.width
            assert state.old_presence.pose.dx == pytest.approx(-view.width * eased)
            assert state.new_presence.pose.dx == pytest.approx(view.width * (1.0 - eased))
        else:
            assert old.height + state.old_presence.pose.dy == pytest.approx(state.new_presence.pose.dy)
            assert 0.0 < state.new_presence.pose.dy < view.height
            assert state.old_presence.pose.dy == pytest.approx(-view.height * eased)
            assert state.new_presence.pose.dy == pytest.approx(view.height * (1.0 - eased))
    _settle(win, runner)
    assert view._transition_state is None and view._children == [new] and not old._is_mounted


def test_route_transition_reads_theme_easing_default_when_it_starts(headless_runner):
    from tiny_gui.theme import SeedTokens, Theme, theme_manager

    previous = theme_manager.current_theme.name
    try:
        theme_manager.register(Theme(SeedTokens(name="router-curve-check", overrides={
            "duration_base": 0.4,
            "easing_default": "cubic-bezier(0.1, 0.8, 0.2, 1)",
        })))
        theme_manager.set_theme("router-curve-check")
        router, view, win, runner = _setup(headless_runner, mode="slide_left", width=240, height=160)
        router.push("/b")
        runner.pump_frame()
        state = view._transition_state
        assert state is not None and state.started
        _step(win, runner, 0.1)
        # AnimationManager 对单帧 delta 有 1/15 秒防跳帧钳制：0.1 秒只推进 0.0667 秒。
        controller = state.new_presence.animation_controller
        expected = motion_curve("default").transform(controller.value)
        assert 0.0 < controller.value < 0.25 and expected > 0.5  # 快启动曲线，区别于默认的慢启动。
        assert state.old_presence.progress == pytest.approx(1.0 - expected)
        assert state.new_presence.progress == pytest.approx(expected)
        assert state.new_presence.pose.dx == pytest.approx(view.width * (1.0 - expected))
        _settle(win, runner, limit=60)
        assert view._transition_state is None
    finally:
        theme_manager.set_theme(previous)


@pytest.mark.parametrize("mode", [
    RouteTransition.SLIDE_LEFT, RouteTransition.SLIDE_RIGHT,
    RouteTransition.SLIDE_UP, RouteTransition.SLIDE_DOWN,
])
def test_slide_start_frame_skips_incoming_page_paint_while_it_is_fully_outside_view(headless_runner, mode):
    router, view, win, runner = _setup(headless_runner, mode=mode, width=240, height=180)
    old = view.current_component
    old_renders = old.renders
    assert router.push("/b")
    runner.pump_frame()
    state = view._transition_state
    assert state is not None and state.started
    new = state.new_component
    # 新页已挂载、已布局、有有效 paint_bounds，但本帧完全在裁剪区之外，不绘制子树。
    assert new._is_mounted and new.width == pytest.approx(view.width) and new.height == pytest.approx(view.height)
    assert new.paint_bounds() == (0.0, 0.0, new.width, new.height)
    assert new.renders == 0 and old.renders == old_renders + 1
    assert state.old_presence.pose.opacity == 1.0 and state.new_presence.pose.opacity == 1.0
    # 下一帧新页进入可见区域后正常绘制，而非被永久剔除。
    _step(win, runner, 0.04)
    assert new.renders == 1 and new.paint_seen[-1] == 1.0
    assert state.started and view._children == [old, new]
    _settle(win, runner)
    assert view._transition_state is None and view._children == [new] and not old._is_mounted


@pytest.mark.parametrize("mode,old_vec,new_vec", [
    (RouteTransition.SLIDE_RIGHT, (1, 0), (-1, 0)),
    (RouteTransition.SLIDE_UP, (0, -1), (0, 1)),
    (RouteTransition.SLIDE_DOWN, (0, 1), (0, -1)),
])
def test_all_slide_directions_use_their_axis_and_oppose_new(headless_runner, mode, old_vec, new_vec):
    router, view, win, runner = _setup(headless_runner, mode=mode, width=240, height=180)
    old = view.current_component
    initial_size = old.width, old.height
    router.push("/b")
    runner.pump_frame()
    state = view._transition_state
    assert state.mode is mode
    assert state.new_presence.pose.dx == pytest.approx(new_vec[0] * view.width)
    assert state.new_presence.pose.dy == pytest.approx(new_vec[1] * view.height)
    for seconds in (0.03, 0.03):
        ctx = _step(win, runner, seconds)
        assert old.renders >= 1 and state.new_component.renders >= 1
        assert state.old_presence.progress < 1.0 and state.new_presence.progress > 0.0
        assert state.old_presence.pose.opacity == 1.0 and state.new_presence.pose.opacity == 1.0
        assert state.old_presence.progress < 1.0 and state.new_presence.progress > 0.0
        assert (state.old_presence.pose.dx != 0.0 if old_vec[0] else state.old_presence.pose.dy != 0.0)
        # 平移方向与位移量：旧页朝退出方向增加，新页从反侧向静止位置靠近。
        old_pose = state.old_presence.pose
        new_pose = state.new_presence.pose
        incoming = 1.0 - state.new_presence.progress
        if old_vec[0]:
            assert old_pose.dy == new_pose.dy == 0.0
            assert old_pose.dx * old_vec[0] > 0.0
            # 新页初始在反侧（new_vec 期望位置），朝静止位置回正；v 应为 0。
            assert new_pose.dx == pytest.approx(new_vec[0] * view.width * incoming, rel=1e-2)
        else:
            assert old_pose.dx == new_pose.dx == 0.0
            assert old_pose.dy * old_vec[1] > 0.0
            assert new_pose.dy == pytest.approx(new_vec[1] * view.height * incoming, rel=1e-2)
        assert ctx.state_stack_depth == 0
    # 原布局矩形/偏移保持到结束，布局次数只在开始过渡时增加，绘制才推进姿态。
    settled_layouts = old.layouts, state.new_component.layouts
    ctx = _step(win, runner, 0.03)
    assert (old.layouts, state.new_component.layouts) == settled_layouts
    # 平移 clip 结束后无残留、无平移；在结束时正常卸载旧页。
    _settle(win, runner)
    assert view._transition_state is None and view.current_component is state.new_component
    assert not old._is_mounted and old.unmounted == 1
    assert (old.x, old.y, old.offset_x, old.offset_y) == (0, 0, 0, 0)
    assert (old.width, old.height) == initial_size
    assert view._allows_subtree_culling is True
    assert win.renderer.paint_context.state_stack_depth == 0


def test_transition_uses_clip_around_both_pages_and_restores_it(headless_runner):
    router, view, win, runner = _setup(headless_runner, mode="slide_left", width=240, height=160)
    router.push("/b")
    runner.pump_frame()
    ctx = _step(win, runner)
    clips = ctx.find_calls("clip_rect")
    assert any(c["x"] == 0.0 and c["y"] == 0.0 and c["w"] == view.width and c["h"] == view.height for c in clips)
    assert ctx.clip_stack_depth == 0
    assert ctx.method_count("save_clip") >= 1 and ctx.method_count("restore_clip") >= 1
    # 在滑动过程中，旧页与新页都被同一个视图矩形裁剪。
    assert [c["method"] for c in ctx.calls].count("clip_rect") >= 1
    assert ctx.state_stack_depth == 0
    _settle(win, runner)
    ctx = _step(win, runner)
    assert ctx.method_count("clip_rect") == 0 and ctx.method_count("save_clip") == 0


def test_paint_bounds_cover_both_sliding_pages_and_stop_claiming_subtree_culling(headless_runner):
    router, view, win, runner = _setup(headless_runner, mode="slide_left", width=240, height=160)
    assert view.paint_bounds() == (0.0, 0.0, view.width, view.height)
    assert view._allows_subtree_culling is True
    router.push("/b")
    runner.pump_frame()
    bounds = view.paint_bounds()
    # 启动帧：旧页占满视图，新页完全在裁剪外，不把脏区扩到视图之外。
    state = view._transition_state
    assert state is not None and state.started
    assert bounds == pytest.approx((0.0, 0.0, view.width, view.height))
    assert view._allows_subtree_culling is False
    # 中途：两个位移后的可见区域都被覆盖，并集始终留在视图裁剪框内。
    _step(win, runner, 0.05)
    old_pose, new_pose = state.old_presence.pose, state.new_presence.pose
    bx, by, bw, bh = view.paint_bounds()
    assert bx == pytest.approx(max(0.0, old_pose.dx))
    assert by == 0.0
    assert bx + bw == pytest.approx(min(view.width, new_pose.dx + view.width))
    assert bh == pytest.approx(view.height)
    assert 0.0 <= bx < bx + bw <= view.width
    # 落位后恢复布局边界。
    _settle(win, runner)
    assert view._allows_subtree_culling is True
    assert view.paint_bounds() == (0.0, 0.0, view.width, view.height)


def test_per_frame_transition_repaints_base_only_without_layout_requests(headless_runner):
    renderer = LayeredHeadlessRenderer(width=320, height=240)
    r = Router(routes=[{"path": "/a", "component": lambda: _Page("a")},
                       {"path": "/b", "component": lambda: _Page("b")}], initial="/a")
    view = RouterView(transition="slide_left")
    win = Window(title="layered-transition", width=320, height=240, router=r, child=view, renderer=renderer)
    runner = headless_runner(win)
    runner.pump_frame()
    old = view.current_component
    layout_calls = []
    original_layout = old.layout

    def layout_counter(constraints):
        layout_calls.append(constraints)
        return original_layout(constraints)

    old.layout = layout_counter  # type: ignore[method-assign]
    renderer.reset_recording()
    r.push("/b")
    assert renderer.frames == []
    runner.pump_frame()  # 过渡启动的结构性一帧：新页挂载 + 布局
    state = view._transition_state
    assert state is not None and state.started
    assert old.layout is layout_counter
    assert len(layout_calls) == 0, "旧页不应在过渡启动时重新 layout"
    new = state.new_component
    layouts = old.layouts, new.layouts
    renderer.reset_recording()
    for _ in range(3):
        _step(win, runner, 0.05)
        assert renderer.frames and all(frame == [BASE_LAYER] for frame in renderer.frames)
        assert set(renderer.dirty_marks) <= {(win.hwnd, BASE_LAYER, None)}
        assert renderer.all_dirty_calls == 0
        assert (old.layouts, new.layouts) == layouts
        assert win._needs_layout is False and not win._layout_dirty_tokens
    # 自然结束帧也只需重绘，清理旧页不能请求布局。
    _step(win, runner, 0.2)
    assert view._transition_state is None
    assert renderer.frames and all(frame == [BASE_LAYER] for frame in renderer.frames)
    assert not win._needs_layout and not win._layout_dirty_tokens
    assert renderer.all_dirty_calls == 0


def test_theme_duration_change_applies_to_next_transition_and_zero_duration_is_sync(headless_runner):
    from tiny_gui.theme import SeedTokens, Theme, theme_manager

    previous = theme_manager.current_theme.name
    try:
        router, view, win, runner = _setup(headless_runner, mode="slide_left")
        base = motion_duration("base")
        names = ["navigation-transition-duration", "navigation-transition-zero"]
        theme_manager.register(Theme(SeedTokens(name=names[0], overrides={"duration_base": 0.48})))
        theme_manager.set_theme(names[0])
        router.push("/b")
        assert win.animation_manager.get_active_count() == 0
        runner.pump_frame()
        state = view._transition_state
        assert state is not None and state.started
        assert state.old_presence.animation_controller.duration == pytest.approx(0.48)
        assert state.new_presence.animation_controller.duration == pytest.approx(0.48)
        assert state.old_presence.animation_controller.duration != pytest.approx(base)
        # 这次过渡已经启动，不读取新主题来偷换 controller 的时长。
        _settle(win, runner, limit=60)
        # default duration 0.2：48 个左右 0.067 的帧才够；用足够小步长避免超过上限。
        assert view._transition_state is None
        theme_manager.register(Theme(SeedTokens(name=names[1], overrides={"duration_base": 0.0})))
        theme_manager.set_theme(names[1])
        old = view.current_component
        router.push("/a")
        assert view.current_component is not old and not old._is_mounted
        assert view._transition_state is None and win.animation_manager.get_active_count() == 0
        runner.pump_frame()
        assert view._children == [view.current_component]
    finally:
        theme_manager.set_theme(previous)


@pytest.mark.parametrize("tier", ["reduced", "off"])
def test_reduced_or_off_motion_replaces_synchronously_without_registering(headless_runner, tier):
    set_motion_tier(tier)
    router, view, win, runner = _setup(headless_runner, mode="slide_left")
    old = view.current_component
    router.push("/b")
    assert view._transition_state is None
    assert view.current_component.name == "b" and view._children == [view.current_component]
    assert not old._is_mounted and old.unmounted == 1
    assert win.animation_manager.get_active_count() == 0
    runner.pump_frame()
    assert win.animation_manager.get_active_count() == 0
    assert win.renderer.paint_context.state_stack_depth == 0


def test_switching_to_reduced_finishes_running_transition_at_final_pose(headless_runner):
    from tiny_gui.ui.motion import MotionTier

    router, view, win, runner = _setup(headless_runner, mode="slide_left")
    old = view.current_component
    router.push("/b")
    runner.pump_frame()
    new = view.current_component
    _step(win, runner, 0.04)
    assert win.animation_manager.get_active_count() == 2
    set_motion_tier(MotionTier.REDUCED)
    assert view._transition_state is None
    assert not old._is_mounted and new._is_mounted
    assert view._children == [new]
    assert win.animation_manager.get_active_count() == 0
    assert old._inert is False and view._allows_subtree_culling is True
    ctx = _step(win, runner)
    assert ctx.find_calls("set_opacity") == [] and ctx.find_calls("clip_rect") == []
    assert new.paint_seen[-1] == 1.0
    assert old.unmounted == 1


def test_user_route_override_enum_inherit_and_invalid_fallback(headless_runner):
    pages = [
        ("/a", lambda: _Page("a")),
        ("/b", lambda: _Page("b"), {"transition": "slide_up"}),
        ("/c", lambda: _Page("c"), {"transition": "none"}),
        ("/d", lambda: _Page("d"), {"transition": "fade"}),
        ("/e", lambda: _Page("e"), {"transition": "bogus"}),
        ("/f", lambda: _Page("f")),
    ]
    router, view, win, runner = _setup(headless_runner, mode="slide_left", pages=pages)
    first = view.current_component
    assert view._transition_state is None and first.name == "a"
    # 继承视图设置。
    router.push("/b")  # 路由覆盖为纵向
    runner.pump_frame()
    assert view._transition_state.mode is RouteTransition.SLIDE_UP
    _settle(win, runner)
    # 显式 none 可在视图有过渡时关闭此路由动画。
    old = view.current_component
    router.push("/c")
    assert view.current_component.name == "c" and view._transition_state is None
    assert not old._is_mounted
    runner.pump_frame()
    router.push("/d")
    runner.pump_frame()
    assert view._transition_state.mode is RouteTransition.FADE
    _settle(win, runner)
    # 非法配置回退视图设置而不是让导航失效。
    router.push("/e")
    runner.pump_frame()
    assert view.current_component.name == "e"
    assert view._transition_state.mode is RouteTransition.SLIDE_LEFT
    _settle(win, runner)
    # 运行时替换默认设置影响下一条未配置的路由。
    view.transition = "slide-right"
    router.push("/f")
    runner.pump_frame()
    assert view._transition_state.mode is RouteTransition.SLIDE_RIGHT
    _settle(win, runner)
    assert view.current_component.name == "f"


def test_back_reverses_vertical_slide_and_replace_keeps_declared_direction(headless_runner):
    router, view, win, runner = _setup(headless_runner, mode="slide_up")
    assert router.push("/b")
    runner.pump_frame()
    assert view._transition_state.mode is RouteTransition.SLIDE_UP
    _settle(win, runner)
    assert router.back()
    runner.pump_frame()
    state = view._transition_state
    assert state.mode is RouteTransition.SLIDE_DOWN
    assert state.new_presence.pose.dy == -view.height
    ctx = _step(win, runner, 0.04)
    assert state.old_presence.pose.dy > 0.0
    assert any(t["dy"] == pytest.approx(state.old_presence.pose.dy) for t in ctx.find_calls("translate"))
    _settle(win, runner)
    assert router.replace("/b") and router.last_action == "replace"
    runner.pump_frame()
    assert view._transition_state.mode is RouteTransition.SLIDE_UP
    _settle(win, runner)


def test_interruption_finalizes_leaving_page_immediately_and_stale_callback_cannot_remove_new(headless_runner):
    router, view, win, runner = _setup(headless_runner, mode="slide_left")
    a = view.current_component
    router.push("/b")
    runner.pump_frame()
    state1 = view._transition_state
    b = state1.new_component
    old_c1 = state1.old_presence.animation_controller
    _step(win, runner, 0.04)
    assert a._is_mounted and state1.started
    router.push("/a")  # 离开的 a 立即卸载；仍在退场的 b 成为新的旧页。
    assert not a._is_mounted and a.unmounted == 1
    assert not old_c1.is_animation_active()
    assert b._is_mounted and b._inert
    state2 = view._transition_state
    assert state2 is not state1 and state1.old_presence is not None
    assert state2.new_component is view.current_component and state2.new_component is not b
    # 即使误触此前退场回调，也不能摘除当前状态里的新页 b。
    old1 = state1.old_component
    old1._inert = True
    view._on_route_leave_done(state1)
    assert view._transition_state is state2
    assert state2 is not None and b._is_mounted and view.current_component is state2.new_component
    runner.pump_frame()
    assert view._transition_state is state2 and state2.started
    assert state2.old_component is b
    _settle(win, runner)
    assert view._transition_state is None
    assert not b._is_mounted and b.unmounted == 1
    assert view._children == [state2.new_component]
    assert win.animation_manager.get_active_count() == 0
    assert a.unmounted == 1 and b.unmounted == 1


def test_navigation_during_first_pending_transition_cancels_it_cleanly(headless_runner):
    router, view, win, runner = _setup(headless_runner, mode="fade")
    a = view.current_component
    router.push("/b")
    b = view.current_component
    assert view._transition_state is not None and not view._transition_state.started
    router.push("/a")
    # a 重新实例化；在途的 b 仍挂载且 inert，由旧回调在后续帧安全收尾。
    assert not a._is_mounted and b._inert and view._children == [b, view.current_component]
    runner.pump_frame()
    assert view._transition_state is not None and view._transition_state.started
    _settle(win, runner)
    assert view._transition_state is None and len(view._children) == 1
    assert view.current_component._is_mounted and not view.current_component._inert
    assert not b._is_mounted and b.unmounted == 1


def test_unmount_and_remount_clear_transition_controllers_and_callbacks(headless_runner):
    router, view, win, runner = _setup(headless_runner, mode="slide_left")
    old = view.current_component
    router.push("/b")
    runner.pump_frame()
    state = view._transition_state
    assert state is not None and win.animation_manager.get_active_count() == 2
    ctrl1, ctrl2 = state.old_presence.animation_controller, state.new_presence.animation_controller
    view.unmount()
    # 视图卸载后，在途两端页面与 controller 一并收尾，不能留下 orphan。
    assert view._transition_state is None
    assert win.animation_manager.get_active_count() == 0
    assert not ctrl1.is_animation_active() and not ctrl2.is_animation_active()
    assert not old._is_mounted and old._inert is False
    assert view._allows_subtree_culling is True
    view.unmount()
    assert view._transition_state is None
    assert all(cb is not view._on_router_navigate for cb in router._on_navigate_callbacks)


def test_nested_child_only_routes_keep_shell_instance_and_animate_inner_only(headless_runner):
    class Shell(Component):
        def __init__(self, **kwargs):
            self.child = RouterView(transition="slide_left")
            self.toolbar = Button(text="toolbar")
            super().__init__(**kwargs)
            self.add_child(self.toolbar)
            self.add_child(self.child)
            self.layouts = 0

        def layout(self, constraints):
            self.layouts += 1
            self.width, self.height = constraints.constrain(240, 160)
            for child in (self.toolbar, self.child):
                w, h = child.layout(constraints)
                child.set_bounds_internal(0, 0, w, h)
            return (self.width, self.height)

        def render(self, context):
            context.draw_rectangle(Rect(0.0, 0.0, self.width, self.height), fill_color=None)
            for child in (self.toolbar, self.child):
                child.paint(context)

    router = Router(initial="/shell/a")
    router.add_route("/shell", Shell, transition="fade", children=[
        {"path": "a", "component": lambda: _Page("inner-a")},
        {"path": "b", "component": lambda: _Page("inner-b")},
    ])
    router.add_route("/other", lambda: _Page("other"))
    view = RouterView(transition="fade")
    win = Window(child=view, router=router, width=240, height=160)
    runner = headless_runner(win)
    runner.pump_frame()
    shell = view.current_component
    inner = shell.child
    a = inner.current_component
    layouts = shell.layouts
    assert view._transition_state is None and inner._transition_state is None
    # 仅子页改变：外壳实例仍同一个，父视图不重播 fade，不请求外壳重排。
    router.push("/shell/b")
    assert view.current_component is shell and view._transition_state is None
    b = inner.current_component
    assert b.name == "inner-b" and b is not a and shell.layouts == layouts
    assert inner._transition_state is not None and not inner._transition_state.started
    # 同步布局一遍（内层 view 的 layout 之前未发生；当前帧负责首次布局）。
    view.layout(BoxConstraints.tight(240, 160))
    runner.pump_frame()
    state = inner._transition_state
    assert state is not None and state.started and state.mode is RouteTransition.SLIDE_LEFT
    assert state.old_component is a and state.new_component is b
    assert shell.layouts > layouts and view.current_component is shell
    assert view._transition_state is None and a._inert
    assert win.animation_manager.get_active_count() == 2
    # 内层过渡的退出 / 进入独立绘制，父工具栏不受影响。
    # 内层页按外壳 240px 宽度平移；探针自身仅 100px，旧按 100px 平移或剔除会错位。
    # 启动帧已推进极小的实际 delta，新页已进入视口少许，也会被绘制。
    dx = state.new_presence.pose.dx
    assert 0.0 < 240.0 - dx < 1.0
    ctx = _step(win, runner, 0.04)
    assert a.renders > 0 and b.renders > 0 and a._inert and not b._inert
    assert ctx.state_stack_depth == 0 and ctx.clip_stack_depth == 0
    clip = ctx.find_calls("clip_rect")[-1]
    assert (clip["w"], clip["h"]) == (pytest.approx(240.0), pytest.approx(160.0))
    _settle(win, runner)
    assert inner._transition_state is None and inner.current_component is b and not a._is_mounted
    # 父级整体切换仍播放外层 fade，并把旧外壳连同内页一起真正卸载。
    router.push("/other")
    runner.pump_frame()
    assert view._transition_state.mode is RouteTransition.FADE
    assert view.current_component.name == "other" and shell._inert
    _settle(win, runner)
    assert view._transition_state is None and not shell._is_mounted and not b._is_mounted
    assert all(cb is not view._on_router_navigate and cb is not inner._on_router_navigate for cb in router._on_navigate_callbacks)


def test_parent_change_immediately_finishes_descendant_transition(headless_runner):
    class Shell(Component):
        def __init__(self, **kwargs):
            self.child = RouterView(transition="slide_up")
            super().__init__(**kwargs)
            self.add_child(self.child)

        def layout(self, constraints):
            self.width, self.height = constraints.constrain(240, 160)
            child_w, child_h = self.child.layout(constraints)
            self.child.set_bounds_internal(0, 0, child_w, child_h)
            return (self.width, self.height)

        def render(self, context):
            self.child.paint(context)

    router = Router(initial="/s/a")
    router.add_route("/s", Shell, children=[
        {"path": "a", "component": lambda: _Page("inner-a")},
        {"path": "b", "component": lambda: _Page("inner-b")},
    ])
    router.add_route("/other", lambda: _Page("other"))
    view = RouterView(transition="fade")
    win = Window(child=view, router=router, width=240, height=160)
    runner = headless_runner(win)
    runner.pump_frame()
    shell = view.current_component
    inner = shell.child
    router.push("/s/b")
    runner.pump_frame()
    a = inner._transition_state.old_component
    assert win.animation_manager.get_active_count() == 2
    router.push("/other")
    assert inner._transition_state is None and not a._is_mounted
    assert inner._allows_subtree_culling is True
    runner.pump_frame()
    assert view._transition_state is not None and view._transition_state.mode is RouteTransition.FADE
    # 只有外层的一对 controller 在活跃；旧内页不会在外壳退场时继续动画。
    assert win.animation_manager.get_active_count() == 2
    _settle(win, runner)
    assert view._transition_state is None and not shell._is_mounted and not a._is_mounted
    assert win.animation_manager.get_active_count() == 0


def test_sliding_new_page_hit_area_follows_paint_and_local_coordinates_stay_accurate(headless_runner):
    events = []
    holder = {}

    def build_page(name, callback):
        def factory():
            b = Button(text=name, on_click=lambda e: events.append((name, e.local_x, e.local_y)), on_mouse_down=callback)
            holder[name] = b
            return Column(children=[b])
        return factory

    downs = []
    router = Router(routes=[{"path": "/a", "component": build_page("a", lambda e: downs.append(("a", e.local_x, e.local_y)))},
                            {"path": "/b", "component": build_page("b", lambda e: downs.append(("b", e.local_x, e.local_y)))}], initial="/a")
    view = RouterView(transition="slide_left")
    win = Window(child=view, router=router, width=240, height=160)
    runner = headless_runner(win)
    runner.pump_frame()
    runner.pump_frame()
    a = holder["a"]
    router.push("/b")
    b = holder["b"]
    runner.pump_frame()
    state = view._transition_state
    assert state is not None
    for _ in range(2):
        _step(win, runner, 0.03)
    dx = state.new_presence.pose.dx
    assert 0.0 < dx < view.width and dx != int(dx)
    # b 的视觉左边界为 dx；在裁切窗口里只命中其可见部分，且局部坐标是还原后的。
    assert win.find_component_at(max(0.0, dx) + 3.0, 10.0) is b
    assert win.find_component_at(0.0, 10.0) is not b and win.find_component_at(0.0, 10.0) is not a
    events.clear()
    downs.clear()
    x = int(math.ceil(dx)) + 4
    runner.move_mouse(x, 10)
    runner.click(x, 10)
    assert events and events[0][0] == "b"
    local_x = events[0][1]
    assert local_x == pytest.approx(x - dx, abs=1.0)
    assert downs == [("b", local_x, 10.0)]
    assert events[0][2] == 10.0
    # 在旧页原本的坐标上没有可点击热区，真实命中不穿透到旧页。
    assert win.focus_manager.get_focused() is not a
    # 旧页没有任何输入回调。
    assert all(name == "b" for name, _x, _y in events)


def test_outgoing_page_clears_focus_capture_hover_and_pending_click_before_new_layout(headless_runner):
    events = []
    holder = {}

    def build(name):
        def factory():
            def callback(kind):
                def handler(event):
                    events.append((kind, name, event.local_x, event.local_y))
                return handler
            field = Button(text=name, on_key_down=callback("key"), on_mouse_down=callback("down"),
                           on_mouse_up=callback("up"), on_click=callback("click"), on_mouse_move=callback("move"))
            holder[name] = field
            return Column(children=[field])
        return factory

    router = Router(routes=[{"path": "/a", "component": build("a")}, {"path": "/b", "component": build("b")}], initial="/a")
    view = RouterView(transition="slide_left")
    win = Window(child=view, router=router, width=240, height=160)
    runner = headless_runner(win)
    runner.pump_frame()
    runner.pump_frame()
    a = holder["a"]
    a.on_mouse_enter = lambda e: events.append(("enter", "a", e.local_x, e.local_y))
    a.on_mouse_leave = lambda e: events.append(("leave", "a", e.local_x, e.local_y))
    win.focus_manager.request_focus(a)
    win.focus_manager.request_mouse_capture(a)
    runner.move_mouse(10, 10)
    runner.dispatch_mouse(EventType.MOUSE_DOWN, 10, 10)
    events.clear()
    router.push("/b")
    assert a.parent._inert and a.parent._is_mounted
    # 焦点原先在旧页时按 F-INFRA-11 移交到新页，不留在悬空组件上。
    assert win.focus_manager.get_focused() is holder["b"]
    assert win.focus_manager.get_mouse_capture() is None
    assert win._click_synthesizer._mouse_down_targets.get("left") is None
    assert win._dispatcher.last_component is None
    # 已收到旧页 LEAVE；新页是鼠标真正按下前不强制让输入穿透到它，至少不能命中旧页。
    assert win.find_component_at(10, 10) is not a
    events.clear()
    runner.move_mouse(5, 10)
    runner.dispatch_mouse(EventType.MOUSE_UP, 5, 10)
    runner.press_key(65)
    assert all(name != "a" for _kind, name, _x, _y in events)
    assert win.find_component_at(10, 10) is not a


def test_tab_order_and_keyboard_ignore_outgoing_page(headless_runner):
    holder = {}

    def build(name, events):
        def factory():
            first = Button(text=name + "1", on_key_down=lambda e: events.append((name, "1")))
            second = Button(text=name + "2", on_key_down=lambda e: events.append((name, "2")))
            holder[name] = first
            return Column(children=[first, second])
        return factory

    events = []
    router = Router(routes=[{"path": "/a", "component": build("a", events)}, {"path": "/b", "component": build("b", events)}], initial="/a")
    view = RouterView(transition="fade")
    win = Window(child=view, router=router, width=240, height=160)
    runner = headless_runner(win)
    runner.pump_frame()
    runner.pump_frame()
    a1 = holder["a"]
    win.focus_manager.request_focus(a1)
    router.push("/b")
    b1 = holder["b"]
    # 焦点迁移到新页首个可聚焦项，Tab 顺序中完全不列旧页控件。
    assert win.focus_manager.get_focused() is b1
    order = win.focus_manager.focus_order()
    assert a1 not in order and b1 in order
    assert all(widget is not a1 and getattr(widget, "text", "") != "a2" for widget in order)
    events.clear()
    runner.press_key(65)
    assert [name for name, _ in events] == ["b"]
    # 即使程序性强行请求旧页焦点也被拒绝；退场中新页本身仍可操作。
    win.focus_manager.request_focus(a1)
    assert win.focus_manager.get_focused() is b1
    runner.pump_frame()
    _step(win, runner, 0.03)
    win.focus_manager.request_focus(b1)
    events.clear()
    runner.press_key(67)
    assert events and all(name == "b" for name, _ in events)
    assert all(name == "b" for name, _ in events)
    _settle(win, runner)
    assert win.focus_manager.focus_order() == [b1] + [widget for widget in order if widget is not b1]


def test_page_owned_overlays_are_withdrawn_on_leave_and_disposed_without_leaks(headless_runner):
    holder = {}

    class HostPage(Component):
        def __init__(self, name, **kwargs):
            super().__init__(**kwargs)
            self.name = name
            self.declared = Overlay(child=Text(name + "-tip"), layer="tooltip")
            self.add_child(Text(name + "-body"))
            self.add_child(self.declared)
            holder[name] = self

        def layout(self, constraints):
            self.width, self.height = constraints.constrain(200, 120)
            for child in self._children:
                w, h = child.layout(BoxConstraints(max_width=180, max_height=100))
                child.set_bounds_internal(0, 0, w, h)
            return (self.width, self.height)

        def render(self, context):
            context.draw_rectangle(Rect(0.0, 0.0, self.width, self.height), fill_color=None)
            for child in self._children:
                child.paint(context)

    router = Router(routes=[{"path": "/a", "component": lambda: HostPage("a")}, {"path": "/b", "component": lambda: HostPage("b")}], initial="/a")
    view = RouterView(transition="fade")
    win = Window(child=view, router=router, width=240, height=160)
    runner = headless_runner(win)
    runner.pump_frame()
    a = holder["a"]
    declared = a.declared._overlay_child
    command = Container(width=12, height=12)
    command_handle = win.show_overlay(command, layer="popover", owner=a)
    assert win.overlay_host.contains(declared) and win.overlay_host.contains(command)
    router.push("/b")
    assert not win.overlay_host.contains(declared) and not win.overlay_host.contains(command)
    assert command._overlay_disposed and not command._is_mounted
    # 旧页仍挂载到退场结束；其声明式包装器尚未卸载，但浮层已经撤下。
    assert a._is_mounted and a.declared._is_mounted and not declared.visible
    assert not win.overlay_host.contains(declared)
    b = holder["b"]
    assert b._is_mounted and win.overlay_host.contains(b.declared._overlay_child)
    runner.pump_frame()
    _step(win, runner, 0.04)
    assert a._is_mounted and a.declared._is_mounted
    texts = win.renderer.paint_context.texts()
    assert "a-body" in texts and "b-body" in texts
    assert "a-tip" not in texts and "b-tip" in texts  # overlay 宿主不叠在过渡页上
    _settle(win, runner)
    assert view._transition_state is None
    assert not a._is_mounted and not a.declared._is_mounted and not declared._is_mounted
    assert not win.overlay_host.contains(declared) and not win.overlay_host.contains(command)
    assert win.overlay_host._entry_count == 1  # 只有新页自己的声明式 tooltip
    assert win.overlay_host.contains(b.declared._overlay_child)
    assert command_handle.is_open is False


def test_old_page_is_still_mounted_visible_and_drawn_while_leaving(headless_runner):
    router, view, win, runner = _setup(headless_runner, mode="fade")
    old = view.current_component
    new = None
    router.push("/b")
    new = view.current_component
    assert old.visible and old._is_mounted and old._inert
    assert new.visible and new._is_mounted and not new._inert
    runner.pump_frame()
    renders_before = old.renders, new.renders
    _step(win, runner, 0.03)
    assert old.renders == renders_before[0] + 1 and new.renders == renders_before[1] + 1
    assert old in view._children and new in view._children
    _settle(win, runner)
    assert old.renders == new.renders - 1 if False else old.renders >= renders_before[0] + 1
    assert view._children == [new] and old.renders > renders_before[0]
    assert old.unmounted == 1 and old._inert is False


def test_router_view_all_children_never_duplicates_current_or_marks_leaving_page_virtual(headless_runner):
    router, view, win, runner = _setup(headless_runner, mode="slide_left")
    old = view.current_component
    assert view.virtual_children == [old]
    assert view.all_children == [old]
    router.push("/b")
    new = view.current_component
    # 旧页保留在真实子列表里；虚拟只读属性仍只指向当前页，不倒灌旧页。
    assert view._children == [old, new]
    assert view.all_children == [old, new]
    assert view.virtual_children == [new]
    runner.pump_frame()
    assert view._children == [old, new]
