"""表单状态过渡动效（动画审计批次 1-A：Input / Switch / Checkbox / Radio）。

覆盖审计 docs/AUDIT_animation_2026-11-29.md §2.2 / §5 批次 1 的表单动效：
- Input：hover / focus / error 边框色过渡 + focus 外发光（antd activeShadow）
- Switch：thumb 平移 0.2s ease-in-out + 轨道色过渡 + loading 复用 Spin
- Checkbox：勾选 mark scale（0.1s delay + 0.1s ease-in-back）+ 框底色 0.3s
- Radio：dot scale 0.3s ease-in-out-circ + 边框 0.2s

红线断言：
- 动画帧只 request_repaint()，绝不 request_layout()（AGENTS §8.7）；
- 动效关闭（``set_motion_tier("off")``）/ 无窗口时直接跳终值、不注册动画；
- 绘制期外扩（Input 光晕）必须重写 paint_bounds()，且不得扩大命中区域。
"""

from unittest.mock import MagicMock

import pytest

from lyncui.platform.headless.context import HeadlessGraphicsContext
from lyncui.theme import theme_manager
from lyncui.ui import (
    Checkbox,
    CheckboxGroup,
    Input,
    Radio,
    RadioGroup,
    Spin,
    Switch,
    Window,
)
from lyncui.ui._component_tokens import surface_colors
from lyncui.ui.motion import reset_motion_state, set_motion_tier


@pytest.fixture(autouse=True)
def _clean_motion_state():
    """每个用例前后清理动效策略全局状态，避免测试间泄漏。"""
    previous_theme = theme_manager.current_theme.name
    reset_motion_state()
    yield
    reset_motion_state()
    theme_manager.set_theme(previous_theme)


@pytest.fixture
def mount(headless_runner):
    """把组件挂到 headless Window 并完成首帧布局/绘制。"""

    def _mount(*children):
        win = Window(width=480, height=240, children=list(children))
        runner = headless_runner(win)
        runner.pump_frame()
        return win, runner

    return _mount


def _advance(win, seconds: float) -> None:
    """按 60fps 手动推进窗口动画管理器（确定性的帧驱动，不依赖真实帧时钟）。"""
    for _ in range(max(1, int(round(seconds * 60)))):
        win.animation_manager._process_frame(1.0 / 60.0)


def _render(component):
    """用 headless 绘制上下文独立渲染组件（局部坐标，便于断言颜色/几何）。"""
    ctx = HeadlessGraphicsContext()
    component.render(ctx)
    return ctx


def _main_rect_call(ctx, component):
    """取组件自身布局矩形（0,0,w,h）对应的 draw_rectangle 记录。"""
    return next(
        call
        for call in ctx.find_calls("draw_rectangle")
        if call["rect"].x == 0
        and call["rect"].y == 0
        and call["rect"].width == component.width
        and call["rect"].height == component.height
    )


def _input_border(component):
    return _main_rect_call(_render(component), component)["border"]


# ==================== Input：边框色过渡 + focus 外发光 ====================


