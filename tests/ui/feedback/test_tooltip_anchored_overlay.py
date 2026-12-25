"""Tooltip 锚定浮层回归（T2.4）：定位 / 翻转 / 手动点锚点 / 尺寸 / 碰撞裁剪。"""

import pytest

from lyncui.core import Font
from lyncui.core.events import EventType
from lyncui.core.text_utils import estimate_text_width
from lyncui.ui import Container, Padding, Tooltip, Window


def _make(headless_runner, tooltip, *, width=400, height=300, x=0, y=0):
    holder = Padding(padding=(x, y, 0, 0), child=tooltip)
    window = Window(title="tooltip", width=width, height=height, children=[holder])
    runner = headless_runner(window)
    runner.pump_frame()
    return window, runner


def _settle(window):
    """立即收尾显隐动画：zoom-big-fast 退场 settled 后才从宿主 release。"""
    window.animation_manager.finish_all()


class TestTooltipAnchoredOverlay:
    def test_auto_mode_anchors_above_host_and_centers(self, headless_runner):
        tooltip = Tooltip(title="提示文字", child=Container(width=80, height=24))
        window, runner = _make(headless_runner, tooltip, x=160, y=120)
        host_x, host_y = tooltip.get_absolute_position()

        tooltip.show()
        runner.pump_frame()
        bubble = tooltip._overlay

        assert bubble is not None
        assert bubble.visible is True
        # TOP：气泡底边 = 宿主顶边 - 间距；水平以宿主中心对齐
        assert abs((bubble.offset_y + bubble.height) - (host_y - tooltip.BUBBLE_GAP)) < 1e-6
        assert abs((bubble.offset_x + bubble.width / 2) - (host_x + tooltip.width / 2)) < 1e-6
        assert bubble.width == tooltip._tooltip_width
        assert bubble.height == tooltip._tooltip_height

    def test_manual_mode_anchors_to_point(self, headless_runner):
        tooltip = Tooltip(title="提示文字")
        window, runner = _make(headless_runner, tooltip)

        tooltip.show(200, 150)
        runner.pump_frame()
        bubble = tooltip._overlay

        assert bubble is not None
        assert abs((bubble.offset_y + bubble.height) - (150 - tooltip.BUBBLE_GAP)) < 1e-6
        assert abs((bubble.offset_x + bubble.width / 2) - 200) < 1e-6

        # 更新锚点：气泡跟随新位置（不再手工 clamp 坐标）
        tooltip.show(120, 180)
        runner.pump_frame()
        assert abs((bubble.offset_y + bubble.height) - (180 - tooltip.BUBBLE_GAP)) < 1e-6
        assert abs((bubble.offset_x + bubble.width / 2) - 120) < 1e-6

    def test_flip_when_no_space_on_preferred_side(self, headless_runner):
        tooltip = Tooltip(
            title="提示文字", child=Container(width=80, height=24), placement="bottom"
        )
        window, runner = _make(headless_runner, tooltip, width=400, height=120, x=100, y=90)
        host_x, host_y = tooltip.get_absolute_position()

        tooltip.show()
        runner.pump_frame()
        bubble = tooltip._overlay

        assert bubble is not None
        layer = window.overlay_host.layer_for(bubble)
        assert layer is not None
        # 下方空间不足 → 翻转到宿主上方
        assert bubble.offset_y + bubble.height <= host_y
        assert layer.resolved_side.value == "top"

    def test_resize_repositions_bubble(self, headless_runner):
        tooltip = Tooltip(title="提示文字", child=Container(width=80, height=24))
        window, runner = _make(headless_runner, tooltip, x=280, y=120)
        tooltip.show()
        runner.pump_frame()
        bubble = tooltip._overlay

        assert bubble is not None
        before_x = bubble.offset_x
        runner.resize(200, 300)
        runner.pump_frame()

        assert bubble.offset_x != before_x
        assert bubble.offset_x >= tooltip.VIEWPORT_MARGIN
        assert bubble.offset_x + bubble.width <= 200 - tooltip.VIEWPORT_MARGIN + 1e-6

    def test_bubble_is_not_interactive_and_does_not_block_content(self, headless_runner):
        content = Container(width=400, height=300)
        tooltip = Tooltip(title="提示文字")
        window = Window(title="tooltip", width=400, height=300, children=[content, tooltip])
        runner = headless_runner(window)
        runner.pump_frame()

        tooltip.show(200, 150)
        runner.pump_frame()
        bubble = tooltip._overlay
        assert bubble is not None

        cx = int(bubble.offset_x + bubble.width / 2)
        cy = int(bubble.offset_y + bubble.height / 2)
        assert window.find_component_at(cx, cy) is content

    def test_paint_bounds_cover_arrow_overhang(self, headless_runner):
        tooltip = Tooltip(title="提示文字", child=Container(width=80, height=24))
        window, runner = _make(headless_runner, tooltip, x=100, y=100)
        tooltip.show()
        runner.pump_frame()
        bubble = tooltip._overlay
        assert bubble is not None

        bx, by, bw, bh = bubble.paint_bounds()
        # TOP 气泡箭头向下伸出布局矩形（间距 + 箭头）
        assert by <= 0
        assert by + bh >= bubble.height + tooltip.BUBBLE_GAP
        assert bx <= 0 and bx + bw >= bubble.width

    def test_hide_removes_overlay_and_reopens(self, headless_runner):
        tooltip = Tooltip(title="提示文字", child=Container(width=80, height=24))
        window, runner = _make(headless_runner, tooltip)

        tooltip.show()
        runner.pump_frame()
        bubble = tooltip._overlay
        assert bubble is not None and window.overlays == (bubble,)

        tooltip.hide()
        runner.pump_frame()
        # 退场动画（zoom-big-fast 0.1s）期间条目保留在栈内，settled 后才 release
        _settle(window)
        runner.pump_frame()
        assert window.overlays == ()
        assert bubble.visible is False

        tooltip.show()
        runner.pump_frame()
        assert window.overlays == (bubble,)
        assert bubble.visible is True

    def test_outside_click_does_not_dismiss_tooltip(self, headless_runner):
        handled = []
        content = Container(width=400, height=300)
        content.on(EventType.MOUSE_DOWN, lambda event: handled.append("down"))
        tooltip = Tooltip(title="提示文字", child=Container(width=80, height=24))
        window = Window(title="tooltip", width=400, height=300, children=[content, tooltip])
        runner = headless_runner(window)
        runner.pump_frame()

        tooltip.show()
        runner.pump_frame()
        assert tooltip._visible_tooltip is True

        # Tooltip 不拦截外点：事件正常派发到内容区，气泡保持显示
        runner.dispatch_mouse(EventType.MOUSE_DOWN, 350, 250)
        assert handled == ["down"]
        assert tooltip._visible_tooltip is True

    def test_width_follows_renderer_measured_text(self, headless_runner):
        """气泡宽度取真实字体度量，而非估算值（估算偏差会让单行文字偏左）。"""
        content = "hello world"
        tooltip = Tooltip(title=content, child=Container(width=80, height=24))
        _window, runner = _make(headless_runner, tooltip, x=100, y=120)
        tooltip.show()
        runner.pump_frame()

        font = Font(size=tooltip.effective_font_size, weight=400)
        with tooltip.measure_context() as ctx:
            measured_w = float(ctx.measure_text(content, font)[0])
        assert tooltip._tooltip_width == pytest.approx(measured_w + tooltip.effective_padding_h * 2)

        estimated_w = estimate_text_width(content, tooltip.effective_font_size)
        assert tooltip._tooltip_width != pytest.approx(
            estimated_w + tooltip.effective_padding_h * 2
        )

    def test_text_uses_full_line_box(self, headless_runner):
        """文本矩形取整行行高：draw_text 在矩形内垂直居中，否则文字偏上。"""
        tooltip = Tooltip(title="提示", child=Container(width=60, height=20))
        _window, runner = _make(headless_runner, tooltip, x=100, y=120)
        tooltip.show()
        ctx = runner.pump_frame()

        call = ctx.find(lambda c: c["method"] == "draw_text" and c["text"] == "提示")
        assert call is not None
        font_size = tooltip.effective_font_size
        line_height = max(font_size * 1.5, font_size + 6)
        assert call["rect"].height == pytest.approx(line_height)
        # 气泡内上下留白对称
        assert call["rect"].y == pytest.approx(tooltip.effective_padding_v)
        assert tooltip._tooltip_height - (call["rect"].y + call["rect"].height) == pytest.approx(
            tooltip.effective_padding_v
        )

    def test_long_content_wraps_within_viewport(self, headless_runner):
        text = "这是一段很长很长的提示文字" * 6
        tooltip = Tooltip(title=text, child=Container(width=80, height=24))
        window, runner = _make(headless_runner, tooltip, width=240, height=300, x=40, y=120)
        tooltip.show()
        runner.pump_frame()
        bubble = tooltip._overlay
        assert bubble is not None

        assert bubble.width <= window.width - 2 * tooltip.VIEWPORT_MARGIN
        assert len(tooltip._tooltip_lines) > 1
        assert "".join(tooltip._tooltip_lines) == text
