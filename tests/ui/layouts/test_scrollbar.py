"""测试 Scrollbar 滚动条组件"""

from unittest.mock import MagicMock

import pytest

from tiny_gui.core import Color
from tiny_gui.core.animation import AnimationFrame
from tiny_gui.core.events import EventType, MouseEvent, MouseInputEvent
from tiny_gui.platform.headless import HeadlessGraphicsContext
from tiny_gui.theme import theme_manager
from tiny_gui.ui import BoxConstraints
from tiny_gui.ui.enums import ScrollbarMode, ScrollDirection
from tiny_gui.ui.layouts.scrollbar import Scrollbar


class _MockRoot:
    """模拟根窗口：仅提供动画/定时管理器桩。"""

    _is_window = True

    def __init__(self):
        self.animation_manager = MagicMock()
        self.timer_manager = MagicMock()
        self.focus_manager = MagicMock()

    def __bool__(self):
        return True


class TestScrollbar:
    def test_default(self):
        sb = Scrollbar()
        assert sb.orientation == ScrollDirection.VERTICAL
        assert sb.mode == ScrollbarMode.THUMB_ONLY
        assert sb.scroll_offset == 0
        assert sb.max_scroll == 0
        assert sb.viewport_size == 0
        assert sb.content_size == 0
        assert sb.fixed_size == 8
        assert sb.min_thumb_size == 20

    def test_custom_orientation(self):
        sb = Scrollbar(orientation="horizontal")
        assert sb.orientation == ScrollDirection.HORIZONTAL

    def test_orientation_enum(self):
        sb = Scrollbar(orientation=ScrollDirection.HORIZONTAL)
        assert sb.orientation == ScrollDirection.HORIZONTAL

    def test_orientation_setter(self):
        sb = Scrollbar()
        sb.orientation = "horizontal"
        assert sb.orientation == ScrollDirection.HORIZONTAL
        sb.orientation = ScrollDirection.VERTICAL
        assert sb.orientation == ScrollDirection.VERTICAL

    def test_mode_always(self):
        sb = Scrollbar(mode=ScrollbarMode.ALWAYS)
        assert sb.mode == ScrollbarMode.ALWAYS
        assert sb._should_show_track() is True
        assert sb._should_show_thumb() is True

    def test_mode_never(self):
        sb = Scrollbar(mode=ScrollbarMode.NEVER)
        assert sb._should_show_track() is False
        assert sb._should_show_thumb() is False

    def test_mode_thumb_only(self):
        sb = Scrollbar(mode=ScrollbarMode.THUMB_ONLY)
        assert sb._should_show_track() is False
        assert sb._should_show_thumb() is True

    def test_mode_string(self):
        sb = Scrollbar(mode="always")
        assert sb.mode == ScrollbarMode.ALWAYS
        sb2 = Scrollbar(mode="never")
        assert sb2.mode == ScrollbarMode.NEVER

    def test_mode_setter(self):
        sb = Scrollbar()
        sb.mode = "always"
        assert sb.mode == ScrollbarMode.ALWAYS
        sb.mode = ScrollbarMode.NEVER
        assert sb.mode == ScrollbarMode.NEVER

    def test_with_scroll_params(self):
        sb = Scrollbar(scroll_offset=50, max_scroll=200, viewport_size=100, content_size=300)
        assert sb.scroll_offset == 50
        assert sb.max_scroll == 200
        assert sb.viewport_size == 100
        assert sb.content_size == 300

    def test_get_preferred_size_vertical(self):
        sb = Scrollbar(orientation=ScrollDirection.VERTICAL)
        w, h = sb.get_preferred_size()
        assert w == 8
        assert h == 100

    def test_get_preferred_size_horizontal(self):
        sb = Scrollbar(orientation=ScrollDirection.HORIZONTAL)
        w, h = sb.get_preferred_size()
        assert w == 100
        assert h == 8

    def test_layout_vertical(self):
        sb = Scrollbar()
        constraints = BoxConstraints(0, 500, 0, 300)
        w, h = sb.layout(constraints)
        assert w == 8
        assert h == 300

    def test_layout_horizontal(self):
        sb = Scrollbar(orientation=ScrollDirection.HORIZONTAL)
        constraints = BoxConstraints(0, 500, 0, 300)
        w, h = sb.layout(constraints)
        assert w == 500
        assert h == 8

    def test_thumb_rect_zero_content(self):
        sb = Scrollbar(content_size=0)
        sb._update_thumb_rect()
        assert sb.thumb_rect.width == 0
        assert sb.thumb_rect.height == 0

    def test_thumb_rect_zero_max_scroll(self):
        sb = Scrollbar(content_size=100, max_scroll=0)
        sb._update_thumb_rect()
        assert sb.thumb_rect.width == 0
        assert sb.thumb_rect.height == 0

    def test_thumb_rect_computed(self):
        sb = Scrollbar(content_size=200, viewport_size=100, max_scroll=100, scroll_offset=0)
        sb._track_length = 300
        sb.width = 8
        sb.height = 300
        sb._update_thumb_rect()
        assert sb.thumb_rect.width == 8
        assert sb.thumb_rect.height >= 20
        assert sb.thumb_rect.y >= 0

    def _render_rects(self, sb):
        ctx = HeadlessGraphicsContext()
        sb.render(ctx)
        return [call for call in ctx.calls if call["method"] == "draw_rectangle"]

    def test_track_and_thumb_thickness_match_under_wider_constraints(self):
        """回归：父约束把交叉轴拉到 12 时，轨道与滑块仍同粗（fixed_size）且居中。"""
        sb = Scrollbar(mode="always", content_size=300, viewport_size=100, max_scroll=100)
        sb.layout(BoxConstraints.tight(12.0, 200.0))
        assert sb.width == 12
        assert sb.thumb_rect.width == sb.fixed_size
        assert sb.thumb_rect.x == pytest.approx((12 - sb.fixed_size) / 2)

        track, thumb = self._render_rects(sb)
        assert track["rect"].x == pytest.approx(2.0)
        assert thumb["rect"].x == pytest.approx(2.0)
        assert track["rect"].width == thumb["rect"].width == sb.fixed_size

    def test_track_and_thumb_thickness_clamped_to_narrow_constraints(self):
        """交叉轴被压窄到 4 时，轨道与滑块同为 4，不越出布局矩形。"""
        sb = Scrollbar(mode="always", content_size=300, viewport_size=100, max_scroll=100)
        sb.layout(BoxConstraints.tight(4.0, 200.0))
        assert sb.thumb_rect.width == 4

        track, thumb = self._render_rects(sb)
        assert track["rect"].width == thumb["rect"].width == 4
        assert track["rect"].x == thumb["rect"].x == pytest.approx(0.0)
        assert track["radius"] == thumb["radius"] == pytest.approx(2.0)

    def test_horizontal_track_and_thumb_thickness_match_under_taller_constraints(self):
        sb = Scrollbar(
            orientation="horizontal", mode="always", content_size=300, viewport_size=100, max_scroll=100
        )
        sb.layout(BoxConstraints.tight(200.0, 12.0))
        assert sb.height == 12
        assert sb.thumb_rect.height == sb.fixed_size
        assert sb.thumb_rect.y == pytest.approx((12 - sb.fixed_size) / 2)

        track, thumb = self._render_rects(sb)
        assert track["rect"].y == thumb["rect"].y == pytest.approx(2.0)
        assert track["rect"].height == thumb["rect"].height == sb.fixed_size

    def test_thumb_position_with_scroll(self):
        sb = Scrollbar(content_size=200, viewport_size=100, max_scroll=100, scroll_offset=50)
        sb._track_length = 300
        sb.height = 300
        sb._update_thumb_rect()
        assert sb.thumb_rect.y > 0

    def test_thumb_has_track_ratio_floor_for_huge_content(self):
        """内容极多时滑块不能缩成一条线：长度下限 = 轨道 × MIN_THUMB_RATIO。"""
        sb = Scrollbar(
            content_size=100_000_000, viewport_size=400, max_scroll=99_999_600, scroll_offset=0
        )
        sb._track_length = 400
        sb.height = 400
        sb._update_thumb_rect()
        assert sb.thumb_rect.height == pytest.approx(400 * Scrollbar.MIN_THUMB_RATIO)
        assert sb.thumb_rect.height > sb.min_thumb_size

    def test_thumb_absolute_floor_on_short_track(self):
        """轨道很短时比例下限小于绝对下限，取 min_thumb_size。"""
        sb = Scrollbar(content_size=100_000, viewport_size=100, max_scroll=99_900)
        sb._track_length = 100
        sb.height = 100
        sb._update_thumb_rect()
        assert sb.thumb_rect.height == pytest.approx(sb.min_thumb_size)

    def test_thumb_extent_helper_matches_render(self):
        from tiny_gui.ui.layouts.scrollbar import compute_thumb_extent

        assert compute_thumb_extent(400, 20, 400, 10_000_000) == pytest.approx(32.0)
        assert compute_thumb_extent(400, 20, 400, 800) == pytest.approx(200.0)
        assert compute_thumb_extent(400, 20, 400, 0) == 0.0
        assert compute_thumb_extent(0, 20, 400, 800) == 0.0

    def test_thumb_hover_color_override(self):
        sb = Scrollbar(content_size=200, viewport_size=100, max_scroll=100)
        normal = theme_manager.current_theme.fill_secondary
        hover = theme_manager.current_theme.fill
        assert sb._get_thumb_color() == normal
        sb.hovered = True
        assert sb._get_thumb_color() == hover

        sb.thumb_color = Color.from_hex("#FF0000")
        sb.thumb_hover_color = Color.from_hex("#00FF00")
        sb.hovered = False
        assert sb._get_thumb_color() == Color.from_hex("#FF0000")
        sb.hovered = True
        assert sb._get_thumb_color() == Color.from_hex("#00FF00")

    def test_notify_scroll_active(self):
        sb = Scrollbar(mode=ScrollbarMode.AUTO)
        assert sb._auto_visible is False
        sb.notify_scroll_active()
        assert sb._auto_visible is True
        assert sb._opacity == 1.0

    def test_hover_affects_visibility(self):
        sb = Scrollbar(mode=ScrollbarMode.HOVER, content_size=100, max_scroll=50)
        assert sb._is_visible() is False
        sb.hovered = True
        assert sb._is_visible() is True
        sb.hovered = False
        sb.track_hovered = True
        assert sb._is_visible() is True

    def test_drag_affects_visibility(self):
        sb = Scrollbar(mode=ScrollbarMode.AUTO, content_size=100, max_scroll=50)
        assert sb._is_visible() is False
        sb.is_dragging = True
        assert sb._is_visible() is True

    def test_mode_hover_visibility(self):
        sb = Scrollbar(mode=ScrollbarMode.HOVER, content_size=100, max_scroll=50)
        assert sb._is_visible() is False
        sb.hovered = True
        assert sb._is_visible() is True
        sb.hovered = False
        assert sb._is_visible() is False

    def test_mode_always_visibility(self):
        sb = Scrollbar(mode=ScrollbarMode.ALWAYS)
        assert sb._is_visible() is True

    def test_on_scroll_callback(self):
        callback_called = False

        def on_scroll(offset):
            nonlocal callback_called
            callback_called = True

        sb = Scrollbar(on_scroll=on_scroll)
        assert sb.on_scroll is on_scroll

    def test_layout_updates_thumb(self):
        sb = Scrollbar(content_size=200, viewport_size=100, max_scroll=100)
        constraints = BoxConstraints(0, 500, 0, 300)
        sb.layout(constraints)
        assert sb.thumb_rect.width > 0 or sb.thumb_rect.height > 0

    def test_min_thumb_size_preferred(self):
        sb = Scrollbar(content_size=1000, viewport_size=500, max_scroll=500, scroll_offset=0)
        sb._track_length = 400
        sb.height = 400
        sb._update_thumb_rect()
        assert sb.thumb_rect.height >= sb.min_thumb_size

    def test_thumb_fills_track_when_content_fits(self):
        sb = Scrollbar(content_size=100, viewport_size=100, max_scroll=0, scroll_offset=0)
        sb._track_length = 300
        sb.height = 300
        sb._update_thumb_rect()
        assert sb.thumb_rect.height == 0