class TestInputStateMotion:
    def test_focus_transition_repaints_each_frame_without_layout(self, mount):
        inp = Input()
        win, _ = mount(inp)
        inp.request_repaint = MagicMock()
        inp.request_layout = MagicMock()

        inp.set_focus(True)  # 公开 API：经 FocusManager 派发 FOCUS_IN
        assert inp.focused is True
        assert win.animation_manager.has_active_animations() is True
        win.animation_manager._process_frame(1.0 / 60.0)
        assert inp.request_repaint.call_count >= 1
        assert 0.0 < inp._focus_progress.value < 1.0

        _advance(win, 0.4)
        assert inp._focus_progress.value == pytest.approx(1.0)
        assert win.animation_manager.has_active_animations() is False
        inp.request_layout.assert_not_called()

    def test_border_color_interpolates_from_border_to_primary(self, mount):
        inp = Input()
        win, _ = mount(inp)
        theme = theme_manager.current_theme
        assert _input_border(inp) == theme.border

        inp.focused = True
        _advance(win, 2.0 / 60.0)
        mid = _input_border(inp)
        assert mid != theme.border and mid != theme.primary

        _advance(win, 0.4)
        assert _input_border(inp) == theme.primary

    def test_hover_border_uses_border_hover_token(self, mount):
        inp = Input()
        win, _ = mount(inp)
        theme = theme_manager.current_theme
        inp._handle_mouse_enter(None)
        _advance(win, 0.4)
        assert _input_border(inp) == surface_colors(theme).border_hover

    def test_focus_glow_ring_expands_and_fades_with_progress(self, mount):
        inp = Input()
        win, _ = mount(inp)
        inp.focused = True
        _advance(win, 2.0 / 60.0)
        ring = _render(inp).find_calls("draw_rectangle")[0]
        assert -2.0 < ring["rect"].x < 0.0
        assert 0 < ring["fill"].a < 26

        _advance(win, 0.4)
        ring = _render(inp).find_calls("draw_rectangle")[0]
        assert ring["rect"].x == pytest.approx(-2.0)
        assert ring["rect"].width == pytest.approx(inp.width + 4.0)
        assert ring["fill"].a == 26
        # 静止帧主矩形仍在布局矩形内（外扩只发生在绘制期）
        main = _main_rect_call(_render(inp), inp)
        assert main["rect"].x == 0 and main["rect"].width == inp.width

    def test_paint_bounds_expanded_but_hit_area_unchanged(self, mount):
        inp = Input()
        win, _ = mount(inp)
        inp.focused = True
        _advance(win, 0.4)
        assert inp.paint_bounds() == pytest.approx((-2.0, -2.0, inp.width + 4.0, inp.height + 4.0))
        # 命中守卫仍按布局矩形：外扩 2px 处不可命中
        assert inp.find_component_at(inp.width + 1.0, 2.0) is None
        assert inp.find_component_at(inp.width - 1.0, 2.0) is inp

    def test_error_status_uses_error_tokens_for_border_and_glow(self, mount):
        inp = Input(status="error")
        win, _ = mount(inp)
        theme = theme_manager.current_theme
        assert _input_border(inp) == theme.error

        inp.focused = True
        _advance(win, 0.4)
        assert _input_border(inp) == theme.error_hover
        ring = _render(inp).find_calls("draw_rectangle")[0]
        assert ring["fill"].to_rgb() == theme.error.to_rgb()
        assert ring["fill"].a == 26

    def test_borderless_variant_draws_no_glow(self, mount):
        inp = Input(variant="borderless")
        win, _ = mount(inp)
        inp.focused = True
        _advance(win, 0.4)
        calls = _render(inp).find_calls("draw_rectangle")
        assert calls[0]["rect"].x == 0
        assert calls[0]["border_width"] == 0

    def test_blur_reverses_from_current_progress(self, mount):
        inp = Input()
        win, _ = mount(inp)
        inp.set_focus(True)
        _advance(win, 4.0 / 60.0)
        mid = inp._focus_progress.value
        assert 0.0 < mid < 1.0

        inp.set_focus(False)
        _advance(win, 1.0 / 60.0)
        assert 0.0 < inp._focus_progress.value < mid
        _advance(win, 0.4)
        assert inp._focus_progress.value == 0.0

    def test_motion_off_jumps_to_end_without_registration(self, mount):
        set_motion_tier("off")
        inp = Input()
        win, _ = mount(inp)
        inp.focused = True
        assert inp._focus_progress.value == 1.0
        assert win.animation_manager.has_active_animations() is False
        assert _input_border(inp) == theme_manager.current_theme.primary
        ring = _render(inp).find_calls("draw_rectangle")[0]
        assert ring["fill"].a == 26

    def test_unmounted_component_snaps(self):
        inp = Input()
        inp.focused = True
        assert inp._focus_progress.value == 1.0
        assert inp._focus_progress.is_animating is False


# ==================== Switch：thumb 平移 + 轨道色 + loading Spin ====================


