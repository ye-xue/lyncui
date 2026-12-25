"""表单类 P1 动效（动画审计批次 2-B）。

覆盖 docs/AUDIT_animation_2026-11-29.md §2.2 / §5 批次 2 的表单动效：

- **Slider**：handle hover / drag 光圈（绘制期外扩 + ``paint_bounds``）与
  handle 颜色 ``lerp_color`` 过渡，0.2s；进 / 退场可中断；命中守卫不变。
- **InputNumber**：stepper 槽位固定（不再改槽宽 → 无布局跳动），显隐改为
  绘制期 opacity fade；命中仍在原布局矩形内（视觉与命中分离）。
- **FormItem**：校验 help 一次布局 + 绘制期 opacity / clip 揭示；动画帧绝不
  ``request_layout()``；退场收尾后才折叠布局（ADR 0008 v1）。
- **DatePicker / TimePicker 浮层**：在既有 fade 上补 antd slide 位移段
  （``translateY(8→0)`` + ``scale(0.98→1)``，enter ``easeOutCirc`` /
  leave ``easeInOutCirc``），pose 与命中同源，退场 release 时序不变。

通用红线断言：
- 动画帧只 ``request_repaint()``（Form / Picker 的一次性布局只在状态变化 /
  收尾回调发生，不在逐帧 listener 中）；
- 动效关闭（``set_motion_tier("off")``）/ 无窗口时直接跳终值、不注册动画；
- 绘制期外扩（Slider 光圈 / Picker pose）必须同步 ``paint_bounds`` 与
  ``find_component_at``（AGENTS §18）。
"""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from lyncui.core.animation import Curves
from lyncui.platform.headless.context import HeadlessGraphicsContext
from lyncui.theme import theme_manager
from lyncui.ui import Form, FormItem, Input, InputNumber, Slider, TimePicker, Window
from lyncui.ui.motion import reset_motion_state, set_motion_tier
from lyncui.ui.overlay._motion import VISIBLE_POSE
from tests.ui._layered import BASE_LAYER, make_layered_window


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

    def _mount(*children, width=480, height=240):
        win = Window(width=width, height=height, children=list(children))
        runner = headless_runner(win)
        runner.pump_frame()
        return win, runner

    return _mount


def _advance(win, seconds: float) -> None:
    """按 60fps 手动推进窗口动画管理器（确定性的帧驱动）。"""
    for _ in range(max(1, int(round(seconds * 60)))):
        win.animation_manager._process_frame(1.0 / 60.0)


def _render(component):
    """用 headless 绘制上下文独立渲染组件（局部坐标，便于断言颜色/几何）。"""
    ctx = HeadlessGraphicsContext()
    component.render(ctx)
    return ctx


def _rect_draws(ctx):
    return ctx.find_calls("draw_rectangle")


def _thumb_draw_call(ctx, size: float):
    """取 handle 圆角矩形绘制记录（宽高 == thumb_size）。"""
    return next(
        call
        for call in _rect_draws(ctx)
        if call["rect"].width == pytest.approx(size) and call["rect"].height == pytest.approx(size)
    )


def _hover(slider: Slider):
    slider._handle_mouse_enter(None)


def _leave(slider: Slider):
    slider._handle_mouse_leave(None)


def _fake_mouse_event(local_x: float, local_y: float = 0.0):
    return SimpleNamespace(local_x=local_x, local_y=local_y, mouse=SimpleNamespace(x=local_x, y=local_y))


# ==================== Slider：hover / drag 光圈 + 颜色过渡 ====================


