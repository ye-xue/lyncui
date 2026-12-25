"""效果组件参数的响应式绑定测试

验证效果器参数（Transform 变换、Shadow/Border/Background 装饰参数、
Opacity/Disabled 等）支持 Signal / Memo getter 参数化响应：
- 构造时传 signal：set 后属性自动更新
- 运行时赋值 signal：同样建立绑定
- 重新赋值静态值：解除旧绑定
- 渲染读取最新值
"""

from lyncui.core import Color, create_memo, create_signal
from lyncui.ui.core import BoxConstraints, Component
from lyncui.ui.effects import Background, Border, Disabled, Opacity, Shadow, Transform


class _MockChild(Component):
    def get_preferred_size(self):
        return (50, 50)

    def layout(self, constraints: BoxConstraints):
        w, h = constraints.constrain(50, 50)
        self.width, self.height = w, h
        return (w, h)

    def paint(self, context):
        pass


class _MockCtx:
    def __init__(self):
        self.operations = []

    def save(self):
        self.operations.append("save")

    def restore(self):
        self.operations.append("restore")

    def translate(self, dx, dy):
        self.operations.append(("translate", dx, dy))

    def rotate(self, angle, cx, cy):
        self.operations.append(("rotate", angle, cx, cy))

    def scale(self, sx, sy):
        self.operations.append(("scale", sx, sy))

    def draw_shadow(self, rect, color, offset_x, offset_y, blur_radius):
        self.operations.append(("draw_shadow", rect, color, offset_x, offset_y, blur_radius))

    def draw_rectangle(self, *a, **k):
        self.operations.append(("draw_rectangle", a, k))


def _layout(comp: Component) -> Component:
    comp.layout(BoxConstraints(0, 500, 0, 500))
    return comp


class TestTransformReactive:
    def test_dx_bind_via_constructor(self):
        dx, set_dx = create_signal(5.0)
        tr = Transform(dx=dx, child=_MockChild())
        assert tr.dx == 5.0
        set_dx(20.0)
        assert tr.dx == 20.0

    def test_dy_rotation_scale_bind(self):
        rot, set_rot = create_signal(0.0)
        sx, set_sx = create_signal(1.0)
        tr = Transform(rotation=rot, scale_x=sx, child=_MockChild())
        set_rot(45.0)
        set_sx(2.0)
        assert tr.rotation == 45.0
        assert tr.scale_x == 2.0

    def test_runtime_assignment_binds(self):
        dy, set_dy = create_signal(3.0)
        tr = Transform(child=_MockChild())
        tr.dy = dy
        assert tr.dy == 3.0
        set_dy(8.0)
        assert tr.dy == 8.0

    def test_memo_getter_binds(self):
        base, set_base = create_signal(10.0)
        offset = create_memo(lambda: base() * 2)
        tr = Transform(dx=offset, child=_MockChild())
        assert tr.dx == 20.0
        set_base(15.0)
        assert tr.dx == 30.0

    def test_static_reassignment_unbinds(self):
        dx, set_dx = create_signal(5.0)
        tr = Transform(dx=dx, child=_MockChild())
        tr.dx = 7.0  # 静态赋值解除绑定
        set_dx(99.0)
        assert tr.dx == 7.0, "解除绑定后 signal 变化不应再更新属性"

    def test_render_uses_latest_binding(self):
        dx, set_dx = create_signal(5.0)
        tr = Transform(dx=dx, child=_MockChild())
        _layout(tr)
        set_dx(20.0)
        ctx = _MockCtx()
        tr.paint(ctx)
        assert ("translate", 20.0, 0.0) in ctx.operations, "render 应使用绑定后的最新 dx"


class TestShadowReactive:
    def test_color_offset_bind_via_constructor(self):
        color, set_color = create_signal(Color(0, 0, 0, 60))
        ox, set_ox = create_signal(2.0)
        sh = Shadow(color=color, offset_x=ox, child=_MockChild())
        assert sh.shadow_offset_x == 2.0
        set_ox(10.0)
        set_color(Color(255, 0, 0, 100))
        assert sh.shadow_offset_x == 10.0
        assert sh.shadow_color == Color(255, 0, 0, 100)

    def test_blur_radius_runtime_bind(self):
        blur, set_blur = create_signal(4.0)
        sh = Shadow(child=_MockChild())
        sh.blur_radius = blur
        set_blur(12.0)
        assert sh.blur_radius == 12.0


class TestBorderReactive:
    def test_border_width_runtime_bind(self):
        width, set_width = create_signal(1.0)
        bd = Border(child=_MockChild())
        bd.border_width = width
        set_width(3.5)
        assert bd.border_width == 3.5

    def test_color_radius_bind(self):
        color, set_color = create_signal(None)
        radius, set_radius = create_signal(0.0)
        bd = Border(color=color, radius=radius, child=_MockChild())
        set_color(Color(0, 0, 255, 255))
        set_radius(8.0)
        assert bd.border_color == Color(0, 0, 255, 255)
        assert bd.radius == 8.0


class TestBackgroundReactive:
    def test_color_bind_via_constructor(self):
        color, set_color = create_signal(Color(255, 255, 255, 255))
        bg = Background(color=color, child=_MockChild())
        set_color(Color(230, 243, 255, 255))
        assert bg.background_color == Color(230, 243, 255, 255)


class TestExistingEffectReactive:
    """回归：原本已是 property 的效果器参数保持响应式"""

    def test_opacity_bind(self):
        op, set_op = create_signal(0.5)
        o = Opacity(opacity=op, child=_MockChild())
        set_op(0.8)
        assert o.opacity == 0.8

    def test_disabled_bind(self):
        dis, set_dis = create_signal(False)
        d = Disabled(disabled=dis, child=_MockChild())
        set_dis(True)
        assert d.disabled is True
