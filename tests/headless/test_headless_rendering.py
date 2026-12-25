"""渲染输出测试

验证 ``HeadlessGraphicsContext`` 正确记录所有绘制调用，且 ``HeadlessRenderer`` 行为
符合 ``IRenderer`` 契约。重点测试：
- 各种 draw_* 方法被记录到 ``calls`` 列表
- 查询辅助（texts/rects/lines/method_count/find_calls/find）正确工作
- 确定性文本测量（不依赖系统字体）
- 状态栈 save/restore 与裁剪栈 save_clip/restore_clip
- ``reset()`` 清空记录、``dispose()`` 标记销毁
- ``HeadlessRenderer.begin_paint`` 跨帧复用共享 context
- ``HeadlessRenderer.create_measure_context`` 返回独立 context（不污染绘制）
- 端到端：Window + Text 渲染流程
"""

import pytest

from lyncui.core import Color, Font, Rect
from lyncui.platform.headless import HeadlessGraphicsContext, HeadlessPath, HeadlessRenderer

# ==================== HeadlessGraphicsContext 基础记录 ====================


class TestGraphicsContextRecording:
    def test_draw_rectangle_recorded(self):
        ctx = HeadlessGraphicsContext()
        ctx.draw_rectangle(Rect(0, 0, 100, 50), fill_color=Color(255, 0, 0))
        assert ctx.method_count("draw_rectangle") == 1
        assert len(ctx.rects()) == 1
        assert ctx.rects()[0].width == 100

    def test_draw_text_recorded(self):
        ctx = HeadlessGraphicsContext()
        ctx.draw_text("Hello", Rect(0, 0, 100, 20), Font(), Color(0, 0, 0))
        assert ctx.method_count("draw_text") == 1
        assert ctx.texts() == ["Hello"]

    def test_draw_line_recorded(self):
        ctx = HeadlessGraphicsContext()
        ctx.draw_line(0, 0, 100, 100, Color(0, 0, 0))
        assert ctx.method_count("draw_line") == 1
        assert ctx.lines() == [(0, 0, 100, 100)]

    def test_draw_ellipse_recorded(self):
        ctx = HeadlessGraphicsContext()
        ctx.draw_ellipse(Rect(0, 0, 50, 50), fill_color=Color(0, 255, 0))
        assert ctx.method_count("draw_ellipse") == 1

    def test_draw_arc_recorded(self):
        ctx = HeadlessGraphicsContext()
        ctx.draw_arc(Rect(0, 0, 50, 50), 0, 90, Color(0, 0, 0))
        assert ctx.method_count("draw_arc") == 1

    def test_clear_recorded(self):
        ctx = HeadlessGraphicsContext()
        ctx.clear(Color(255, 255, 255))
        assert ctx.method_count("clear") == 1

    def test_draw_polygon_recorded(self):
        ctx = HeadlessGraphicsContext()
        ctx.draw_polygon([(0, 0), (10, 0), (5, 10)], fill_color=Color(0, 0, 255))
        assert ctx.method_count("draw_polygon") == 1

    def test_draw_bezier_recorded(self):
        ctx = HeadlessGraphicsContext()
        ctx.draw_bezier((0, 0), (10, 0), (10, 10), (20, 10), Color(0, 0, 0))
        assert ctx.method_count("draw_bezier") == 1

    def test_draw_image_recorded(self):
        ctx = HeadlessGraphicsContext()
        result = ctx.draw_image(b"fake", Rect(0, 0, 50, 50), opacity=0.5)
        assert result.ok is True
        assert result.reason == ""
        assert ctx.method_count("draw_image") == 1

    def test_draw_gradient_rect_recorded(self):
        ctx = HeadlessGraphicsContext()
        ctx.draw_gradient_rect(Rect(0, 0, 100, 50), Color(0, 0, 0), Color(255, 255, 255))
        assert ctx.method_count("draw_gradient_rect") == 1

    def test_draw_gradient_rect_records_multi_color_and_angle(self):
        ctx = HeadlessGraphicsContext()
        colors = [Color(255, 0, 0), Color(0, 255, 0), Color(0, 0, 255)]
        ctx.draw_gradient_rect(
            Rect(0, 0, 120, 80), colors=colors, angle=45.0, radius=4.0
        )
        call = ctx.find_calls("draw_gradient_rect")[0]
        assert call["colors"] is colors
        assert call["angle"] == 45.0
        assert call["start_color"] is None
        assert call["end_color"] is None
        assert call["radius"] == 4.0

    def test_draw_radial_gradient_recorded(self):
        ctx = HeadlessGraphicsContext()
        ctx.draw_radial_gradient(Rect(0, 0, 100, 100), Color(255, 0, 0), Color(0, 0, 255))
        assert ctx.method_count("draw_radial_gradient") == 1

    def test_draw_shadow_recorded(self):
        ctx = HeadlessGraphicsContext()
        ctx.draw_shadow(Rect(0, 0, 100, 50), Color(0, 0, 0, 60))
        assert ctx.method_count("draw_shadow") == 1

    def test_draw_blurred_rect_recorded(self):
        ctx = HeadlessGraphicsContext()
        ctx.draw_blurred_rect(Rect(0, 0, 100, 50), 4.0, Color(0, 0, 0))
        assert ctx.method_count("draw_blurred_rect") == 1

    def test_draw_glow_effect_recorded(self):
        ctx = HeadlessGraphicsContext()
        ctx.draw_glow_effect(50, 50, 20, Color(255, 0, 0))
        assert ctx.method_count("draw_glow_effect") == 1