class TestSliderMotion:
    def test_hover_ring_animates_without_layout(self, mount):
        slider = Slider()
        win, _ = mount(slider)
        slider.request_repaint = MagicMock()
        slider.request_layout = MagicMock()

        _hover(slider)
        assert win.animation_manager.has_active_animations() is True
        _advance(win, 0.1)
        assert 0.0 < slider._hover_progress.value < 1.0
        assert slider.request_repaint.call_count >= 6
        slider.request_layout.assert_not_called()

        _advance(win, 0.4)
        assert slider._hover_progress.value == pytest.approx(1.0)
        assert win.animation_manager.has_active_animations() is False
        slider.request_layout.assert_not_called()

    def test_ring_drawn_only_while_progress_positive(self, mount):
        slider = Slider()
        win, _ = mount(slider)
        assert _render(slider).find_calls("draw_ellipse") == []

        _hover(slider)
        _advance(win, 0.4)
        calls = _render(slider).find_calls("draw_ellipse")
        # antd：淡色外带（outline 6px @20%）+ 实心环（box-shadow 3px）两层
        hover_thumb = slider.effective_thumb_size + 2  # 10 → 12
        assert len(calls) == 2
        assert calls[0]["rect"].width == pytest.approx(hover_thumb + 16.0)  # 外带 8px
        assert calls[0]["fill"].a == 51
        assert calls[1]["rect"].width == pytest.approx(hover_thumb + 4.0)  # 实环 2px
        assert calls[1]["fill"].a == 255
        assert calls[0]["fill"].to_rgb() == slider.effective_color.to_rgb()

        _leave(slider)
        _advance(win, 0.4)
        assert _render(slider).find_calls("draw_ellipse") == []

    def test_handle_keeps_surface_and_grows_on_hover(self, mount):
        """antd：handle 恒为「bg_elevated 底 + 主色系描边」，hover 放大而非换色。"""
        slider = Slider()
        win, _ = mount(slider)
        theme = theme_manager.current_theme
        thumb = slider.effective_thumb_size

        idle = _thumb_draw_call(_render(slider), thumb)
        assert idle["fill"] == theme.bg_elevated
        assert idle["border"] == theme.primary_border and idle["border_width"] == 2

        _hover(slider)
        _advance(win, 0.4)
        hover = _thumb_draw_call(_render(slider), thumb + 2)
        # 底色不变；描边过渡到 colorPrimary
        assert hover["fill"] == theme.bg_elevated
        assert hover["border"] == theme.primary
        assert hover["rect"].width == pytest.approx(thumb + 2)

    def test_paint_bounds_expands_with_ring_but_hit_area_stays(self, mount):
        slider = Slider()
        win, _ = mount(slider)
        # 基础外扩 = 焦点环（FOCUS_RING_SPREAD=2；P1-A 焦点接入后恒存在）
        assert slider.paint_bounds() == pytest.approx((-2.0, -2.0, slider.width + 4.0, slider.height + 4.0))

        _hover(slider)
        _advance(win, 0.4)
        # antd outline 6px 是最大外扩：_RING_SPREAD(4) × 2 = 8
        assert slider.paint_bounds() == pytest.approx((-8.0, -8.0, slider.width + 16.0, slider.height + 16.0))
        # 绘制期外扩不扩大命中区域（AGENTS §18）
        assert slider.find_component_at(-1.0, slider.height / 2) is None
        assert slider.find_component_at(1.0, slider.height / 2) is slider

        _leave(slider)
        _advance(win, 0.4)
        assert slider.paint_bounds() == pytest.approx((-2.0, -2.0, slider.width + 4.0, slider.height + 4.0))

    def test_drag_keeps_ring_after_pointer_leaves(self, mount):
        slider = Slider()
        win, _ = mount(slider)
        _hover(slider)
        _advance(win, 0.4)
        assert slider._hover_progress.value == pytest.approx(1.0)

        slider._handle_mouse_down(_fake_mouse_event(slider.width / 2, slider.height / 2))
        assert slider._dragging is True
        _leave(slider)  # 拖拽中移出不收起光圈（逻辑鼠标捕获）
        assert slider._hover_progress.target == pytest.approx(1.0)
        _advance(win, 0.4)
        assert slider._hover_progress.value == pytest.approx(1.0)

        slider._handle_mouse_up(None)
        assert slider._hover_progress.target == pytest.approx(0.0)
        _advance(win, 0.4)
        assert _render(slider).find_calls("draw_ellipse") == []

    def test_range_draws_ring_for_both_thumb(self, mount):
        slider = Slider(range=True, value=(20, 80))
        win, _ = mount(slider)
        _hover(slider)
        _advance(win, 0.4)
        # 两个 handle × （淡色外带 + 实心环）
        assert len(_render(slider).find_calls("draw_ellipse")) == 4

    def test_disabled_slider_has_no_ring(self, mount):
        slider = Slider(disabled=True)
        win, _ = mount(slider)
        _hover(slider)
        assert slider._hover_progress.value == pytest.approx(0.0)
        assert win.animation_manager.has_active_animations() is False
        assert _render(slider).find_calls("draw_ellipse") == []

    def test_motion_off_jumps_to_full_ring_without_registration(self, mount):
        set_motion_tier("off")
        slider = Slider()
        win, _ = mount(slider)
        _hover(slider)
        assert slider._hover_progress.value == pytest.approx(1.0)
        assert win.animation_manager.has_active_animations() is False
        calls = _render(slider).find_calls("draw_ellipse")
        # 动效关闭：直接落终值（淡色外带 51 + 实心环 255）
        assert len(calls) == 2
        assert calls[0]["fill"].a == 51
        assert calls[1]["fill"].a == 255

    def test_unmounted_slider_snaps(self):
        slider = Slider()
        _hover(slider)
        assert slider._hover_progress.value == pytest.approx(1.0)
        assert slider._hover_progress.is_animating is False

    def test_unmount_disposes_ring_controller(self, mount):
        slider = Slider()
        win, _ = mount(slider)
        _hover(slider)
        assert win.animation_manager.has_active_animations() is True
        slider.unmount()
        assert win.animation_manager.has_active_animations() is False