class TestSwitchStateMotion:
    def test_thumb_slides_and_track_color_transitions(self, mount):
        sw = Switch()
        win, _ = mount(sw)
        theme = theme_manager.current_theme
        ctx = _render(sw)
        left_x = ctx.find_calls("draw_rectangle")[1]["rect"].x
        assert ctx.find_calls("draw_rectangle")[0]["fill"] == theme.text_quaternary

        sw.checked = True
        assert win.animation_manager.has_active_animations() is True
        _advance(win, 2.0 / 60.0)
        ctx = _render(sw)
        mid_track = ctx.find_calls("draw_rectangle")[0]["fill"]
        mid_thumb_x = ctx.find_calls("draw_rectangle")[1]["rect"].x
        assert mid_thumb_x > left_x
        assert mid_track != theme.text_quaternary and mid_track != theme.primary

        _advance(win, 0.4)
        ctx = _render(sw)
        assert ctx.find_calls("draw_rectangle")[0]["fill"] == theme.primary
        padding = (sw.effective_height - sw.effective_thumb_size) / 2
        right_x = sw.width - sw.effective_thumb_size - padding
        assert ctx.find_calls("draw_rectangle")[1]["rect"].x == pytest.approx(right_x)
        assert win.animation_manager.has_active_animations() is False

    def test_hover_track_color_transitions(self, mount):
        sw = Switch()
        win, _ = mount(sw)
        theme = theme_manager.current_theme
        sw._handle_mouse_enter(None)
        _advance(win, 0.4)
        assert _render(sw).find_calls("draw_rectangle")[0]["fill"] == theme.text_tertiary

    def test_pressed_handle_stretches_and_recovers(self, mount):
        """antd `switchHandleActiveInset: '-30%'`：按下时拇指沿轴向拉伸，释放回弹。"""
        sw = Switch()
        win, _ = mount(sw)
        thumb_w_idle = _render(sw).find_calls("draw_rectangle")[1]["rect"].width
        sw._pressed = True
        sw._press_progress.set_target(1.0)
        _advance(win, 0.4)
        stretched = _render(sw).find_calls("draw_rectangle")[1]["rect"]
        assert stretched.width > thumb_w_idle
        # 关闭态从右侧（靠近轨道末端）伸展，左边界不变
        assert stretched.x == pytest.approx((sw.effective_height - sw.effective_thumb_size) / 2)
        sw._handle_mouse_up(None)
        _advance(win, 0.4)
        recovered = _render(sw).find_calls("draw_rectangle")[1]["rect"].width
        assert recovered == pytest.approx(thumb_w_idle)

    def test_thumb_paints_theme_shadow(self, mount):
        """antd `handleShadow`：拇指有投影，取主题 light 档成组颜色。"""
        sw = Switch()
        win, _ = mount(sw)
        ctx = _render(sw)
        theme = theme_manager.current_theme
        ellipses = ctx.find_calls("draw_ellipse")
        assert ellipses, "拇指应绘制投影层"
        # 阴影色由主题 light 档派生（alpha 均分），不会与轨道/拇指填充色相同
        assert any(call["fill"].a < theme.shadow_light_color.a for call in ellipses) or any(
            call["fill"].r == theme.shadow_light_color.r for call in ellipses
        )

    def test_loading_reuses_spin_inside_thumb(self, mount):
        sw = Switch(loading=True)
        win, runner = mount(sw)
        icon = sw._loading_icon
        assert isinstance(icon, Spin)
        assert icon.spinning is True
        assert icon.parent is sw

        ctx = runner.pump_frame()
        assert ctx.method_count("draw_arc") >= 1
        # 指示器在轨道内（完整 bounds 由 layout 写入，不越界）
        assert 0 < icon.offset_x < sw.width - icon.width
        assert 0 <= icon.offset_y <= sw.height - icon.height

        sw.loading = False
        ctx = runner.pump_frame()
        assert icon.spinning is False
        assert ctx.method_count("draw_arc") == 0

    def test_motion_off_jumps_without_registration(self, mount):
        set_motion_tier("off")
        sw = Switch()
        win, _ = mount(sw)
        sw.checked = True
        assert sw._position.value == 1.0
        assert win.animation_manager.has_active_animations() is False

    def test_unmount_disposes_motion_controller(self, mount):
        sw = Switch()
        win, _ = mount(sw)
        sw.checked = True
        assert win.animation_manager.has_active_animations() is True
        sw.unmount()
        assert win.animation_manager.has_active_animations() is False