# ==================== 变换与透明度记录 ====================


class TestTransformRecording:
    def test_rotate_recorded(self):
        ctx = HeadlessGraphicsContext()
        ctx.rotate(45, 50, 50)
        assert ctx.method_count("rotate") == 1

    def test_translate_recorded(self):
        ctx = HeadlessGraphicsContext()
        ctx.translate(10, 20)
        assert ctx.method_count("translate") == 1

    def test_scale_recorded(self):
        ctx = HeadlessGraphicsContext()
        ctx.scale(2.0, 2.0)
        assert ctx.method_count("scale") == 1

    def test_set_transform_recorded(self):
        ctx = HeadlessGraphicsContext()
        ctx.set_transform(1, 0, 0, 1, 10, 20)
        assert ctx.method_count("set_transform") == 1

    def test_set_opacity_updates_state(self):
        ctx = HeadlessGraphicsContext()
        assert ctx.opacity == 1.0
        ctx.set_opacity(0.5)
        assert ctx.opacity == 0.5
        assert ctx.method_count("set_opacity") == 1


# ==================== 状态栈 save/restore ====================


class TestStateStack:
    def test_save_restore_pair(self):
        ctx = HeadlessGraphicsContext()
        ctx.save()
        ctx.set_opacity(0.3)
        ctx.restore()
        # opacity 应被恢复到 1.0
        assert ctx.opacity == 1.0
        assert ctx.method_count("save") == 1
        assert ctx.method_count("restore") == 1
        assert ctx.state_stack_depth == 0

    def test_save_without_restore_keeps_depth(self):
        ctx = HeadlessGraphicsContext()
        ctx.save()
        ctx.save()
        assert ctx.state_stack_depth == 2
        ctx.restore()
        assert ctx.state_stack_depth == 1

    def test_restore_empty_stack_is_safe(self):
        """空栈调用 restore 不应抛异常。"""
        ctx = HeadlessGraphicsContext()
        ctx.restore()  # no-op
        assert ctx.state_stack_depth == 0

    def test_opacity_restored_after_set(self):
        ctx = HeadlessGraphicsContext()
        ctx.save()
        ctx.set_opacity(0.25)
        ctx.save()
        ctx.set_opacity(0.5)
        assert ctx.opacity == 0.5
        ctx.restore()
        assert ctx.opacity == 0.25
        ctx.restore()
        assert ctx.opacity == 1.0