# ==================== InputNumber：固定槽位 + 绘制期 fade ====================


class TestInputNumberStepperMotion:
    def test_fade_in_repaints_each_frame_without_layout(self, mount):
        number = InputNumber(value=1)
        win, _ = mount(number)
        number.request_repaint = MagicMock()
        number.request_layout = MagicMock()

        number._handle_mouse_enter(None)
        assert win.animation_manager.has_active_animations() is True
        _advance(win, 0.1)
        assert 0.0 < number._stepper_fade.value < 1.0
        assert number.request_repaint.call_count >= 6
        number.request_layout.assert_not_called()

        _advance(win, 0.4)
        assert number._stepper_fade.value == pytest.approx(1.0)
        number.request_layout.assert_not_called()

    def test_slot_fixed_and_suffix_never_moves(self, mount):
        number = InputNumber(value=1)
        win, _ = mount(number)
        spacer = number._stepper_spacer
        assert spacer is not None
        assert spacer.preferred_width == pytest.approx(number._stepper_width())

        number._handle_mouse_enter(None)
        _advance(win, 0.4)
        number._handle_mouse_leave(None)
        _advance(win, 0.4)
        # 显隐全过程槽位宽度不变（无布局跳动）
        assert spacer.preferred_width == pytest.approx(number._stepper_width())
        assert win.animation_manager.has_active_animations() is False

    def test_render_fades_with_set_opacity(self, mount):
        number = InputNumber(value=1)
        win, _ = mount(number)
        number._handle_mouse_enter(None)
        _advance(win, 3.0 / 60.0)
        ctx = _render(number)
        assert ctx.method_count("draw_polygon") == 2
        fades = ctx.find_calls("set_opacity")
        assert fades and 0.0 < fades[0]["opacity"] < 1.0

    def test_stepper_hidden_after_fade_out(self, mount):
        number = InputNumber(value=1)
        win, _ = mount(number)
        number._handle_mouse_enter(None)
        _advance(win, 0.4)
        assert _render(number).method_count("draw_polygon") == 2

        number._handle_mouse_leave(None)
        _advance(win, 0.4)
        assert number._stepper_fade.value == pytest.approx(0.0)
        assert _render(number).method_count("draw_polygon") == 0

    def test_hit_rect_unchanged_by_fade(self, mount):
        number = InputNumber(value=1)
        _win, _ = mount(number)
        # 视觉淡入淡出不改变步进热区（布局矩形内始终可命中）
        assert number._hit_stepper(number.width - 5, number.height / 2) == 0
        assert number._hit_stepper(number.width + 4, number.height / 2) == -1

    def test_focus_starts_fade_and_blur_reverses(self, mount):
        number = InputNumber(value=1)
        win, _ = mount(number)
        number._input.set_focus(True)
        _advance(win, 0.4)
        assert number._stepper_fade.value == pytest.approx(1.0)

        number._input.set_focus(False)
        assert number._stepper_fade.target == pytest.approx(0.0)
        _advance(win, 0.4)
        assert number._stepper_fade.value == pytest.approx(0.0)

    def test_disabled_snaps_fade_to_zero(self, mount):
        number = InputNumber(value=1, disabled=True)
        win, _ = mount(number)
        assert number._stepper_fade.value == pytest.approx(0.0)
        number._handle_mouse_enter(None)
        assert win.animation_manager.has_active_animations() is False

    def test_motion_off_jumps_without_registration(self, mount):
        set_motion_tier("off")
        number = InputNumber(value=1)
        win, _ = mount(number)
        number._handle_mouse_enter(None)
        assert number._stepper_fade.value == pytest.approx(1.0)
        assert win.animation_manager.has_active_animations() is False
        # 仍按 target 可见绘制（opacity 直接为 1，无 set_opacity 调用）
        ctx = _render(number)
        assert ctx.method_count("draw_polygon") == 2
        assert ctx.method_count("set_opacity") == 0

    def test_motion_off_leave_snaps_hidden(self, mount):
        set_motion_tier("off")
        number = InputNumber(value=1)
        _win, _ = mount(number)
        number._handle_mouse_enter(None)
        number._handle_mouse_leave(None)
        assert number._stepper_fade.value == pytest.approx(0.0)
        assert _render(number).method_count("draw_polygon") == 0

    def test_unmount_disposes_fade_controller(self, mount):
        number = InputNumber(value=1)
        win, _ = mount(number)
        number._handle_mouse_enter(None)
        assert win.animation_manager.has_active_animations() is True
        number.unmount()
        assert win.animation_manager.has_active_animations() is False


