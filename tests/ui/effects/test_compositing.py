"""测试合成层静态修饰组件"""

from lyncui.ui.core import BoxConstraints, Component
from lyncui.ui.effects import ClipRect, Opacity, Transform


class _MockChild(Component):
    def __init__(self, preferred_w=50, preferred_h=50):
        super().__init__()
        self._pref_w = preferred_w
        self._pref_h = preferred_h
        self.render_calls = 0
        self.render_ctx = None

    def get_preferred_size(self):
        return (self._pref_w, self._pref_h)

    def layout(self, constraints: BoxConstraints):
        self._intrinsic_size = constraints.constrain(self._pref_w, self._pref_h)
        self.width, self.height = self._intrinsic_size
        return self._intrinsic_size

    def render(self, ctx, bg_rect=None):
        self.render_calls += 1
        self.render_ctx = ctx


class _MockGraphicsContext:
    def __init__(self):
        self.operations = []
        self._saved = 0
        self._restored = 0
        self._opacity = 1.0

    def save(self):
        self.operations.append("save")
        self._saved += 1

    def restore(self):
        self.operations.append("restore")
        self._restored += 1

    def set_opacity(self, value):
        self.operations.append(("set_opacity", value))
        self._opacity = value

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


class TestOpacity:
    def test_default_state(self):
        op = Opacity()
        assert op.opacity == 1.0
        assert op._child is None

    def test_custom_opacity(self):
        op = Opacity(opacity=0.5)
        assert op.opacity == 0.5

    def test_opacity_clamped_low(self):
        op = Opacity(opacity=-0.5)
        assert op.opacity == 0.0

    def test_opacity_clamped_high(self):
        op = Opacity(opacity=2.0)
        assert op.opacity == 1.0

    def test_has_child(self):
        child = _MockChild()
        op = Opacity(opacity=0.5, child=child)
        assert op._child is child
        assert child.parent is op

    def test_get_preferred_size_from_child(self):
        child = _MockChild(120, 80)
        op = Opacity(opacity=0.5, child=child)
        assert op.get_preferred_size() == (120, 80)

    def test_get_preferred_size_no_child(self):
        op = Opacity(opacity=0.5)
        assert op.get_preferred_size() == (0, 0)

    def test_layout_constrains_child(self):
        child = _MockChild(100, 60)
        op = Opacity(opacity=0.5, child=child)
        constraints = BoxConstraints(min_width=0, max_width=200, min_height=0, max_height=200)
        op.layout(constraints)
        assert child.width == 100
        assert child.height == 60

    def test_render_no_child(self):
        op = Opacity(opacity=0.5)
        ctx = _MockGraphicsContext()
        op.paint(ctx)

    def test_render_opacity_zero_skips_child(self):
        child = _MockChild()
        op = Opacity(opacity=0.0, child=child)
        ctx = _MockGraphicsContext()
        op.paint(ctx)
        assert child.render_calls == 0

    def test_render_opacity_one_passthrough(self):
        child = _MockChild()
        op = Opacity(opacity=1.0, child=child)
        ctx = _MockGraphicsContext()
        op.paint(ctx)
        assert child.render_calls == 1
        # 局部坐标模型：opacity=1 仍需 save/translate(offset)/restore 来定位子组件
        assert ctx.operations[0] == "save"
        assert ctx.operations[-1] == "restore"
        # opacity=1 不应设置透明度
        assert not any(o[0] == "set_opacity" for o in ctx.operations if isinstance(o, tuple))

    def test_render_opacity_partial(self):
        child = _MockChild()
        op = Opacity(opacity=0.4, child=child)
        ctx = _MockGraphicsContext()
        op.paint(ctx)
        assert child.render_calls == 1
        # save → translate(offset) → set_opacity → child → restore
        assert ctx.operations[0] == "save"
        assert ("set_opacity", 0.4) in ctx.operations
        assert ctx.operations[-1] == "restore"