class TestScrollbarAutoHide:
    """AUTO 模式自动隐藏：延迟 timer 触发 + 动画系统驱动淡出。"""

    def test_notify_scroll_active_starts_hold_timer(self):
        root = _MockRoot()
        sb = Scrollbar(mode=ScrollbarMode.AUTO)
        sb.parent = root
        sb.notify_scroll_active()
        root.timer_manager.set_timer.assert_called_once()
        assert sb._auto_visible is True
        assert sb._opacity == 1.0

    def test_auto_hide_delay_starts_fade_animation(self):
        root = _MockRoot()
        sb = Scrollbar(mode=ScrollbarMode.AUTO)
        sb.parent = root
        sb.notify_scroll_active()
        sb._on_auto_hide_delay()
        assert sb._fade_ctrl.is_running is True
        root.animation_manager.register.assert_called_once_with(sb._fade_ctrl)

    def test_fade_progressively_ramps_opacity_down(self):
        root = _MockRoot()
        sb = Scrollbar(mode=ScrollbarMode.AUTO)
        sb.parent = root
        sb.notify_scroll_active()
        sb._on_auto_hide_delay()
        # 动画起点仍完全显示
        assert sb._opacity == 1.0

        sb._fade_ctrl.on_animation_frame(AnimationFrame(timestamp=0, delta_time=sb._FADE_DURATION / 2))
        assert 0.0 < sb._opacity < 1.0

        sb._fade_ctrl.on_animation_frame(AnimationFrame(timestamp=0, delta_time=sb._FADE_DURATION))
        assert sb._opacity == 0.0
        assert sb._auto_visible is False
        assert sb._fade_ctrl.is_animation_active() is False

    def test_scroll_during_fade_restores_opacity(self):
        root = _MockRoot()
        sb = Scrollbar(mode=ScrollbarMode.AUTO)
        sb.parent = root
        sb.notify_scroll_active()
        sb._on_auto_hide_delay()
        sb._fade_ctrl.on_animation_frame(AnimationFrame(timestamp=0, delta_time=sb._FADE_DURATION / 2))
        assert sb._opacity < 1.0

        sb.notify_scroll_active()
        assert sb._opacity == 1.0
        assert sb._fade_ctrl.is_animation_active() is False
        # 第一次 notify + 本次 notify 各调度一次停留 timer
        assert root.timer_manager.set_timer.call_count == 2

    def test_auto_hide_delay_without_animation_env_hides_directly(self):
        sb = Scrollbar(mode=ScrollbarMode.AUTO)
        sb._auto_visible = True
        sb._opacity = 1.0
        sb._on_auto_hide_delay()
        assert sb._auto_visible is False
        assert sb._opacity == 0.0

    def test_auto_hide_delay_ignores_non_auto_mode(self):
        sb = Scrollbar(mode=ScrollbarMode.ALWAYS)
        sb._auto_visible = True
        sb._on_auto_hide_delay()
        assert sb._auto_visible is True
        assert sb._opacity == 1.0
        assert sb._fade_ctrl.is_animation_active() is False

    def test_mode_switch_during_fade_restores_opacity(self):
        root = _MockRoot()
        sb = Scrollbar(mode=ScrollbarMode.AUTO)
        sb.parent = root
        sb.notify_scroll_active()
        sb._on_auto_hide_delay()
        sb._fade_ctrl.on_animation_frame(AnimationFrame(timestamp=0, delta_time=sb._FADE_DURATION / 2))
        assert sb._opacity < 1.0

        # 淡出期间切到 ALWAYS：下一动画帧停止动画并恢复完全显示，避免半透明卡死
        sb.mode = ScrollbarMode.ALWAYS
        sb._fade_ctrl.on_animation_frame(AnimationFrame(timestamp=0, delta_time=0.01))
        assert sb._fade_ctrl.is_animation_active() is False
        assert sb._opacity == 1.0

    def test_on_unmount_stops_fade_and_unregisters(self):
        root = _MockRoot()
        sb = Scrollbar(mode=ScrollbarMode.AUTO)
        sb.parent = root
        sb.notify_scroll_active()
        sb._on_auto_hide_delay()
        sb.on_unmount()
        assert sb._fade_ctrl.is_animation_active() is False
        root.animation_manager.unregister.assert_called_once_with(sb._fade_ctrl)