# ==================== FormItem：help 一次性布局 + 绘制期揭示 ====================


def _make_form_item(help_text=None, with_rules=True):
    rules = [{"required": True, "message": "必填"}] if with_rules else None
    item = FormItem(name="f", label="字段", rules=rules, help=help_text, child=Input())
    form = Form(children=[item])
    return form, item


def _render_form_item(item):
    return _render(item)


class TestFormHelpMotion:
    def test_help_show_layouts_once_then_only_repaints(self, mount):
        form, item = _make_form_item(with_rules=True)
        win, runner = mount(form)
        item.request_layout = MagicMock()
        item.request_repaint = MagicMock()

        errors = form.validate_fields()
        assert errors == {"f": "必填"}
        # 状态变化：help 高度参与布局，一次性 request_layout
        assert item.request_layout.call_count == 1
        assert item._help_reveal.visible is True
        assert win.animation_manager.has_active_animations() is True
        runner.pump_frame()  # 一次性布局帧（help 高度落位）

        item.request_layout.reset_mock()
        item.request_repaint.reset_mock()
        for _ in range(11):
            win.animation_manager._process_frame(1.0 / 60.0)
        assert item.request_repaint.call_count >= 11
        item.request_layout.assert_not_called()  # 动画帧禁止 request_layout
        assert 0.0 < item._help_progress < 1.0

        _advance(win, 0.4)
        assert item._help_progress == pytest.approx(1.0)
        assert win.animation_manager.has_active_animations() is False

    def test_help_hide_fades_then_collapses_layout_once(self, mount):
        form, item = _make_form_item(with_rules=True)
        win, runner = mount(form)
        form.validate_fields()
        runner.pump_frame()  # 一次性布局帧（help 高度落位）
        _advance(win, 0.4)
        assert item._help_reveal.visible is True

        item.request_layout = MagicMock()
        form.set_field_value("f", "ok")
        assert form.validate_fields() == {}
        # 退场开始不需要立刻折叠（保留占位用于淡出绘制）
        item.request_layout.assert_not_called()
        assert item._help_reveal.visible is True
        assert win.animation_manager.has_active_animations() is True

        layouts = 0
        for _ in range(20):
            item.request_layout = MagicMock()
            win.animation_manager._process_frame(1.0 / 60.0)
            layouts += item.request_layout.call_count
        # 整个退场动画只在收尾帧折叠布局一次
        assert layouts == 1
        assert item._help_reveal.visible is False
        assert item._help_progress == pytest.approx(0.0)

    def test_help_render_clips_and_fades(self, mount):
        form, item = _make_form_item(with_rules=True)
        win, runner = mount(form)
        assert "必填" not in _render_form_item(item).texts()

        form.validate_fields()
        runner.pump_frame()  # 一次性布局帧（help 高度落位）
        _advance(win, 3.0 / 60.0)
        ctx = _render_form_item(item)
        clips = ctx.find_calls("clip_rect")
        assert any(call["h"] < item._help_reveal.height for call in clips)
        fades = ctx.find_calls("set_opacity")
        assert fades and 0.0 < fades[0]["opacity"] < 1.0

        _advance(win, 0.4)
        ctx = _render_form_item(item)
        assert "必填" in ctx.texts()
        assert ctx.find_calls("set_opacity") == []  # 进度 1 无额外透明度

    def test_help_reveal_hit_area_follows_clip(self, mount):
        form, item = _make_form_item(with_rules=True)
        win, runner = mount(form)
        form.validate_fields()
        runner.pump_frame()  # 一次性布局帧（help 高度落位）
        _advance(win, 5.0 / 60.0)
        reveal = item._help_reveal
        assert reveal.find_component_at(2.0, reveal.height - 1.0) is None  # 裁剪区外
        assert reveal.find_component_at(2.0, 1.0) is not None  # 裁剪区内

    def test_help_transition_interruptible(self, mount):
        form, item = _make_form_item(with_rules=True)
        win, runner = mount(form)
        form.validate_fields()
        runner.pump_frame()
        _advance(win, 4.0 / 60.0)
        mid = item._help_progress
        assert 0.0 < mid < 1.0

        form.set_field_value("f", "ok")
        form.validate_fields()  # 中途反向
        _advance(win, 2.0 / 60.0)
        assert 0.0 < item._help_progress < mid
        form.set_field_value("f", "")
        form.validate_fields()  # 再次正向
        _advance(win, 0.4)
        assert item._help_progress == pytest.approx(1.0)

    def test_message_during_fade_out_relayouts_on_state_change(self, mount):
        form, item = _make_form_item(with_rules=True)
        win, runner = mount(form)
        form.validate_fields()
        runner.pump_frame()
        _advance(win, 0.4)

        item.request_layout = MagicMock()
        form.set_field_value("f", "ok")
        form.validate_fields()  # 开始退场
        _advance(win, 2.0 / 60.0)
        item.help = "自定义帮助"  # 退场途中出现新消息 → 立即反向
        # 状态变化的一次性布局（不在动画 listener 内）
        assert item.request_layout.call_count == 1

        _advance(win, 0.4)
        assert item._help_progress == pytest.approx(1.0)
        runner.pump_frame()  # 状态变化触发的布局帧
        assert "自定义帮助" in _render_form_item(item).texts()

    def test_motion_off_help_snaps_both_directions(self, mount):
        set_motion_tier("off")
        form, item = _make_form_item(with_rules=True)
        win, _ = mount(form)
        form.validate_fields()
        assert item._help_progress == pytest.approx(1.0)
        assert item._help_reveal.visible is True
        assert win.animation_manager.has_active_animations() is False

        item.request_layout = MagicMock()
        form.set_field_value("f", "ok")
        form.validate_fields()
        assert item._help_progress == pytest.approx(0.0)
        assert item._help_reveal.visible is False
        assert item.request_layout.call_count == 1  # 收起只布局一次
        assert win.animation_manager.has_active_animations() is False

    def test_initial_help_visible_without_animation(self, mount):
        form, item = _make_form_item(help_text="固定帮助")
        win, _ = mount(form)
        assert item._help_progress == pytest.approx(1.0)
        assert "固定帮助" in _render_form_item(item).texts()
        assert win.animation_manager.has_active_animations() is False

    def test_help_error_semantics_unchanged(self, mount):
        form, item = _make_form_item(with_rules=True)
        _win, _ = mount(form)
        assert form.validate_fields() == {"f": "必填"}
        assert item.error_message == "必填"
        assert item.control.status is not None
        form.set_field_value("f", "ok")
        assert form.validate_fields() == {}
        assert item.error_message is None
        assert item.control.status is None

    def test_unmount_during_help_animation_stops(self, mount):
        form, item = _make_form_item(with_rules=True)
        win, _ = mount(form)
        form.validate_fields()
        _advance(win, 3.0 / 60.0)
        assert win.animation_manager.has_active_animations() is True
        item.unmount()
        assert win.animation_manager.has_active_animations() is False