class TestTransform:
    def test_default_state(self):
        tr = Transform()
        assert tr.dx == 0.0
        assert tr.dy == 0.0
        assert tr.rotation == 0.0
        assert tr.scale_x == 1.0
        assert tr.scale_y == 1.0
        assert tr._child is None

    def test_custom_params(self):
        tr = Transform(dx=10, dy=20, rotation=45, scale_x=1.5, scale_y=2.0)
        assert tr.dx == 10
        assert tr.dy == 20
        assert tr.rotation == 45
        assert tr.scale_x == 1.5
        assert tr.scale_y == 2.0

    def test_has_child(self):
        child = _MockChild()
        tr = Transform(dx=5, dy=5, child=child)
        assert tr._child is child
        assert child.parent is tr

    def test_get_preferred_size_from_child(self):
        child = _MockChild(200, 100)
        tr = Transform(child=child)
        assert tr.get_preferred_size() == (200, 100)

    def test_get_preferred_size_no_child(self):
        tr = Transform()
        assert tr.get_preferred_size() == (0, 0)

    def test_layout_constrains_child(self):
        child = _MockChild(150, 90)
        tr = Transform(child=child)
        constraints = BoxConstraints(min_width=0, max_width=300, min_height=0, max_height=300)
        tr.layout(constraints)
        assert child.width == 150
        assert child.height == 90

    def test_render_no_child(self):
        tr = Transform(dx=10, dy=10)
        ctx = _MockGraphicsContext()
        tr.paint(ctx)

    def test_render_translate_only(self):
        child = _MockChild()
        tr = Transform(dx=15, dy=25, child=child)
        tr.width = 50
        tr.height = 50
        ctx = _MockGraphicsContext()
        tr.paint(ctx)
        assert child.render_calls == 1
        assert ("translate", 15, 25) in ctx.operations

    def test_render_rotate_only(self):
        child = _MockChild()
        tr = Transform(rotation=90, child=child)
        tr.width = 100
        tr.height = 60
        ctx = _MockGraphicsContext()
        tr.paint(ctx)
        assert child.render_calls == 1
        assert any(op[0] == "rotate" for op in ctx.operations)

    def test_render_rotate_center_is_local(self):
        # 局部坐标模型：旋转枢轴始终为组件局部中心 (w/2, h/2)，
        # 与绝对窗口坐标 (self.x/self.y) 无关 —— 这是 Transform bug 的根治验证。
        child = _MockChild()
        tr = Transform(rotation=45, child=child)
        tr.width = 100
        tr.height = 60
        ctx = _MockGraphicsContext()
        tr.paint(ctx)
        rotate_ops = [op for op in ctx.operations if op[0] == "rotate"]
        assert len(rotate_ops) == 1
        # 局部中心 (50, 30)，与 self.x/self.y 无关
        assert rotate_ops[0] == ("rotate", 45, 50, 30)

    def test_render_rotate_center_independent_of_position(self):
        # 关键回归：即便组件位于非零位置，旋转枢轴仍是局部中心 (55, 22)，
        # 而非窗口坐标 (self.x+55, self.y+22)。原 bug 会把枢轴落在窗口左上角附近。
        child = _MockChild()
        tr = Transform(rotation=30, child=child)
        tr.width = 110
        tr.height = 44
        # 模拟组件被布局到非零位置：offset（相对父级）与绝对坐标都设非零
        tr.offset_x = 250
        tr.offset_y = 300
        tr.x = 250
        tr.y = 300
        ctx = _MockGraphicsContext()
        tr.paint(ctx)
        rotate_ops = [op for op in ctx.operations if op[0] == "rotate"]
        assert len(rotate_ops) == 1
        # 局部枢轴 (55, 22) —— 不受 tr.x/tr.y 影响
        assert rotate_ops[0] == ("rotate", 30, 55, 22)
        # offset-translate 出现在 rotate 之前
        assert ("translate", 250, 300) in ctx.operations
        assert ctx.operations.index(("translate", 250, 300)) < ctx.operations.index(rotate_ops[0])

    def test_render_scale_only(self):
        child = _MockChild()
        tr = Transform(scale_x=1.5, scale_y=2.0, child=child)
        tr.width = 50
        tr.height = 50
        ctx = _MockGraphicsContext()
        tr.paint(ctx)
        assert child.render_calls == 1
        assert ("scale", 1.5, 2.0) in ctx.operations

    def test_render_scale_center_is_local(self):
        # 缩放枢轴同样是局部中心 (w/2, h/2)，与组件绝对位置无关。
        # 围绕中心缩放序列：translate(cx,cy) → scale → translate(-cx,-cy)
        child = _MockChild()
        tr = Transform(scale_x=1.3, scale_y=1.3, child=child)
        tr.width = 110
        tr.height = 44
        tr.offset_x = 250
        tr.offset_y = 300
        tr.x = 250
        tr.y = 300
        ctx = _MockGraphicsContext()
        tr.paint(ctx)
        ops = ctx.operations
        # 局部中心 cx=55, cy=22（不受 tr.x/tr.y 影响）
        assert ("translate", 55, 22) in ops
        assert ("scale", 1.3, 1.3) in ops
        assert ("translate", -55, -22) in ops
        scale_idx = ops.index(("scale", 1.3, 1.3))
        assert ops[scale_idx - 1] == ("translate", 55, 22)
        assert ops[scale_idx + 1] == ("translate", -55, -22)
        # offset-translate 也存在，且在缩放序列之前
        assert ("translate", 250, 300) in ops
        assert ops.index(("translate", 250, 300)) < scale_idx - 1

    def test_render_combined_transform(self):
        child = _MockChild()
        tr = Transform(dx=10, dy=20, rotation=30, scale_x=1.2, scale_y=1.2, child=child)
        tr.width = 100
        tr.height = 100
        ctx = _MockGraphicsContext()
        tr.paint(ctx)
        assert child.render_calls == 1
        assert ctx.operations[0] == "save"
        assert ctx.operations[-1] == "restore"

    def test_render_no_transform_passthrough(self):
        child = _MockChild()
        tr = Transform(child=child)
        tr.width = 50
        tr.height = 50
        ctx = _MockGraphicsContext()
        tr.paint(ctx)
        assert child.render_calls == 1
        # 局部坐标模型：paint → save → translate(offset) → render(无变换) → child.paint → restore
        # offset 默认 (0,0)：tr.paint 与 child.paint 各记录一次 translate(0,0)，共两次
        assert ctx.operations.count("save") == 2
        assert ctx.operations.count("restore") == 2
        assert ctx.operations.count(("translate", 0, 0)) == 2
        # 无任何旋转/缩放/效果平移（除两次 offset translate(0,0) 外无其他平移）
        assert not any(op[0] in ("rotate", "scale") for op in ctx.operations if isinstance(op, tuple))
        assert not any(
            isinstance(op, tuple) and op[0] == "translate" and op != ("translate", 0, 0)
            for op in ctx.operations
        )


