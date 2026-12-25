"""测试效果组件的嵌套组合使用

验证 Opacity / Transform / ClipRect 在互相嵌套时：
- 渲染流程的 save/restore 正确嵌套
- 各层效果（opacity / translate / clip）都被正确应用
- 布局尺寸能透过包装层正确传递

这些场景是单组件测试（test_compositing.py）未覆盖的跨组件组合行为。
"""

from lyncui.ui.core import BoxConstraints, Component
from lyncui.ui.effects import ClipRect, Opacity, Transform


class _MockChild(Component):
    def __init__(self, preferred_w=50, preferred_h=50):
        super().__init__()
        self._pref_w = preferred_w
        self._pref_h = preferred_h
        self.render_calls = 0

    def get_preferred_size(self):
        return (self._pref_w, self._pref_h)

    def layout(self, constraints: BoxConstraints):
        self._intrinsic_size = constraints.constrain(self._pref_w, self._pref_h)
        self.width, self.height = self._intrinsic_size
        return self._intrinsic_size

    def render(self, ctx, bg_rect=None):
        self.render_calls += 1


class _MockCtx:
    def __init__(self):
        self.operations = []

    def save(self):
        self.operations.append("save")

    def restore(self):
        self.operations.append("restore")

    def set_opacity(self, value):
        self.operations.append(("set_opacity", value))

    def translate(self, dx, dy):
        self.operations.append(("translate", dx, dy))

    def rotate(self, angle, cx, cy):
        self.operations.append(("rotate", angle, cx, cy))

    def scale(self, sx, sy):
        self.operations.append(("scale", sx, sy))

    def save_clip(self):
        self.operations.append("save_clip")

    def clip_rect(self, x, y, w, h):
        self.operations.append(("clip_rect", x, y, w, h))

    def restore_clip(self):
        self.operations.append("restore_clip")