# ==================== DatePicker / TimePicker：slide + fade pose ====================


def _open_picker(headless_runner):
    picker = TimePicker(value="08:00:30", format="HH:mm")
    win = Window(width=500, height=400, children=[picker])
    runner = headless_runner(win)
    runner.pump_frame()
    picker._show_panel()
    runner.pump_frame()
    return picker, win, runner


def _settle_picker(win):
    for _ in range(20):
        if not win.animation_manager.has_active_animations():
            break
        win.animation_manager._process_frame(1.0 / 60.0)


class TestPickerSlideMotion:
    def test_open_pose_slides_up_and_scales_in(self, headless_runner):
        picker, win, _ = _open_picker(headless_runner)
        overlay = picker._overlay
        assert overlay._anim_ctrl.is_animation_active() is True

        win.animation_manager._process_frame(1.0 / 60.0)
        pose = overlay._pose
        assert 0.0 < pose.opacity < 1.0
        assert 0.0 < pose.dy < overlay.SLIDE_DISTANCE
        assert overlay.MIN_SCALE < pose.scale < 1.0

        _settle_picker(win)
        assert overlay._pose == VISIBLE_POSE
        assert overlay._anim_ctrl.is_animation_active() is False

    def test_open_curves_follow_antd_enter_and_duration_token(self, headless_runner):
        picker, win, _ = _open_picker(headless_runner)
        overlay = picker._overlay
        assert overlay._anim_curved._curve is Curves.ease_out_circ
        assert overlay._anim_ctrl.duration == pytest.approx(theme_manager.current_theme.duration_base)
        _settle_picker(win)

    def test_close_uses_leave_curve_pose_then_releases(self, headless_runner):
        picker, win, _ = _open_picker(headless_runner)
        overlay = picker._overlay
        _settle_picker(win)
        assert win.overlay_host.contains(overlay) is True

        picker._hide_panel()
        assert overlay.is_closing is True
        assert overlay._anim_curved._curve is Curves.ease_in_out_circ
        win.animation_manager._process_frame(1.0 / 60.0)
        pose = overlay._pose
        assert 0.0 < pose.opacity < 1.0 and 0.0 < pose.dy < overlay.SLIDE_DISTANCE

        for _ in range(30):
            win.animation_manager._process_frame(1.0 / 60.0)
            if not win.overlay_host.contains(overlay):
                break
        assert win.overlay_host.contains(overlay) is False

    def test_render_applies_fade_translate_and_scale(self, headless_runner):
        picker, win, _ = _open_picker(headless_runner)
        overlay = picker._overlay
        win.animation_manager._process_frame(1.0 / 60.0)

        ctx = HeadlessGraphicsContext()
        overlay.render(ctx)
        fades = ctx.find_calls("set_opacity")
        assert fades and 0.0 < fades[0]["opacity"] < 1.0
        translates = ctx.find_calls("translate")
        assert any(call["dy"] > 0.0 for call in translates)  # slide 位移段
        scales = ctx.find_calls("scale")
        assert scales and 0.0 < scales[0]["sx"] < 1.0  # scale(0.98→1)

    def test_paint_bounds_covers_pose(self, headless_runner):
        picker, win, _ = _open_picker(headless_runner)
        overlay = picker._overlay
        win.animation_manager._process_frame(1.0 / 60.0)
        pose = overlay._pose
        left, top, width, height = overlay.paint_bounds()
        assert top <= 0.0
        assert left <= 0.0
        assert left + width >= overlay.width
        assert top + height >= overlay.height * pose.scale + pose.dy
        assert width > overlay.width or height > overlay.height

    def test_hit_testing_matches_visual_pose(self, headless_runner):
        picker, win, _ = _open_picker(headless_runner)
        overlay = picker._overlay
        win.animation_manager._process_frame(1.0 / 60.0)
        pose = overlay._pose
        center_x = overlay.width / 2.0
        # 布局点 (center_x, height/2) 的视觉位置：先以顶边中点缩放、再下移 dy
        visual_y = overlay.height / 2.0 * pose.scale + pose.dy
        assert overlay.find_component_at(center_x, visual_y) is not None
        # 视觉区域之外（布局矩形也不包含）不命中
        assert overlay.find_component_at(center_x, overlay.height * pose.scale + pose.dy + 20.0) is None

    def test_animation_frames_never_request_layout(self, headless_runner):
        picker, win, _ = _open_picker(headless_runner)
        overlay = picker._overlay
        overlay.request_layout = MagicMock()
        overlay.request_repaint = MagicMock()
        for _ in range(15):
            win.animation_manager._process_frame(1.0 / 60.0)
        assert overlay.request_repaint.call_count >= 12
        overlay.request_layout.assert_not_called()

    def test_motion_off_open_poses_immediately_and_close_releases_sync(self, headless_runner):
        set_motion_tier("off")
        picker, win, _ = _open_picker(headless_runner)
        overlay = picker._overlay
        assert overlay._anim_ctrl.is_animation_active() is False
        assert overlay._pose == VISIBLE_POSE

        picker._hide_panel()
        # 降级路径：退场同步落终值并立即 release（时序不变）
        assert win.overlay_host.contains(overlay) is False

    def test_pose_values_interpolate_monotonically(self, headless_runner):
        picker, win, _ = _open_picker(headless_runner)
        overlay = picker._overlay
        previous_opacity = 0.0
        previous_dy = overlay.SLIDE_DISTANCE
        for _ in range(12):
            win.animation_manager._process_frame(1.0 / 60.0)
            pose = overlay._pose
            assert pose.opacity >= previous_opacity
            assert pose.dy <= previous_dy
            previous_opacity, previous_dy = pose.opacity, pose.dy