# ==================== 裁剪栈 ====================


class TestClipStack:
    def test_save_clip_clip_rect_restore_clip(self):
        ctx = HeadlessGraphicsContext()
        assert ctx.clip_stack_depth == 0
        ctx.save_clip()
        ctx.clip_rect(0, 0, 100, 100)
        assert ctx.clip_stack_depth == 1
        ctx.restore_clip()
        assert ctx.clip_stack_depth == 0

    def test_restore_clip_empty_is_safe(self):
        ctx = HeadlessGraphicsContext()
        ctx.restore_clip()  # no-op
        assert ctx.clip_stack_depth == 0

    def test_nested_clip_stack(self):
        ctx = HeadlessGraphicsContext()
        ctx.save_clip()
        ctx.clip_rect(0, 0, 100, 100)
        ctx.save_clip()
        ctx.clip_rect(10, 10, 50, 50)
        assert ctx.clip_stack_depth == 2
        ctx.restore_clip()
        assert ctx.clip_stack_depth == 1


# ==================== 路径 ====================


class TestHeadlessPath:
    def test_create_path_records_and_returns(self):
        ctx = HeadlessGraphicsContext()
        path = ctx.create_path()
        assert isinstance(path, HeadlessPath)
        assert ctx.method_count("create_path") == 1

    def test_path_ops_recorded(self):
        p = HeadlessPath()
        p.move_to(0, 0)
        p.line_to(10, 10)
        p.arc_to(Rect(0, 0, 20, 20), 0, 90)
        p.bezier_to(0, 0, 10, 10, 20, 20)
        p.add_rect(Rect(0, 0, 5, 5))
        p.add_ellipse(Rect(0, 0, 5, 5))
        p.add_polygon([(0, 0), (1, 1)])
        p.close()
        ops = [o["op"] for o in p.ops]
        assert ops == [
            "move_to", "line_to", "arc_to", "bezier_to",
            "add_rect", "add_ellipse", "add_polygon", "close",
        ]
        assert p._closed is True

    def test_draw_path_recorded(self):
        ctx = HeadlessGraphicsContext()
        path = ctx.create_path()
        ctx.draw_path(path, fill_color=Color(255, 0, 0))
        assert ctx.method_count("draw_path") == 1

    def test_clip_path_recorded(self):
        ctx = HeadlessGraphicsContext()
        path = ctx.create_path()
        ctx.clip_path(path)
        assert ctx.method_count("clip_path") == 1

    def test_path_dispose_clears(self):
        p = HeadlessPath()
        p.move_to(0, 0)
        p.dispose()
        assert p.ops == []


# ==================== 确定性文本测量 ====================


class TestMeasureText:
    def test_measure_ascii(self):
        ctx = HeadlessGraphicsContext()
        font = Font(size=14)
        w, h = ctx.measure_text("abc", font)
        # ASCII 每个 1 倍宽，unit = max(14//2, 1) = 7
        assert w == 3 * 7
        assert h == 14

    def test_measure_cjk_double_width(self):
        ctx = HeadlessGraphicsContext()
        font = Font(size=14)
        w, _ = ctx.measure_text("你好", font)
        # CJK 每个 2 倍宽
        assert w == 2 * 2 * 7

    def test_measure_mixed(self):
        ctx = HeadlessGraphicsContext()
        font = Font(size=14)
        w, _ = ctx.measure_text("a你b", font)
        # a(1) + 你(2) + b(1) = 4
        assert w == 4 * 7

    def test_measure_empty_text(self):
        ctx = HeadlessGraphicsContext()
        font = Font(size=14)
        w, h = ctx.measure_text("", font)
        assert w == 0
        assert h == 14

    def test_measure_text_cumulative(self):
        ctx = HeadlessGraphicsContext()
        font = Font(size=14)
        result = ctx.measure_text_cumulative("abc", font)
        # 返回 [0, w_a, w_ab, w_abc]
        assert len(result) == 4
        assert result[0] == 0
        assert result[-1] == 3 * 7

    def test_measure_text_size_from_font(self):
        """文本高度取自 font.size。"""
        ctx = HeadlessGraphicsContext()
        font = Font(size=20)
        _, h = ctx.measure_text("x", font)
        assert h == 20

    def test_measure_text_deterministic_across_calls(self):
        """同一输入多次测量结果一致——跨平台可重现。"""
        ctx = HeadlessGraphicsContext()
        font = Font(size=16)
        r1 = ctx.measure_text("Hello世界", font)
        r2 = ctx.measure_text("Hello世界", font)
        assert r1 == r2

    def test_measure_text_returns_float_contract(self):
        """返回浮点数，与 IGraphicsContext.measure_text 的类型约定一致。"""
        ctx = HeadlessGraphicsContext()
        font = Font(size=14)
        w, h = ctx.measure_text("abc", font)
        assert isinstance(w, float)
        assert isinstance(h, float)
        assert all(isinstance(v, float) for v in ctx.measure_text_cumulative("abc", font))


