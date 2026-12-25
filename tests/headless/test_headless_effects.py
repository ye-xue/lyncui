"""绘制型效果器（ClipPath / Shadow / Border / Background）端到端渲染测试

通过 headless runner 走完整 Window → layout → paint 渲染管线，验证：
- 各效果器在真实渲染时调用了对应的绘制原语
- 子组件内容正常渲染
"""


class TestDrawEffectsEndToEnd:
    def test_background_border_shadow_combo(self, headless_runner):
        """Background + Border + Shadow 组合渲染：三种绘制原语都被调用"""
        from lyncui.core import Color
        from lyncui.ui import Text, Window
        from lyncui.ui.effects import Background, Border, Shadow

        card = Shadow(
            color=Color(0, 0, 0, 80),
            offset_x=2,
            offset_y=2,
            blur_radius=4,
            child=Border(
                color=Color(0, 0, 0, 255),
                border_width=1,
                child=Background(
                    color=Color(240, 240, 240, 255),
                    child=Text(text="卡片内容"),
                ),
            ),
        )
        win = Window(title="T", width=320, height=200, child=card)
        runner = headless_runner(win)
        ctx = runner.pump_frame()

        assert ctx.method_count("draw_shadow") >= 1, "Shadow 应调用 draw_shadow"
        # Background 填充 + Border 描边 = 至少两次 draw_rectangle
        assert ctx.method_count("draw_rectangle") >= 2, "Background/Border 应调用 draw_rectangle"
        assert "卡片内容" in ctx.texts(), "子组件文本应渲染"

    def test_clip_path_renders(self, headless_runner):
        """ClipPath 任意形状裁剪：clip_path 被调用且子组件正常渲染"""
        from lyncui.core import Rect
        from lyncui.ui import Text, Window
        from lyncui.ui.effects import ClipPath

        def ellipse_clip(ctx, path):
            path.add_ellipse(Rect(0, 0, 120, 60))

        win = Window(
            title="T",
            width=200,
            height=150,
            child=ClipPath(builder=ellipse_clip, child=Text(text="裁剪文本")),
        )
        runner = headless_runner(win)
        ctx = runner.pump_frame()

        assert ctx.method_count("clip_path") >= 1, "ClipPath 应调用 clip_path"
        assert "裁剪文本" in ctx.texts(), "被裁剪的子组件文本应渲染"

    def test_clip_path_without_builder_skips(self, headless_runner):
        """ClipPath 未提供 builder 时不裁剪，子组件照常渲染"""
        from lyncui.ui import Text, Window
        from lyncui.ui.effects import ClipPath

        win = Window(
            title="T",
            width=200,
            height=150,
            child=ClipPath(child=Text(text="无裁剪")),
        )
        runner = headless_runner(win)
        ctx = runner.pump_frame()

        assert ctx.method_count("clip_path") == 0
        assert "无裁剪" in ctx.texts()

    def test_border_only_stroke(self, headless_runner):
        """Border 只描边不填充：draw_rectangle 的 fill 为空"""
        from lyncui.core import Color
        from lyncui.ui import Text, Window
        from lyncui.ui.effects import Border

        win = Window(
            title="T",
            width=200,
            height=150,
            child=Border(
                color=Color(0, 0, 0, 255),
                border_width=2,
                radius=4,
                child=Text(text="描边文本"),
            ),
        )
        runner = headless_runner(win)
        ctx = runner.pump_frame()

        rects = [c for c in ctx.calls if c["method"] == "draw_rectangle"]
        assert len(rects) == 1
        assert rects[0]["fill"] is None, "Border 不应填充背景"
        assert rects[0]["border_width"] == 2
        assert "描边文本" in ctx.texts()