# ==================== Checkbox：勾选 mark + 框底色 ====================


def _checkbox_box_fill(cb: Checkbox):
    return _render(cb).find_calls("draw_rectangle")[0]["fill"]


class TestCheckboxStateMotion:
    def test_mark_holds_delay_then_uses_ease_out_back(self, mount):
        cb = Checkbox()
        win, _ = mount(cb)
        cb.checked = True
        assert win.animation_manager.has_active_animations() is True

        # 前 0.1s 是 antd 的 transition-delay（hold 曲线）
        _advance(win, 5.0 / 60.0)
        assert cb._mark.value == 0.0

        # 之后按 motionEaseOutBack 弹入（该曲线会越过 1.0 再回弹）
        _advance(win, 6.0 / 60.0)
        assert cb._mark.value > 0.0

        _advance(win, 0.4)
        assert cb._mark.value == pytest.approx(1.0)
        assert win.animation_manager.has_active_animations() is False

    def test_render_scales_mark_and_transitions_box_color(self, mount):
        cb = Checkbox()
        win, _ = mount(cb)
        theme = theme_manager.current_theme
        assert _checkbox_box_fill(cb) == theme.bg_container

        cb.checked = True
        _advance(win, 11.0 / 60.0)
        ctx = _render(cb)
        mid_fill = _checkbox_box_fill(cb)
        assert mid_fill != theme.bg_container and mid_fill != theme.primary
        scales = ctx.find_calls("scale")
        # easeOutBack 的中间帧可能略大于 1（回弹语义），只要求已开始缩放
        assert scales and scales[0]["sx"] > 0.0

        _advance(win, 0.4)
        assert _checkbox_box_fill(cb) == theme.primary
        scales = _render(cb).find_calls("scale")
        assert scales and scales[0]["sx"] == pytest.approx(1.0)

    def test_uncheck_snaps_mark_and_transitions_box_back(self, mount):
        cb = Checkbox(checked=True)
        win, _ = mount(cb)
        cb.checked = False
        # mark 立即收起（无延迟退场）；框底色仍按 0.3s 过渡
        assert cb._mark.value == 0.0
        assert win.animation_manager.has_active_animations() is True
        _advance(win, 0.4)
        assert cb._bg.value == 0.0
        assert _checkbox_box_fill(cb) == theme_manager.current_theme.bg_container

    def test_indeterminate_uses_same_mark_progress(self, mount):
        cb = Checkbox()
        win, _ = mount(cb)
        cb.indeterminate = True
        _advance(win, 0.4)
        assert cb._mark.value == pytest.approx(1.0)
        scales = _render(cb).find_calls("scale")
        assert scales and scales[0]["sx"] == pytest.approx(1.0)

    def test_group_programmatic_sync_animates_children(self, mount):
        group = CheckboxGroup(children=[Checkbox(text="A", value="a"), Checkbox(text="B", value="b")])
        win, _ = mount(group)
        child = group._children[0]
        group.value = ["a"]
        assert child.checked is True
        assert win.animation_manager.has_active_animations() is True
        _advance(win, 0.4)
        assert child._mark.value == pytest.approx(1.0)

    def test_motion_off_jumps_without_registration(self, mount):
        set_motion_tier("off")
        cb = Checkbox()
        win, _ = mount(cb)
        cb.checked = True
        assert cb._mark.value == 1.0
        assert cb._bg.value == 1.0
        assert win.animation_manager.has_active_animations() is False


# ==================== Radio：dot scale + 边框色 ====================