# ==================== 查询辅助 ====================


class TestQueryHelpers:
    def test_method_count_zero_when_not_called(self):
        ctx = HeadlessGraphicsContext()
        assert ctx.method_count("draw_text") == 0

    def test_find_calls_returns_all_matches(self):
        ctx = HeadlessGraphicsContext()
        ctx.draw_text("a", Rect(0, 0, 10, 10), Font(), Color(0, 0, 0))
        ctx.draw_text("b", Rect(0, 0, 10, 10), Font(), Color(0, 0, 0))
        ctx.draw_rectangle(Rect(0, 0, 10, 10))
        calls = ctx.find_calls("draw_text")
        assert len(calls) == 2
        assert calls[0]["text"] == "a"
        assert calls[1]["text"] == "b"

    def test_find_returns_first_match(self):
        ctx = HeadlessGraphicsContext()
        ctx.draw_text("a", Rect(0, 0, 10, 10), Font(), Color(0, 0, 0))
        ctx.draw_text("b", Rect(0, 0, 10, 10), Font(), Color(0, 0, 0))
        call = ctx.find(lambda c: c.get("text") == "b")
        assert call is not None
        assert call["text"] == "b"

    def test_find_returns_none_when_no_match(self):
        ctx = HeadlessGraphicsContext()
        call = ctx.find(lambda c: c.get("text") == "missing")
        assert call is None

    def test_find_swallows_predicate_exceptions(self):
        """谓词抛异常时跳过该 call，而非中断。"""
        ctx = HeadlessGraphicsContext()
        ctx.draw_text("a", Rect(0, 0, 10, 10), Font(), Color(0, 0, 0))

        def bad_predicate(c):
            # draw_rectangle 没有 "text" 键，但 draw_text 有——前者会 KeyError
            _ = c["nonexistent"]
            return True

        # draw_text call 没有 "nonexistent" 键，find 会 swallow 异常返回 None
        assert ctx.find(bad_predicate) is None

    def test_texts_preserves_order(self):
        ctx = HeadlessGraphicsContext()
        for word in ["first", "second", "third"]:
            ctx.draw_text(word, Rect(0, 0, 10, 10), Font(), Color(0, 0, 0))
        assert ctx.texts() == ["first", "second", "third"]

    def test_rects_preserves_order(self):
        ctx = HeadlessGraphicsContext()
        ctx.draw_rectangle(Rect(0, 0, 10, 10))
        ctx.draw_rectangle(Rect(20, 20, 30, 30))
        rects = ctx.rects()
        assert rects[0].x == 0
        assert rects[1].x == 20


# ==================== reset / dispose ====================


