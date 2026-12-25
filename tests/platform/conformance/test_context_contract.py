"""IGraphicsContext 接口契约（headless 与 d2d 双后端参数化）"""

import pytest

from lyncui.core import Color, Font, Rect
from lyncui.platform.rendering import IGraphicsContext, ImageDrawResult, Path


class TestContextContract:
    def test_subclass_and_no_abstract_left(self, context):
        assert isinstance(context, IGraphicsContext)
        assert not type(context).__abstractmethods__

    def test_draw_calls_are_observable(self, context, backend):
        """记录后端必须真实记录绘制参数（不再是 no-op 断言）。"""
        if backend == "d2d":
            pytest.skip("D2D conformance context 无渲染目标（draw 为安全 no-op）；像素输出由 T5.3 真实窗口覆盖")
        context.draw_rectangle(Rect(0, 0, 10, 5), fill_color=Color(1, 2, 3))
        context.draw_text("hi", Rect(0, 0, 10, 10), Font(size=14), Color(0, 0, 0))
        rects = context.find_calls("draw_rectangle")
        assert len(rects) == 1
        assert rects[0]["rect"].width == 10
        assert context.texts() == ["hi"]
        assert context.method_count("draw_text") == 1

    def test_dpi_scale_visible_on_context(self, context):
        if not (hasattr(context, "dpi_scale") and hasattr(context, "set_dpi_scale")):
            pytest.skip("仅 headless 记录 context 支持运行时 DPI 注入")
        assert context.dpi_scale > 0
        context.set_dpi_scale(2.0)
        assert context.dpi_scale == 2.0
        assert context.to_physical(10) == 20.0

    def test_measure_text_returns_positive_floats(self, context):
        width, height = context.measure_text("Hello世界", Font(size=14))
        assert isinstance(width, float) and isinstance(height, float)
        assert width > 0 and height > 0

    def test_measure_text_empty(self, context):
        width, height = context.measure_text("", Font(size=14))
        assert width == 0
        assert isinstance(height, float)

    def test_measure_text_deterministic(self, context):
        font = Font(size=16)
        assert context.measure_text("Hello世界", font) == context.measure_text("Hello世界", font)

    def test_measure_text_cumulative(self, context):
        widths = context.measure_text_cumulative("abc", Font(size=14))
        assert len(widths) == 4
        assert widths[0] == 0
        assert widths[-1] >= widths[0]
        assert all(isinstance(v, float) for v in widths)

    def test_create_path_returns_path(self, context):
        path = context.create_path()
        assert isinstance(path, Path)
        path.dispose()

    def test_draw_path_rejects_foreign_path(self, context):
        """每个后端只接受自家 create_path 产出的 Path，异构 Path 必须显式报错。"""
        import sys

        from lyncui.platform.headless import HeadlessPath

        if type(context).__name__ == "D2DGraphicsContext":
            foreign = HeadlessPath()
        else:
            if sys.platform != "win32":
                pytest.skip("需要另一后端（Windows D2D）的 Path 作为异构样本")
            from lyncui.platform.windows import d2d_renderer as d2d

            if not d2d.initialize_direct2d():
                pytest.skip("Direct2D 不可用")
            foreign = d2d.D2DPath()

        try:
            with pytest.raises(TypeError):
                context.draw_path(foreign, fill_color=Color(0, 0, 0))
            with pytest.raises(TypeError):
                context.clip_path(foreign)
        finally:
            foreign.dispose()

    def test_draw_smoke_never_raises(self, context):
        """全量绘制/状态/裁剪/变换方法在无目标状态下必须安全调用。"""
        rect = Rect(0, 0, 40, 20)
        font = Font(size=14)
        color = Color(0, 0, 0)

        context.clear(color)
        context.draw_rectangle(rect, fill_color=color, border_color=color, radius=2)
        context.draw_rectangle(rect, fill_color=color, dash=True)
        context.draw_text("hello", rect, font, color)
        context.draw_ellipse(rect, color, border_color=color)
        context.draw_arc(rect, 0, 90, color, 2)
        context.draw_line(0, 0, 10, 10, color, 1)
        context.draw_polygon([(0, 0), (10, 0), (5, 10)], fill_color=color, border_color=color)
        context.draw_bezier((0, 0), (1, 1), (2, 2), (3, 3), color)
        context.draw_image(b"not-an-image", rect)
        context.draw_gradient_rect(rect, start_color=color, end_color=color)
        context.draw_gradient_rect(rect, colors=[color, color], angle=45)
        context.draw_radial_gradient(rect, color, color)
        context.draw_blurred_rect(rect, 4, color)
        context.draw_glow_effect(10, 10, 8, color)
        context.draw_shadow(rect, color)

        context.set_opacity(0.5)
        context.rotate(15, 1, 1)
        context.translate(1, 2)
        context.scale(1.1, 1.1)
        context.set_transform(1, 0, 0, 1, 0, 0)

        context.save()
        context.save_clip()
        context.clip_rect(0, 0, 10, 10)
        path = context.create_path()
        path.move_to(0, 0)
        path.line_to(5, 5)
        path.arc_to(rect, 0, 90)
        path.bezier_to(1, 1, 2, 2, 3, 3)
        path.add_rect(rect, 2)
        path.add_ellipse(rect)
        path.add_polygon([(0, 0), (2, 0)])
        path.close()
        context.draw_path(path, fill_color=color, border_color=color)
        context.clip_path(path)
        context.restore_clip()
        context.restore()
        path.dispose()
        context.dispose()

    def test_draw_image_returns_result(self, context):
        """draw_image 必须回传 ImageDrawResult（错误通道），供组件回退占位。"""
        result = context.draw_image(b"not-an-image", Rect(0, 0, 20, 20))
        assert isinstance(result, ImageDrawResult)
        assert isinstance(result.ok, bool)
        assert isinstance(result.reason, str)