class TestEffectsCompositionRender:
    """渲染流程测试：验证嵌套时各层效果都被应用"""

    def test_opacity_wrapping_transform(self):
        """Opacity 套 Transform：set_opacity 与 translate 都应被调用，save/restore 各三层"""
        child = _MockChild()
        comp = Opacity(opacity=0.5, child=Transform(dx=10, dy=10, child=child))
        comp.layout(BoxConstraints(0, 200, 0, 200))
        ctx = _MockCtx()
        comp.paint(ctx)

        assert child.render_calls == 1
        assert ("set_opacity", 0.5) in ctx.operations
        assert ("translate", 10, 10) in ctx.operations
        # paint 框架层 + Transform 层 + 叶子 child.paint 各一对 save/restore
        assert ctx.operations.count("save") == 3
        assert ctx.operations.count("restore") == 3

    def test_cliprect_wrapping_opacity(self):
        """ClipRect 套 Opacity：clip 与 set_opacity 都应被调用"""
        child = _MockChild()
        comp = ClipRect(child=Opacity(opacity=0.4, child=child))
        comp.x, comp.y = 0, 0
        comp.layout(BoxConstraints(0, 200, 0, 200))
        ctx = _MockCtx()
        comp.paint(ctx)

        assert child.render_calls == 1
        assert "save_clip" in ctx.operations
        assert ("set_opacity", 0.4) in ctx.operations
        assert "restore_clip" in ctx.operations

    def test_nested_three_layers(self):
        """三层嵌套 ClipRect > Opacity > Transform：所有效果均应用"""
        child = _MockChild()
        comp = ClipRect(
            child=Opacity(
                opacity=0.6,
                child=Transform(dx=5, dy=5, child=child),
            )
        )
        comp.x, comp.y = 0, 0
        comp.layout(BoxConstraints(0, 200, 0, 200))
        ctx = _MockCtx()
        comp.paint(ctx)

        assert child.render_calls == 1
        assert "save_clip" in ctx.operations
        assert ("set_opacity", 0.6) in ctx.operations
        assert ("translate", 5, 5) in ctx.operations
        assert "restore_clip" in ctx.operations

    def test_zero_opacity_skips_nested_render(self):
        """opacity=0 时整棵子树都不渲染，且不产生 save 操作"""
        child = _MockChild()
        comp = Opacity(opacity=0.0, child=Transform(dx=10, dy=10, child=child))
        comp.layout(BoxConstraints(0, 200, 0, 200))
        ctx = _MockCtx()
        comp.paint(ctx)

        assert child.render_calls == 0
        # paint() 框架层会 save/restore 定位；Opacity.render 在 opacity<=0 时直接 return，
        # 不产生额外 save，也不调用 set_opacity
        assert ctx.operations.count("save") == 1
        assert ctx.operations.count("restore") == 1
        assert ("set_opacity", 0.0) not in ctx.operations

    def test_full_opacity_still_translates_offset(self):
        """opacity=1.0 时 Opacity 层仍 save/translate(offset)/restore 定位子组件

        局部坐标模型下，opacity=1 不再 passthrough——必须 save+translate(offset)+restore
        才能把子组件放到正确位置（与 test_compositing.test_render_opacity_one_passthrough
        对齐）。但 1.0 不应调用 set_opacity。
        """
        child = _MockChild()
        comp = Opacity(opacity=1.0, child=Transform(dx=8, dy=8, child=child))
        comp.layout(BoxConstraints(0, 200, 0, 200))
        ctx = _MockCtx()
        comp.paint(ctx)

        assert child.render_calls == 1
        # paint 框架层 + Transform 层 + 叶子 child.paint 各一对 save/restore
        assert ctx.operations.count("save") == 3
        assert ctx.operations.count("restore") == 3
        # opacity=1 不应设置透明度
        assert ("set_opacity", 1.0) not in ctx.operations
        # Transform 的 dx/dy 仍应用
        assert ("translate", 8, 8) in ctx.operations

    def test_nested_offset_translate_precedes_effect_translate(self):
        """嵌套时 offset-translate（定位）先于效果 translate（dx/dy）应用

        把复合组件布局到非零 offset，验证：
        - 外层 Opacity 的 offset-translate 出现在 Transform 的 dx/dy translate 之前
        - 二者都在 child.render 之前
        - 旋转/缩放 pivot 仍是局部中心，不受 offset 影响
        """
        child = _MockChild()
        inner = Transform(dx=10, dy=10, child=child)
        comp = Opacity(opacity=0.5, child=inner)
        comp.layout(BoxConstraints(0, 200, 0, 200))
        # 模拟外层被布局到非零位置
        comp.offset_x, comp.offset_y = 70, 90
        inner.offset_x, inner.offset_y = 0, 0  # Opacity.layout 把 child 放在 (0,0)
        ctx = _MockCtx()
        comp.paint(ctx)

        ops = ctx.operations
        offset_t = ("translate", 70, 90)
        effect_t = ("translate", 10, 10)
        assert offset_t in ops
        assert effect_t in ops
        assert ops.index(offset_t) < ops.index(effect_t)
        assert ("set_opacity", 0.5) in ops
        assert ops.index(offset_t) < ops.index(("set_opacity", 0.5))

    def test_cliprect_uses_local_rect_when_positioned(self):
        """ClipRect 位于非零位置时，裁剪框仍是局部 (0,0,w,h)，offset 通过 translate 应用"""
        child = _MockChild()
        comp = ClipRect(child=Opacity(opacity=0.4, child=child))
        comp.layout(BoxConstraints(0, 200, 0, 200))
        comp.offset_x, comp.offset_y = 30, 40
        comp.width, comp.height = 100, 60
        ctx = _MockCtx()
        comp.paint(ctx)

        # 裁剪框为局部 (0,0,100,60)，不是绝对 (30,40,100,60)
        assert ("clip_rect", 0, 0, 100, 60) in ctx.operations
        assert ("clip_rect", 30, 40, 100, 60) not in ctx.operations
        # offset 通过 translate 应用，且在 clip 之前
        assert ("translate", 30, 40) in ctx.operations
        assert ctx.operations.index(("translate", 30, 40)) < ctx.operations.index(
            ("clip_rect", 0, 0, 100, 60)
        )