class TestRadioStateMotion:
    @staticmethod
    def _antd_dot_diameter(rd) -> float:
        """antd dotSize = radioSize − (4 + lineWidth)×2。"""
        theme = theme_manager.current_theme
        return max(2.0, rd.effective_dot_size - (4.0 + theme.line_width) * 2)

    def test_dot_scales_and_border_color_transitions(self, mount):
        rd = Radio()
        win, _ = mount(rd)
        theme = theme_manager.current_theme
        ctx = _render(rd)
        assert len(ctx.find_calls("draw_rectangle")) == 1  # 未选中不绘制 dot
        assert ctx.find_calls("draw_rectangle")[0]["border"] == theme.border

        rd.checked = True
        assert win.animation_manager.has_active_animations() is True
        _advance(win, 3.0 / 60.0)
        ctx = _render(rd)
        calls = ctx.find_calls("draw_rectangle")
        assert len(calls) == 2
        dot_width = calls[1]["rect"].width
        assert 0.0 < dot_width < self._antd_dot_diameter(rd)
        assert calls[0]["border"] != theme.border and calls[0]["border"] != theme.primary

        _advance(win, 0.5)
        ctx = _render(rd)
        calls = ctx.find_calls("draw_rectangle")
        assert calls[0]["border"] == theme.primary
        assert calls[1]["rect"].width == pytest.approx(self._antd_dot_diameter(rd))
        # antd：选中态外框填主色，圆点为白色
        assert calls[0]["fill"] == theme.primary
        assert calls[1]["fill"] == theme.white
        assert win.animation_manager.has_active_animations() is False

    def test_uncheck_snaps_dot_and_fades_border_back(self, mount):
        rd = Radio(checked=True)
        win, _ = mount(rd)
        rd.checked = False
        assert rd._dot_progress.value == 0.0
        assert win.animation_manager.has_active_animations() is True
        _advance(win, 0.4)
        assert rd._border_progress.value == 0.0
        assert _render(rd).find_calls("draw_rectangle")[0]["border"] == theme_manager.current_theme.border

    def test_button_radio_skips_animation_frames(self, mount):
        group = RadioGroup(
            value="a",
            option_type="button",
            children=[Radio(text="A", value="a"), Radio(text="B", value="b")],
        )
        win, _ = mount(group)
        group.value = "b"
        assert win.animation_manager.has_active_animations() is False
        for child in group._children:
            expected = 1.0 if child.checked else 0.0
            assert child._dot_progress.value == expected

    def test_motion_off_jumps_without_registration(self, mount):
        set_motion_tier("off")
        rd = Radio()
        win, _ = mount(rd)
        rd.checked = True
        assert rd._dot_progress.value == 1.0
        assert rd._border_progress.value == 1.0
        assert win.animation_manager.has_active_animations() is False


# ==================== 通用红线：绘制期优先 ====================

_FORM_MOTION_CASES = [
    ("input", lambda: Input(), lambda comp: setattr(comp, "focused", True)),
    ("switch", lambda: Switch(), lambda comp: setattr(comp, "checked", True)),
    ("checkbox", lambda: Checkbox(), lambda comp: setattr(comp, "checked", True)),
    ("radio", lambda: Radio(), lambda comp: setattr(comp, "checked", True)),
]


@pytest.mark.parametrize(("name", "factory", "trigger"), _FORM_MOTION_CASES, ids=[c[0] for c in _FORM_MOTION_CASES])
def test_state_animation_never_requests_layout(mount, name, factory, trigger):
    """红线：状态过渡只改绘制期属性，动画帧不得 request_layout()。"""
    comp = factory()
    win, _ = mount(comp)
    comp.request_layout = MagicMock()
    comp.request_repaint = MagicMock()

    trigger(comp)
    assert win.animation_manager.has_active_animations() is True
    # 最短过渡 0.2s（12 帧 @60fps）：每帧都必须触发重绘（分层脏标记依赖）
    for _ in range(12):
        win.animation_manager._process_frame(1.0 / 60.0)

    assert comp.request_repaint.call_count >= 12
    comp.request_layout.assert_not_called()


@pytest.mark.parametrize(("name", "factory", "trigger"), _FORM_MOTION_CASES, ids=[c[0] for c in _FORM_MOTION_CASES])
def test_motion_off_never_registers_animation(mount, name, factory, trigger):
    """红线：动效关闭时直接跳终值、不得注册动画。"""
    set_motion_tier("off")
    comp = factory()
    win, _ = mount(comp)
    trigger(comp)
    assert win.animation_manager.has_active_animations() is False
    assert win.animation_manager.get_active_count() == 0
