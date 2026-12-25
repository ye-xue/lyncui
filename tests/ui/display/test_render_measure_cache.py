"""P1-4: 渲染阶段测量移出与文本缓存失效测试

覆盖：
- Text / Button / Divider 的 render() 不调用 context.measure_text（0 次平台测量）
- 文本测量缓存（行高 / 文本尺寸 / 文字度量）在布局阶段构建
- DPI / 主题变化通过 `_force_remeasure` 清理缓存并重新测量
"""

from unittest.mock import MagicMock

from lyncui.ui import BoxConstraints, Button, Divider, Text, Window
from lyncui.ui.enums import DividerOrientation


class TestRenderDoesNotMeasure:
    def test_text_render_no_measure(self):
        text = Text(text="Hello\nWorld 测试")
        text.layout(BoxConstraints(0, 300, 0, 200))

        ctx = MagicMock()
        text.render(ctx)

        assert ctx.measure_text.call_count == 0
        assert ctx.draw_text.call_count >= 1

    def test_text_render_with_selection_no_measure(self):
        text = Text(text="Hello World")
        text.layout(BoxConstraints(0, 300, 0, 200))
        text.selection_start = 0
        text.selection_end = 5

        ctx = MagicMock()
        text.render(ctx)

        assert ctx.measure_text.call_count == 0

    def test_button_render_no_measure(self):
        button = Button(text="确定")
        button.layout(BoxConstraints(0, 300, 0, 100))

        ctx = MagicMock()
        button.render(ctx)

        assert ctx.measure_text.call_count == 0
        assert ctx.draw_text.call_count == 1

    def test_divider_horizontal_render_no_measure(self):
        divider = Divider(title="分割")
        divider.layout(BoxConstraints(0, 300, 0, 100))

        ctx = MagicMock()
        divider.render(ctx)

        assert ctx.measure_text.call_count == 0

    def test_divider_vertical_render_no_measure(self):
        divider = Divider(orientation=DividerOrientation.VERTICAL, title="分割")
        divider.layout(BoxConstraints(0, 300, 0, 100))

        ctx = MagicMock()
        divider.render(ctx)

        assert ctx.measure_text.call_count == 0


class TestMeasureCacheBuiltInLayout:
    def test_text_line_heights_cached(self):
        text = Text(text="A\nB\n")
        text.layout(BoxConstraints(0, 300, 0, 200))

        assert len(text._line_heights) == 3  # 'A' / 'B' / ''
        assert all(h > 0 for h in text._line_heights)

    def test_button_text_size_cached(self):
        button = Button(text="OK")
        button.layout(BoxConstraints(0, 300, 0, 100))

        assert button._text_size is not None
        assert button._text_size[0] > 0

    def test_divider_text_metrics_cached(self):
        divider = Divider(title="x")
        divider.layout(BoxConstraints(0, 300, 0, 100))

        assert divider._text_metrics is not None


class TestForceRemeasureCacheInvalidation:
    def test_theme_change_clears_caches_and_remeasures(self, headless_runner):
        text = Text(text="hello")
        win = Window(title="t", width=300, height=200, child=text)
        runner = headless_runner(win)
        runner.pump_frame()

        assert text._measured_size is not None

        win._on_theme_changed("dark")
        assert win._force_remeasure is True

        runner.pump_frame()
        assert win._force_remeasure is False
        assert text._measured_size is not None  # 重新测量并缓存

    def test_dpi_change_triggers_remeasure(self, headless_runner):
        text = Text(text="hello")
        win = Window(title="t", width=300, height=200, child=text)
        runner = headless_runner(win)
        runner.pump_frame()

        text._measured_size = (1234.0, 1234.0)  # 模拟旧缓存
        runner.set_dpi_scale(1.5)
        assert win._force_remeasure is True

        runner.pump_frame()
        assert win._force_remeasure is False
        assert text._measured_size != (1234.0, 1234.0)

    def test_scale_factor_change_clears_caches(self, headless_runner):
        text = Text(text="hello")
        win = Window(title="t", width=300, height=200, child=text)
        runner = headless_runner(win)
        runner.pump_frame()

        text._measured_size = (1234.0, 1234.0)
        win._scale_factor = 1.0  # 初始值；触发 setter 需要 platform window
        win.scale_factor = 1.25

        assert text._measured_size is None