class TestEffectsCompositionLayout:
    """布局透传测试：preferred_size 能透过各包装层传递"""

    def test_preferred_size_propagates_through_opacity(self):
        child = _MockChild(120, 80)
        comp = Opacity(opacity=0.5, child=child)
        assert comp.get_preferred_size() == (120, 80)

    def test_preferred_size_propagates_through_three_layers(self):
        child = _MockChild(100, 60)
        comp = ClipRect(child=Opacity(opacity=0.5, child=Transform(child=child)))
        assert comp.get_preferred_size() == (100, 60)

    def test_layout_constrains_innermost_child(self):
        """外层约束能透过两层包装传递到最内层 child"""
        child = _MockChild(200, 200)
        comp = Opacity(opacity=0.5, child=Transform(child=child))
        comp.layout(BoxConstraints(0, 100, 0, 100))
        assert child.width == 100
        assert child.height == 100

    def test_layout_is_transparent_to_fill_child(self):
        """效果器不改变子组件布局：填充型子组件（Align）拿到完整可用空间。

        回归：曾按子组件首选尺寸收缩自身再下传 max，Align 没有可移动余量，
        对齐动画不可见。
        """
        from lyncui.ui.layouts.align import Align, Alignment

        box = _MockChild(20, 10)
        align = Align(alignment=Alignment.TOP_LEFT, child=box)
        comp = ClipRect(child=Opacity(opacity=0.5, child=align))
        w, h = comp.layout(BoxConstraints.loose(120, 50))
        assert (w, h) == (120, 50)
        assert (align.width, align.height) == (120, 50)
        assert (box.offset_x, box.offset_y) == (0, 0)

        align.alignment = Alignment.BOTTOM_RIGHT
        comp.layout(BoxConstraints.loose(120, 50))
        assert (box.offset_x, box.offset_y) == (100, 40)


class _StrictChild(Component):
    """render 签名严格为 render(self, ctx)，不接受 bg_rect。

    模拟 Column / Row / Button 等真实组件（基类 Component.render 就是此签名）。
    用于验证 effects 组件 render 时不向 child 传递 bg_rect，否则会触发
    TypeError: render() takes 2 positional arguments but 3 were given。
    """

    def __init__(self):
        super().__init__()
        self.render_calls = 0

    def get_preferred_size(self):
        return (50, 50)

    def layout(self, constraints: BoxConstraints):
        self._intrinsic_size = constraints.constrain(50, 50)
        self.width, self.height = self._intrinsic_size
        return self._intrinsic_size

    def render(self, ctx):  # noqa: D401 - 故意不接受 bg_rect
        self.render_calls += 1


class TestEffectsRenderWithStrictChild:
    """回归测试：effects 组件 render 不得向 child 传递 bg_rect

    Component 基类与 FlexContainer.render 的签名都是 render(self, ctx)，
    Column/Row/Button 等均不接受 bg_rect。effects 包装器调用 child.render 时
    若传 bg_rect 会触发 TypeError。此测试用严格签名 child 守住该约定。
    """

    def test_opacity_renders_strict_child(self):
        child = _StrictChild()
        comp = Opacity(opacity=0.5, child=child)
        comp.layout(BoxConstraints(0, 200, 0, 200))
        comp.paint(_MockCtx())
        assert child.render_calls == 1

    def test_opacity_full_renders_strict_child(self):
        """opacity=1.0 passthrough 分支也不得传 bg_rect"""
        child = _StrictChild()
        comp = Opacity(opacity=1.0, child=child)
        comp.layout(BoxConstraints(0, 200, 0, 200))
        comp.paint(_MockCtx())
        assert child.render_calls == 1

    def test_transform_renders_strict_child(self):
        child = _StrictChild()
        comp = Transform(dx=5, dy=5, child=child)
        comp.layout(BoxConstraints(0, 200, 0, 200))
        comp.paint(_MockCtx())
        assert child.render_calls == 1

    def test_cliprect_renders_strict_child(self):
        child = _StrictChild()
        comp = ClipRect(child=child)
        comp.x, comp.y = 0, 0
        comp.layout(BoxConstraints(0, 200, 0, 200))
        comp.paint(_MockCtx())
        assert child.render_calls == 1