class TestClipRect:
    def test_default_state(self):
        cr = ClipRect()
        assert cr._child is None

    def test_has_child(self):
        child = _MockChild()
        cr = ClipRect(child=child)
        assert cr._child is child
        assert child.parent is cr

    def test_get_preferred_size_from_child(self):
        child = _MockChild(300, 200)
        cr = ClipRect(child=child)
        assert cr.get_preferred_size() == (300, 200)

    def test_get_preferred_size_no_child(self):
        cr = ClipRect()
        assert cr.get_preferred_size() == (0, 0)

    def test_layout_constrains_child(self):
        child = _MockChild(200, 120)
        cr = ClipRect(child=child)
        constraints = BoxConstraints(min_width=0, max_width=400, min_height=0, max_height=400)
        cr.layout(constraints)
        assert child.width == 200
        assert child.height == 120

    def test_render_no_child(self):
        cr = ClipRect()
        ctx = _MockGraphicsContext()
        cr.paint(ctx)

    def test_render_clips_and_renders_child(self):
        child = _MockChild()
        cr = ClipRect(child=child)
        cr.x, cr.y = 0, 0
        cr.width, cr.height = 100, 60
        cr.width = 100
        cr.height = 60
        ctx = _MockGraphicsContext()
        cr.paint(ctx)
        assert child.render_calls == 1
        # 局部坐标模型：save → translate(offset) → save_clip → clip_rect(0,0,w,h) → ... → restore_clip → restore
        assert ctx.operations[0] == "save"
        assert ctx.operations[-1] == "restore"
        # 裁剪框为局部 (0, 0, w, h)，与组件绝对位置无关
        assert ("clip_rect", 0, 0, 100, 60) in ctx.operations
        assert "save_clip" in ctx.operations
        assert "restore_clip" in ctx.operations

    def test_render_clips_uses_local_rect_independent_of_position(self):
        # 关键回归：即便 ClipRect 位于非零位置，裁剪框仍是局部 (0, 0, w, h)，
        # 而非 (self.x, self.y, w, h)。原绝对坐标约定下会裁到错误位置。
        child = _MockChild()
        cr = ClipRect(child=child)
        cr.offset_x, cr.offset_y = 30, 40
        cr.x, cr.y = 30, 40
        cr.width, cr.height = 100, 60
        cr.width = 100
        cr.height = 60
        ctx = _MockGraphicsContext()
        cr.paint(ctx)
        # 裁剪框仍是局部 (0,0,100,60)，offset 通过 translate 应用
        assert ("clip_rect", 0, 0, 100, 60) in ctx.operations
        assert ("clip_rect", 30, 40, 100, 60) not in ctx.operations
        assert ("translate", 30, 40) in ctx.operations
