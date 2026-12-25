"""IRenderer 接口契约（headless / headless_layered / d2d 参数化）"""

import pytest

from lyncui.core import Font, Rect
from lyncui.platform.rendering import BASE_LAYER, IRenderer
from tests._image_data import make_bmp, make_png


class TestRendererContract:
    def test_subclass_and_no_abstract_left(self, renderer):
        assert isinstance(renderer, IRenderer)
        assert not type(renderer).__abstractmethods__
        # create_context 已从接口移除（独立上下文统一走 create_measure_context）
        assert not hasattr(IRenderer, "create_context")

    def test_measure_text_returns_floats(self, renderer):
        width, height = renderer.measure_text("Hello世界", Font(size=14))
        assert isinstance(width, float) and isinstance(height, float)
        assert width > 0 and height > 0

    def test_measure_image_png_bmp(self, renderer):
        assert renderer.measure_image(make_png(64, 32)) == (64.0, 32.0)
        assert renderer.measure_image(make_bmp(9, 5)) == (9.0, 5.0)
        assert renderer.measure_image(b"not an image") == (0.0, 0.0)

    def test_measure_image_cached_deterministic(self, renderer):
        data = make_png(20, 10)
        assert renderer.measure_image(data) == renderer.measure_image(data)

    def test_get_client_rect_returns_rect(self, renderer):
        rect = renderer.get_client_rect(0)
        assert isinstance(rect, Rect)
        assert rect.width >= 0 and rect.height >= 0

    def test_set_window_scale_factor_no_crash(self, renderer):
        renderer.set_window_scale_factor(0, 1.5)
        renderer.set_window_scale_factor(0, 1.0)

    def test_performance_stats_keys(self, renderer):
        stats = renderer.get_performance_stats()
        assert isinstance(stats, dict)
        assert {"fps", "frame_time_ms", "draw_calls"} <= set(stats)

    def test_performance_stats_reflect_frame(self, renderer, backend):
        if backend != "headless":
            pytest.skip("仅 headless 记录后端可断言帧统计（D2D 需真实窗口）")
        from lyncui.core import Color

        context = renderer.begin_paint(0)
        context.draw_rectangle(Rect(0, 0, 10, 5), fill_color=Color(0, 0, 0))
        renderer.end_paint(0, context)

        stats = renderer.get_performance_stats()
        assert stats["draw_calls"] == 1
        assert stats["frame_time_ms"] >= 0.0
        assert stats["fps"] >= 0.0

    def test_dpi_scale_propagates_to_client_rect(self, renderer):
        if not hasattr(renderer, "set_dpi_scale"):
            pytest.skip("该后端不支持运行时 DPI 注入（D2D 由真实窗口 WM_DPICHANGED 覆盖）")
        base = renderer.get_client_rect(0)
        renderer.set_dpi_scale(2.0)
        scaled = renderer.get_client_rect(0)
        assert scaled.width == base.width * 2
        assert scaled.height == base.height * 2
        renderer.set_dpi_scale(1.0)

    def test_measure_context_roundtrip(self, renderer):
        context = renderer.create_measure_context(0)
        assert context is not None
        width, height = context.measure_text("abc", Font(size=14))
        assert width > 0 and height > 0
        renderer.release_measure_context(0, context)

    def test_layered_protocol_semantics(self, renderer):
        """分层协议：单层后端安全回退；分层后端（headless 模拟）验证脏状态语义。"""
        if not renderer.supports_layers:
            # mark_* / begin_layered_frame / end_layered_frame 默认 no-op（幂等）
            renderer.mark_layer_dirty(0, BASE_LAYER)
            renderer.mark_layer_dirty(0, BASE_LAYER, Rect(0, 0, 10, 10))  # 脏区提示被忽略
            renderer.mark_all_layers_dirty(0)
            renderer.begin_layered_frame(0, [BASE_LAYER])
            # 默认单层语义：任何组都"需要绘制"
            assert renderer.should_paint_layer(0, BASE_LAYER) is True
            # begin/end_paint_layer 默认委托单层路径（无窗口句柄也应安全返回上下文）
            context = renderer.begin_paint_layer(0, BASE_LAYER)
            assert context is not None
            renderer.end_paint_layer(0, BASE_LAYER, context)
            renderer.end_layered_frame(0)
            return

        assert renderer.supports_layers is True
        # 新建组首帧必须绘制
        renderer.begin_layered_frame(0, [BASE_LAYER])
        assert renderer.should_paint_layer(0, BASE_LAYER) is True
        context = renderer.begin_paint_layer(0, BASE_LAYER)
        assert context is not None
        context.draw_rectangle(Rect(0, 0, 10, 5))
        renderer.end_paint_layer(0, BASE_LAYER, context)
        renderer.end_layered_frame(0)

        # 干净组跳过；新帧声明同一组为幂等
        renderer.begin_layered_frame(0, [BASE_LAYER])
        assert renderer.should_paint_layer(0, BASE_LAYER) is False

        # 脏标记 → 下一帧重绘
        renderer.mark_layer_dirty(0, BASE_LAYER)
        renderer.begin_layered_frame(0, [BASE_LAYER])
        assert renderer.should_paint_layer(0, BASE_LAYER) is True

        # mark_all_layers_dirty 对全部已建立组生效
        renderer.end_paint_layer(0, BASE_LAYER, context)
        renderer.end_layered_frame(0)
        renderer.mark_all_layers_dirty(0)
        renderer.begin_layered_frame(0, [BASE_LAYER])
        assert renderer.should_paint_layer(0, BASE_LAYER) is True

    def test_base_layer_token(self):
        assert repr(BASE_LAYER) == "BASE_LAYER"