class TestScrollbarFadeRendering:
    """淡出必须走画布 alpha 渐隐，不得把低 alpha 基色 token 变成不透明色块。"""

    def _render(self, opacity: float):
        sb = Scrollbar(mode=ScrollbarMode.AUTO)
        sb.width, sb.height = 8, 300
        sb.max_scroll, sb.viewport_size, sb.content_size = 100, 300, 500
        sb._track_length = 300
        sb._update_thumb_rect()
        sb._auto_visible = True
        sb._opacity = opacity
        ctx = HeadlessGraphicsContext()
        sb.render(ctx)
        return ctx

    def test_fade_keeps_token_colors_and_sets_global_opacity(self):
        ctx = self._render(0.5)
        theme = theme_manager.current_theme
        fills = [c["fill"] for c in ctx.calls if c["method"] == "draw_rectangle"]
        # 轨道 + 滑块保留 token 原始 alpha，不因淡出被抹成不透明基色（亮色主题=黑条）
        assert fills == [theme.fill_tertiary, theme.fill_secondary]
        assert ctx.opacity == 0.5

    def test_full_opacity_draws_opaque_without_global_opacity(self):
        ctx = self._render(1.0)
        assert ctx.method_count("set_opacity") == 0
        fills = [c["fill"] for c in ctx.calls if c["method"] == "draw_rectangle"]
        assert fills == [theme_manager.current_theme.fill_tertiary, theme_manager.current_theme.fill_secondary]


class TestScrollbarShiftWheel:
    def test_horizontal_shift_wheel_scrolls_right(self):
        received = []
        sb = Scrollbar(orientation="horizontal", max_scroll=100, on_scroll=received.append)
        event = MouseInputEvent(
            EventType.MOUSE_WHEEL, MouseEvent(0, 0, wheel_delta=-120, shift=True)
        )
        sb._on_mouse_wheel(event)
        assert received == [40]

    def test_horizontal_native_wheel_scrolls_right(self):
        received = []
        sb = Scrollbar(orientation="horizontal", max_scroll=100, on_scroll=received.append)
        event = MouseInputEvent(
            EventType.MOUSE_WHEEL, MouseEvent(0, 0, wheel_delta_horizontal=120)
        )
        sb._on_mouse_wheel(event)
        assert received == [40]

    def test_vertical_shift_wheel_does_not_scroll(self):
        received = []
        sb = Scrollbar(orientation="vertical", max_scroll=100, on_scroll=received.append)
        event = MouseInputEvent(
            EventType.MOUSE_WHEEL, MouseEvent(0, 0, wheel_delta=-120, shift=True)
        )
        sb._on_mouse_wheel(event)
        assert received == []