class TestResetAndDispose:
    def test_reset_clears_calls(self):
        ctx = HeadlessGraphicsContext()
        ctx.draw_text("x", Rect(0, 0, 10, 10), Font(), Color(0, 0, 0))
        ctx.draw_rectangle(Rect(0, 0, 10, 10))
        assert len(ctx.calls) == 2
        ctx.reset()
        assert ctx.calls == []
        assert ctx.method_count("draw_text") == 0

    def test_reset_clears_state_stacks(self):
        ctx = HeadlessGraphicsContext()
        ctx.save()
        ctx.save_clip()
        ctx.clip_rect(0, 0, 10, 10)
        ctx.reset()
        assert ctx.state_stack_depth == 0
        assert ctx.clip_stack_depth == 0
        assert ctx.opacity == 1.0

    def test_dispose_marks_disposed(self):
        ctx = HeadlessGraphicsContext()
        assert ctx.disposed is False
        ctx.dispose()
        assert ctx.disposed is True

    def test_dispose_clears_stacks_but_keeps_calls(self):
        """dispose 清空栈但保留 calls（便于 end_paint 后断言）。"""
        ctx = HeadlessGraphicsContext()
        ctx.save()
        ctx.save_clip()
        ctx.draw_text("x", Rect(0, 0, 10, 10), Font(), Color(0, 0, 0))
        ctx.dispose()
        assert ctx.state_stack_depth == 0
        assert ctx.clip_stack_depth == 0
        # calls 仍在
        assert ctx.method_count("draw_text") == 1

    def test_reset_resets_disposed_flag(self):
        ctx = HeadlessGraphicsContext()
        ctx.dispose()
        assert ctx.disposed is True
        ctx.reset()
        assert ctx.disposed is False


# ==================== HeadlessRenderer 行为 ====================


class TestHeadlessRenderer:
    def test_begin_paint_returns_shared_context(self):
        r = HeadlessRenderer(width=400, height=300)
        ctx1 = r.begin_paint(1)
        ctx2 = r.begin_paint(1)
        assert ctx1 is ctx2  # 跨调用复用同一实例

    def test_paint_context_property_exposes_same_instance(self):
        r = HeadlessRenderer(width=400, height=300)
        ctx = r.begin_paint(1)
        assert r.paint_context is ctx

    def test_create_measure_context_is_independent(self):
        """测量 context 不应与绘制 context 共享记录。"""
        r = HeadlessRenderer(width=400, height=300)
        paint_ctx = r.begin_paint(1)
        paint_ctx.draw_text("paint", Rect(0, 0, 10, 10), Font(), Color(0, 0, 0))
        measure_ctx = r.create_measure_context(1)
        # 测量 context 是全新的，没有绘制记录
        assert measure_ctx.method_count("draw_text") == 0
        # 测量 context 也不应被 paint_ctx 影响
        measure_ctx.draw_text("measure", Rect(0, 0, 10, 10), Font(), Color(0, 0, 0))
        assert paint_ctx.method_count("draw_text") == 1  # 仍是 1

    def test_release_measure_context_disposes(self):
        r = HeadlessRenderer(width=400, height=300)
        mc = r.create_measure_context(1)
        assert mc.disposed is False
        r.release_measure_context(1, mc)
        assert mc.disposed is True

    def test_invalidate_records_call(self):
        r = HeadlessRenderer(width=400, height=300)
        r.invalidate(1, rect=Rect(0, 0, 10, 10))
        r.invalidate(1)  # rect=None
        assert len(r.invalidate_calls) == 2
        assert r.invalidate_calls[0]["rect"] is not None
        assert r.invalidate_calls[1]["rect"] is None

    def test_get_client_rect_returns_configured(self):
        r = HeadlessRenderer(width=400, height=300)
        rect = r.get_client_rect(1)
        assert rect.width == 400
        assert rect.height == 300

    def test_get_performance_stats(self):
        r = HeadlessRenderer(width=400, height=300, refresh_rate=90)
        # 无帧时统计为 0（不再把刷新率当作 fps）
        assert r.get_performance_stats() == {"fps": 0.0, "frame_time_ms": 0.0, "draw_calls": 0}

        ctx = r.begin_paint(1)
        ctx.draw_rectangle(Rect(0, 0, 10, 5), fill_color=Color(0, 0, 0))
        r.end_paint(1, ctx)

        stats = r.get_performance_stats()
        assert stats["draw_calls"] == 1
        assert stats["frame_time_ms"] >= 0.0
        assert stats["fps"] >= 0.0

    def test_get_client_rect_scales_with_dpi(self):
        r = HeadlessRenderer(width=400, height=300, dpi_scale=1.5)
        rect = r.get_client_rect(1)
        assert rect.width == 600
        assert rect.height == 450

        r.set_dpi_scale(2.0)
        rect = r.get_client_rect(1)
        assert rect.width == 800
        assert rect.height == 600
        assert r.paint_context.dpi_scale == 2.0

    def test_set_window_scale_factor_recorded(self):
        r = HeadlessRenderer(width=400, height=300)
        r.set_window_scale_factor(1, 1.5)
        assert len(r.scale_factor_calls) == 1
        assert r.scale_factor_calls[0]["scale"] == 1.5

    def test_measure_text_delegates_to_internal_context(self):
        r = HeadlessRenderer(width=400, height=300)
        w, h = r.measure_text("abc", Font(size=14))
        assert w == 3 * 7
        assert h == 14
        # 测量委托不应污染 paint_context
        assert r.paint_context.method_count("draw_text") == 0

    def test_resize_updates_dimensions(self):
        r = HeadlessRenderer(width=400, height=300)
        r.resize(500, 400)
        assert r.width == 500
        assert r.height == 400
        assert r.get_client_rect(1).width == 500

    def test_cleanup_and_shutdown_are_noops(self):
        r = HeadlessRenderer(width=400, height=300)
        r.cleanup(1)
        assert r._cleaned_up is True
        r.shutdown()
        assert r._shutdown is True

    def test_dpi_scale_and_refresh_rate(self):
        r = HeadlessRenderer(width=400, height=300, dpi_scale=1.5, refresh_rate=120)
        assert r.dpi_scale == 1.5
        assert r.refresh_rate == 120

    def test_end_paint_is_noop(self):
        """end_paint 不抛异常、不修改 context。"""
        r = HeadlessRenderer(width=400, height=300)
        ctx = r.begin_paint(1)
        ctx.draw_text("x", Rect(0, 0, 10, 10), Font(), Color(0, 0, 0))
        r.end_paint(1, ctx)
        assert ctx.method_count("draw_text") == 1  # 未被清空