# ==================== 分层渲染验收 ====================


class TestLayeredInvalidation:
    """动画帧只重绘所属视觉组，不触发 mark_all_layers_dirty（AGENTS §8.7 验收）。"""

    @staticmethod
    def _drive(win, runner, renderer, rounds: int = 15):
        for _ in range(rounds):
            runner.pump_frame()
            win.animation_manager._process_frame(1.0 / 60.0)
            if not win.animation_manager.has_active_animations():
                break
        assert renderer.frames
        assert all(frame == [BASE_LAYER] for frame in renderer.frames if frame)
        assert renderer.all_dirty_calls == 0

    def test_slider_ring_frames_only_repaint_base(self, headless_runner):
        slider = Slider()
        win, runner, renderer = make_layered_window(headless_runner, child=slider)
        runner.pump_frame()
        renderer.reset_recording()
        _hover(slider)
        self._drive(win, runner, renderer)

    def test_input_number_fade_frames_only_repaint_base(self, headless_runner):
        number = InputNumber(value=1)
        win, runner, renderer = make_layered_window(headless_runner, child=number)
        runner.pump_frame()
        renderer.reset_recording()
        number._handle_mouse_enter(None)
        self._drive(win, runner, renderer)

    def test_form_help_frames_only_repaint_base_after_layout(self, headless_runner):
        form, _item = _make_form_item(with_rules=True)
        win, runner, renderer = make_layered_window(headless_runner, child=form)
        runner.pump_frame()
        form.validate_fields()
        runner.pump_frame()  # 状态变化的一次性布局帧（结构性变化，允许整窗标脏）
        renderer.reset_recording()
        self._drive(win, runner, renderer)


# ==================== 通用红线：动效关闭时零动画注册 ====================

_MOTION_OFF_CASES = [
    ("slider", lambda: Slider(), lambda comp: comp._handle_mouse_enter(None)),
    ("input_number", lambda: InputNumber(value=1), lambda comp: comp._handle_mouse_enter(None)),
]


@pytest.mark.parametrize(("name", "factory", "trigger"), _MOTION_OFF_CASES, ids=[c[0] for c in _MOTION_OFF_CASES])
def test_motion_off_never_registers_animation(mount, name, factory, trigger):
    set_motion_tier("off")
    comp = factory()
    win, _ = mount(comp)
    trigger(comp)
    assert win.animation_manager.get_active_count() == 0