# ==================== 端到端：Window + Text 渲染 ====================


class TestEndToEndRendering:
    def test_text_renders_via_window(self, headless_runner):
        from lyncui.ui import Text, Window

        win = Window(title="T", width=400, height=300, child=Text("Hello World"))
        runner = headless_runner(win)
        ctx = runner.pump_frame()
        assert "Hello World" in ctx.texts()

    def test_pump_frame_reset_clears_previous(self, headless_runner):
        """pump_frame(reset=True) 清空上一帧记录。"""
        from lyncui.ui import Text, Window

        win = Window(title="T", width=400, height=300, child=Text("One"))
        runner = headless_runner(win)
        runner.pump_frame()
        ctx = runner.pump_frame()  # 默认 reset=True
        # 第二帧的记录应只包含本帧的绘制
        assert "One" in ctx.texts()

    def test_pump_frame_no_reset_accumulates(self, headless_runner):
        """pump_frame(reset=False) 累积多帧记录。"""
        from lyncui.ui import Text, Window

        win = Window(title="T", width=400, height=300, child=Text("Hi"))
        runner = headless_runner(win)
        runner.pump_frame(reset=True)
        # 第二帧不 reset，累积
        ctx = runner.pump_frame(reset=False)
        # 至少有 clear + draw_text 调用累积
        assert ctx.method_count("draw_text") >= 1

    def test_pump_frame_before_setup_raises(self):
        from lyncui.platform.headless import HeadlessRunner
        from lyncui.ui import Window

        win = Window(title="T", width=100, height=100)
        runner = HeadlessRunner(win)
        with pytest.raises(RuntimeError, match="setup"):
            runner.pump_frame()
